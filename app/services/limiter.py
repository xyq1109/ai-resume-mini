from datetime import datetime, date
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import Generation
from app.config import settings


def count_today(db: Session, user_id: int) -> int:
    """统计用户今天已用次数"""
    today = date.today()
    return (
        db.query(func.count(Generation.id))
        .filter(Generation.user_id == user_id)
        .filter(func.date(Generation.created_at) == today)
        .scalar()
        or 0
    )


def remaining_today(db: Session, user_id: int) -> int:
    used = count_today(db, user_id)
    return max(0, settings.DAILY_FREE_LIMIT - used)
