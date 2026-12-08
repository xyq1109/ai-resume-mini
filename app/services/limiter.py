from datetime import date
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models import DailyQuota, Generation
from app.config import settings


class QuotaExceeded(Exception):
    """当日免费次数已用完。"""

    def __init__(self, limit: int):
        self.limit = limit
        super().__init__(f"今日免费次数已用完（{limit} 次/天）")


def count_today(db: Session, user_id: int) -> int:
    """统计用户今天已成功生成的次数（落库记录）。"""
    today = date.today()
    return (
        db.query(func.count(Generation.id))
        .filter(Generation.user_id == user_id)
        .filter(func.date(Generation.created_at) == today)
        .scalar()
        or 0
    )


def reserve_quota(db: Session, user_id: int) -> int:
    """原子预留一次生成额度，返回预留后的剩余次数；超限抛 QuotaExceeded。

    用 SQLite 的 INSERT ... ON CONFLICT DO UPDATE ... WHERE 保证「检查 + 占位」
    在一条语句内完成：并发请求只有一个能拿到第 limit 个名额。

    旧数据（本表引入前已生成的记录）通过第一次 upsert 的 seed 合并进来：
    seed = 今日成功记录数，随后同一条 UPDATE 把本次预留加 1。
    """
    today = date.today().isoformat()
    limit = settings.DAILY_FREE_LIMIT

    # 先补一行当日计数（seed 含历史成功次数）；已存在则不会覆盖。
    seed = count_today(db, user_id)
    db.execute(
        text(
            "INSERT OR IGNORE INTO daily_quota (user_id, day, used) "
            "VALUES (:uid, :day, :used)"
        ),
        {"uid": user_id, "day": today, "used": seed},
    )

    result = db.execute(
        text(
            "UPDATE daily_quota SET used = used + 1 "
            "WHERE user_id = :uid AND day = :day AND used < :limit"
        ),
        {"uid": user_id, "day": today, "limit": limit},
    )
    db.commit()

    if result.rowcount != 1:
        raise QuotaExceeded(limit)

    used = db.query(DailyQuota.used).filter_by(user_id=user_id, day=today).scalar() or 0
    return max(0, limit - used)


def release_quota(db: Session, user_id: int) -> None:
    """生成失败时退还预留的额度，失败不应消耗用户次数。"""
    today = date.today().isoformat()
    db.execute(
        text(
            "UPDATE daily_quota SET used = MAX(used - 1, 0) "
            "WHERE user_id = :uid AND day = :day"
        ),
        {"uid": user_id, "day": today},
    )
    db.commit()


def remaining_today(db: Session, user_id: int) -> int:
    """当前剩余次数：预留表为准，兼容尚未 upsert 过的用户。"""
    today = date.today().isoformat()
    row = db.query(DailyQuota).filter_by(user_id=user_id, day=today).first()
    if row is None:
        return max(0, settings.DAILY_FREE_LIMIT - count_today(db, user_id))
    return max(0, settings.DAILY_FREE_LIMIT - row.used)
