from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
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
        optimized, interview, tokens = optimize_resume(body.jd_text, body.resume_text)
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
