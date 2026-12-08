from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session
from typing import List
import asyncio
import base64
import io
import json
import logging
import re
import pdfplumber
from app.database import get_db
from app.models import AgentRun, Generation, User
from app.schemas import GenerateRequest, GenerationOut, PdfExportRequest
from app.agent.graph import run_agent
from app.services.llm import optimize_resume
from app.services.limiter import QuotaExceeded, remaining_today, release_quota, reserve_quota
from app.services.pdf_export import build_resume_pdf
from app.services.docx_to_pdf import DocxPdfError, convert_docx_to_pdf
from app.services.docx_rewrite import (
    DOCX_MIME,
    extract_docx_text,
    rewrite_docx,
)
from app.services.retention import delete_user_account, export_user_data, purge_expired
from app.routers.auth import get_current_user
from app.config import settings

router = APIRouter(prefix="/api", tags=["resume"])
logger = logging.getLogger(__name__)

# PDF 抽取经常把一句话拆成多行，这里保守地把“续行”接回去，
# 板块标题、日期行、要点行、技术栈行仍保留为独立行。
_SECTION_TITLES = {
    "基本信息", "个人简介", "个人优势", "自我评价", "求职意向", "教育经历", "专业技能",
    "技能", "技能清单", "技术栈", "项目经历", "项目经验", "实习经历", "工作经历",
    "校园经历", "获奖情况", "获奖经历", "证书", "语言能力", "个人技能", "开源经历",
    "竞赛经历", "论文", "专利", "兴趣爱好",
}
_DATE_INLINE_RE = re.compile(r"(19|20)\d{2}")
_NEW_LINE_RE = re.compile(
    r"^(?:[-•·*]|\d+[.、)]|技术栈|技能栈|技术|技能|教育|项目|实习|工作"
    r"|工作内容|工作职责|岗位职责|工作描述|项目描述|项目职责|主要工作)"
)


def _normalize_pdf_text(text: str) -> str:
    lines = [l.strip() for l in text.replace("\r\n", "\n").split("\n") if l.strip()]
    result: list[str] = []
    for line in lines:
        starts_new = (
            line.rstrip("：:") in _SECTION_TITLES
            or bool(_NEW_LINE_RE.match(line))
            or "|" in line
            or bool(_DATE_INLINE_RE.search(line[:24]))
        )
        if (
            result
            and not starts_new
            and not result[-1].endswith(("。", "；", ";", "！", "？", "?", ":", "：", "、", ",", "，"))
            and len(result[-1]) > 8
        ):
            result[-1] += line
        else:
            result.append(line)
    return "\n".join(result)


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
        text = _normalize_pdf_text("\n".join(text_parts).strip())
    except HTTPException:
        raise
    except Exception:
        logger.exception("PDF 解析失败")
        raise HTTPException(status_code=500, detail="PDF 解析失败，请确认文件未损坏")

    if not text:
        raise HTTPException(status_code=400, detail="未能从 PDF 中提取到文字（可能是图片版 PDF）")

    return {"text": text}


@router.post("/parse-docx")
async def parse_docx(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    """提取 Word 简历的纯文字，供用户在改写前核对内容。不消耗生成额度。"""
    if not file.filename.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="请上传 .docx 格式的 Word 文件（旧版 .doc 不支持）")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件不能超过 10MB")
    if not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="文件不是有效的 .docx（可能是旧版 .doc 或已损坏）")

    try:
        text = extract_docx_text(content)
    except Exception:
        logger.exception("docx 解析失败")
        raise HTTPException(status_code=500, detail="Word 解析失败，请确认文件未损坏")

    if not text.strip():
        raise HTTPException(status_code=400, detail="未能从 Word 中提取到文字（可能是图片版简历）")
    return {"text": text}


@router.post("/rewrite-docx")
async def rewrite_docx_endpoint(
    file: UploadFile = File(...),
    jd_text: str = Form(...),
    job_type: str = Form("其他"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """保格式改写：只替换 Word 里的文字，样式、表格、分栏完全不动。"""
    if not file.filename.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="请上传 .docx 格式的 Word 文件")
    if not jd_text.strip():
        raise HTTPException(status_code=400, detail="JD 内容不能为空")
    if len(jd_text) > settings.MAX_JD_CHARS:
        raise HTTPException(status_code=400, detail=f"JD 内容过长（上限 {settings.MAX_JD_CHARS} 字）")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件不能超过 10MB")
    if not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="文件不是有效的 .docx")

    try:
        original_text = extract_docx_text(content)
    except Exception:
        logger.exception("docx 解析失败 user_id=%s", user.id)
        raise HTTPException(status_code=400, detail="Word 解析失败，请确认文件未损坏")
    if not original_text.strip():
        raise HTTPException(status_code=400, detail="未能从 Word 中提取到文字（可能是图片版简历）")
    if len(original_text) > settings.MAX_RESUME_CHARS:
        raise HTTPException(status_code=400, detail=f"简历内容过长（上限 {settings.MAX_RESUME_CHARS} 字）")

    _reserve_or_429(db, user.id)
    try:
        new_bytes, meta = rewrite_docx(content, jd_text, job_type)
        optimized_text = extract_docx_text(new_bytes)
    except ValueError as e:
        release_quota(db, user.id)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        release_quota(db, user.id)
        logger.exception("docx 保格式改写失败 user_id=%s", user.id)
        raise HTTPException(status_code=502, detail="改写失败，请稍后重试")

    # 落库：沿用生成记录的字段，便于历史与隐私导出覆盖这条链路
    record = Generation(
        user_id=user.id,
        jd_text=jd_text,
        resume_text=original_text,
        optimized_text=optimized_text,
        interview_text=meta.get("interview", ""),
        tokens_used=meta.get("tokens", 0),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    notes = meta.get("review_notes", [])
    return {
        "id": record.id,
        "docx_base64": base64.b64encode(new_bytes).decode("ascii"),
        "optimized_text": optimized_text,
        "interview_text": meta.get("interview", ""),
        "review_notes": notes if isinstance(notes, list) else [],
        "remaining_today": remaining_today(db, user.id),
        "runs": meta.get("runs", 0),
        "changed": meta.get("changed", 0),
    }


@router.post("/export-pdf")
def export_pdf(
    payload: PdfExportRequest,
    user: User = Depends(get_current_user),
):
    """把优化后的简历文本导出为 A4 PDF。"""
    try:
        content = build_resume_pdf(payload.text)
    except Exception:
        logger.exception("生成 PDF 失败 user_id=%s", user.id)
        raise HTTPException(status_code=500, detail="PDF 生成失败，请稍后重试")

    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="resume.pdf"'},
    )


@router.post("/export-docx-pdf")
async def export_docx_pdf(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    """把改写后的 Word 转成 PDF，保留原有字体、颜色、表格与分栏。

    与 /api/export-pdf 的区别：那条链路只拿到纯文本，必然重新排版；
    这里拿到的是带样式的 docx，由 LibreOffice / Word 排版引擎渲染。
    """
    if not file.filename.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="请上传 .docx 格式的文件")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件不能超过 10MB")

    try:
        pdf_bytes = convert_docx_to_pdf(content)
    except DocxPdfError as e:
        logger.warning("保格式 PDF 导出不可用 user_id=%s: %s", user.id, e)
        raise HTTPException(status_code=422, detail=str(e))
    except Exception:
        logger.exception("保格式 PDF 导出失败 user_id=%s", user.id)
        raise HTTPException(status_code=500, detail="PDF 导出失败，请稍后重试")

    return {"pdf_base64": base64.b64encode(pdf_bytes).decode("ascii")}
