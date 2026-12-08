"""数据生命周期：保留期清理、导出与注销。

对应隐私合规的三项基本权利：
- 知道数据存多久（保留期，到期自动清理）
- 拿到自己的数据（导出）
- 删掉自己的数据（注销）
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentRun, Generation, User

logger = logging.getLogger(__name__)


def purge_expired(db: Session) -> int:
    """删除超过保留期的生成记录及其 Agent 轨迹，返回删除条数。

    保留期为 0 表示不清理（仅限本地开发）。
    """
    if settings.DATA_RETENTION_DAYS <= 0:
        return 0

    cutoff = datetime.now() - timedelta(days=settings.DATA_RETENTION_DAYS)
    expired_ids = [
        row[0]
        for row in db.query(Generation.id).filter(Generation.created_at < cutoff).all()
    ]
    if not expired_ids:
        return 0

    db.query(AgentRun).filter(AgentRun.generation_id.in_(expired_ids)).delete(
        synchronize_session=False
    )
    deleted = db.query(Generation).filter(Generation.id.in_(expired_ids)).delete(
        synchronize_session=False
    )
    db.commit()
    logger.info("保留期清理：删除 %s 条过期记录（早于 %s）", deleted, cutoff.date())
    return deleted


async def retention_loop(interval_minutes: int | None = None, stop_event: asyncio.Event | None = None) -> None:
    """长驻进程里的周期清理循环。

    只在启动时清一次是不够的：服务可能连续跑几个月不重启，过期数据会一直堆积。
    清理是幂等的，多副本部署时各副本各跑一份也只是多做几次空查询。
    """
    interval = interval_minutes if interval_minutes is not None else settings.DATA_RETENTION_SWEEP_MINUTES
    if interval <= 0:
        logger.warning("DATA_RETENTION_SWEEP_MINUTES<=0：周期清理已关闭，仅启动时清理一次")
        return

    from app.database import SessionLocal

    while True:
        if stop_event is not None:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval * 60)
            except asyncio.TimeoutError:
                pass
            else:
                return  # 收到停止信号
        else:
            await asyncio.sleep(interval * 60)

        db = SessionLocal()
        try:
            await asyncio.to_thread(purge_expired, db)
        except Exception:
            logger.exception("周期保留期清理失败")
        finally:
            db.close()


def export_user_data(db: Session, user: User) -> dict:
    """导出该用户的全部数据。字段经 ORM 解密后返回。"""
    generations = (
        db.query(Generation)
        .filter(Generation.user_id == user.id)
        .order_by(Generation.created_at.desc())
        .all()
    )
    return {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "user": {
            "id": user.id,
            "created_at": user.created_at,
            "privacy_agreed_at": user.privacy_agreed_at,
        },
        "generations": [
            {
                "id": g.id,
                "created_at": g.created_at,
                "jd_text": g.jd_text,
                "resume_text": g.resume_text,
                "optimized_text": g.optimized_text,
                "interview_text": g.interview_text,
            }
            for g in generations
        ],
    }


def delete_user_account(db: Session, user: User) -> dict:
    """注销账号：删除该用户全部记录与账号本身。

    调用方负责使已签发的 JWT 失效——无状态 JWT 无法单独吊销，
    因此注销后 token 会在下次请求时因用户不存在而失效（见 get_current_user）。
    """
    runs = db.query(AgentRun).filter(AgentRun.user_id == user.id).delete(synchronize_session=False)
    gens = db.query(Generation).filter(Generation.user_id == user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    logger.info("账号注销：user_id=%s，删除 %s 条生成记录与 %s 条轨迹", user.id, gens, runs)
    return {"deleted_generations": gens, "deleted_agent_runs": runs}
