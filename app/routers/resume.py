from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List
import asyncio
import io
import json
import logging
import pdfplumber
from app.database import get_db
from app.models import AgentRun, Generation, User
from app.schemas import GenerateRequest, GenerationOut
from app.agent.graph import run_agent
from app.services.llm import optimize_resume
from app.services.limiter import QuotaExceeded, remaining_today, release_quota, reserve_quota
from app.services.retention import delete_user_account, export_user_data, purge_expired
from app.routers.auth import get_current_user
from app.config import settings

router = APIRouter(prefix="/api", tags=["resume"])
logger = logging.getLogger(__name__)


def _generate_content(jd_text: str, resume_text: str, job_type: str, emit=None):
    """统一出口：默认走 Agent 工作流，可配置回退单轮调用。"""
    if settings.AGENT_MODE:
        return run_agent(jd_text, resume_text, job_type, emit=emit)
    optimized, interview, review_notes, tokens = optimize_resume(jd_text, resume_text, job_type)
    from app.agent.state import AgentResult

    if emit is not None:
        emit({"event": "node", "node": "legacy", "label": "单轮生成", "phase": "start"})

    return AgentResult(
        optimized_text=optimized,
        interview_text=interview,
        review_notes=review_notes,
        tokens=tokens,
        iterations=1,
        degraded=False,
        degraded_reason="",
        scores={},
        steps=[{"node": "legacy", "tool": "single_call", "status": "ok", "tokens": tokens}],
    )


def _validate_input(body: GenerateRequest) -> None:
    """入参校验；配额检查已移到 reserve_quota，避免检查与落库之间的竞态。"""
    if not body.jd_text.strip() or not body.resume_text.strip():
        raise HTTPException(status_code=400, detail="JD 和简历内容不能为空")
    if len(body.jd_text) > settings.MAX_JD_CHARS:
        raise HTTPException(status_code=400, detail=f"JD 内容过长（上限 {settings.MAX_JD_CHARS} 字）")
    if len(body.resume_text) > settings.MAX_RESUME_CHARS:
        raise HTTPException(status_code=400, detail=f"简历内容过长（上限 {settings.MAX_RESUME_CHARS} 字）")


def _reserve_or_429(db: Session, user_id: int) -> None:
    """原子预留一次额度；超限转 429。"""
    try:
        reserve_quota(db, user_id)
    except QuotaExceeded as e:
        raise HTTPException(status_code=429, detail=str(e))


