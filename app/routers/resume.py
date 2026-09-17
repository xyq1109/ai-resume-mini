from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
import io
import pdfplumber
from app.database import get_db
from app.models import Generation, User
from app.schemas import GenerateRequest, GenerationOut
from app.services.llm import optimize_resume
from app.services.limiter import count_today, remaining_today
from app.routers.auth import get_current_user
from app.config import settings

router = APIRouter(prefix="/api", tags=["resume"])


@router.post("/generate")
def generate(
    body: GenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not body.jd_text.strip() or not body.resume_text.strip():
        raise HTTPException(status_code=400, detail="JD 和简历内容不能为空")

    used = count_today(db, user.id)
    if used >= settings.DAILY_FREE_LIMIT:
        raise HTTPException(status_code=429, detail=f"今日免费次数已用完（{settings.DAILY_FREE_LIMIT} 次/天）")

    try:
        optimized, interview, review_notes, tokens = optimize_resume(
            body.jd_text, body.resume_text, body.job_type
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"大模型调用失败: {e}")

    record = Generation(
        user_id=user.id,
        jd_text=body.jd_text,
        resume_text=body.resume_text,
        optimized_text=optimized,
        interview_text=interview,
        tokens_used=tokens,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "optimized_text": optimized,
        "interview_text": interview,
        "review_notes": review_notes,
        "remaining_today": remaining_today(db, user.id),
    }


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

    try:
        text_parts = []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
        text = "\n".join(text_parts).strip()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF 解析失败: {e}")

    if not text:
        raise HTTPException(status_code=400, detail="未能从 PDF 中提取到文字（可能是图片版 PDF）")

    return {"text": text}