def _persist(db: Session, user_id: int, body: GenerateRequest, result) -> dict:
    """落库生成记录与 Agent 轨迹，返回接口响应体。"""
    record = Generation(
        user_id=user_id,
        jd_text=body.jd_text,
        resume_text=body.resume_text,
        optimized_text=result.optimized_text,
        interview_text=result.interview_text,
        tokens_used=result.tokens,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    run = AgentRun(
        user_id=user_id,
        generation_id=record.id,
        status="degraded" if result.degraded else "ok",
        iterations=result.iterations,
        total_tokens=result.tokens,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        degraded=result.degraded,
        degraded_reason=result.degraded_reason,
        scores=json.dumps(result.scores, ensure_ascii=False),
        steps=json.dumps(result.steps, ensure_ascii=False),
    )
    db.add(run)
    db.commit()

    return {
        "id": record.id,
        "optimized_text": result.optimized_text,
        "interview_text": result.interview_text,
        "review_notes": result.review_notes,
        "remaining_today": remaining_today(db, user_id),
        # 以下为 Agent 工作流新增字段，老前端忽略即可
        "agent": {
            "mode": "agent" if settings.AGENT_MODE else "legacy",
            "iterations": result.iterations,
            "degraded": result.degraded,
            "degraded_reason": result.degraded_reason,
            "scores": result.scores,
            "tokens": result.tokens,
        },
    }


@router.post("/generate")
def generate(
    body: GenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_input(body)
    _reserve_or_429(db, user.id)

    try:
        result = _generate_content(body.jd_text, body.resume_text, body.job_type)
    except Exception:
        release_quota(db, user.id)  # 生成失败不消耗用户次数
        logger.exception("生成失败 user_id=%s", user.id)
        raise HTTPException(status_code=502, detail="生成失败，请稍后重试")

    return _persist(db, user.id, body, result)


def _sse(payload: dict) -> str:
    return f"event: {payload['event']}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/generate/stream")
async def generate_stream(
    body: GenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """流式生成：实时推送节点进度与校验结论，最后推送完整结果。

    Agent 内部是同步阻塞调用，放到线程池执行，事件通过队列回到事件循环。
    """
    _validate_input(body)
    _reserve_or_429(db, user.id)
    user_id = user.id
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def emit(payload: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, payload)

    def worker() -> None:
        from app.database import SessionLocal

        session = SessionLocal()
        try:
            result = _generate_content(body.jd_text, body.resume_text, body.job_type, emit=emit)
            payload = _persist(session, user_id, body, result)
            emit({"event": "done", **payload})
        except Exception:
            release_quota(session, user_id)  # 流式失败同样退还额度
            logger.exception("流式生成失败 user_id=%s", user_id)
            emit({"event": "error", "detail": "生成失败，请稍后重试"})
        finally:
            session.close()

    loop.run_in_executor(None, worker)

    async def event_stream():
        while True:
            payload = await queue.get()
            yield _sse(payload)
            if payload["event"] in ("done", "error"):
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/agent-runs/{gen_id}")
def agent_run_detail(
    gen_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """查看某次生成的 Agent 执行轨迹，便于排查与演示。"""
    run = db.query(AgentRun).filter(
        AgentRun.generation_id == gen_id,
        AgentRun.user_id == user.id,
    ).first()
    if not run:
        raise HTTPException(status_code=404, detail="没有该次生成的运行记录")
    return {
        "id": run.id,
        "generation_id": run.generation_id,
        "status": run.status,
        "iterations": run.iterations,
        "total_tokens": run.total_tokens,
        "degraded": run.degraded,
        "degraded_reason": run.degraded_reason,
        "scores": json.loads(run.scores or "{}"),
        "steps": json.loads(run.steps or "[]"),
        "created_at": run.created_at,
    }


@router.get("/privacy/export")
def export_my_data(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """导出当前用户的全部数据。"""
    return export_user_data(db, user)


@router.delete("/privacy/account")
def delete_my_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """注销账号并删除全部数据，不可恢复。"""
    return {"ok": True, **delete_user_account(db, user)}


@router.get("/history", response_model=List[GenerationOut])
def history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return (
        db.query(Generation)
        .filter(Generation.user_id == user.id)
        .order_by(Generation.created_at.desc())
        .all()
    )


@router.delete("/history/{gen_id}")
def delete_history(
    gen_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    record = db.query(Generation).filter(
        Generation.id == gen_id,
        Generation.user_id == user.id,
    ).first()
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    # 轨迹与生成记录同属一条数据，删记录必须连带删轨迹，否则 PII 会残留
    db.query(AgentRun).filter(AgentRun.generation_id == gen_id).delete(synchronize_session=False)
    db.delete(record)
    db.commit()
    return {"ok": True}


@router.post("/parse-pdf")
async def parse_pdf(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    """接收 PDF 文件，提取文字返回"""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="请上传 PDF 文件")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件不能超过 10MB")
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="文件不是有效的 PDF")

    try:
        text_parts = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            if len(pdf.pages) > 20:
                raise HTTPException(status_code=400, detail="PDF 页数不能超过 20 页")
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
        text = "\n".join(text_parts).strip()
    except HTTPException:
        raise
    except Exception:
        logger.exception("PDF 解析失败")
        raise HTTPException(status_code=500, detail="PDF 解析失败，请确认文件未损坏")

    if not text:
        raise HTTPException(status_code=400, detail="未能从 PDF 中提取到文字（可能是图片版 PDF）")

    return {"text": text}
