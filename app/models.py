from datetime import datetime
from sqlalchemy import String, Text, DateTime, ForeignKey, Integer, Boolean, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.services.security import EncryptedText


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # openid 不明文存储：登录时用 hash_openid() 计算后查库
    openid_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # 兼容旧数据的明文 openid，迁移后置空，不再写入
    openid: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    # 用户同意隐私政策的时刻，用于合规留痕
    privacy_agreed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    generations: Mapped[list["Generation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Generation(Base):
    __tablename__ = "generations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # 以下四列都含个人简历内容，属 PII，落库加密
    jd_text: Mapped[str] = mapped_column(EncryptedText)
    resume_text: Mapped[str] = mapped_column(EncryptedText)
    optimized_text: Mapped[str] = mapped_column(EncryptedText, default="")
    interview_text: Mapped[str] = mapped_column(EncryptedText, default="")
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="generations")


class AgentRun(Base):
    """一次 Agent 工作流的运行记录，保存每个节点的 trace 与校验指标。"""

    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    generation_id: Mapped[int | None] = mapped_column(ForeignKey("generations.id"), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="ok")       # ok / degraded / failed
    iterations: Mapped[int] = mapped_column(Integer, default=1)         # 含修复轮次
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)       # 输入 token，用于成本归因
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)   # 输出 token
    degraded: Mapped[bool] = mapped_column(Boolean, default=False)
    # 轨迹里会引用简历原文片段（如编造证据），因此同样加密
    degraded_reason: Mapped[str] = mapped_column(EncryptedText, default="")
    scores: Mapped[str] = mapped_column(Text, default="{}")            # JSON 字符串，仅数值
    steps: Mapped[str] = mapped_column(EncryptedText, default="[]")    # JSON 字符串，含原文片段
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="agent_runs")


class DailyQuota(Base):
    """按用户按天记录已预留的生成次数。

    count_today 查的是生成记录，但"检查配额"和"落库生成记录"之间隔着一次
    耗时的大模型调用，并发下多个请求会同时看到未超限。这里在入口先原子预留，
    生成成功与否再决定保留或退还，避免并发超额。
    """

    __tablename__ = "daily_quota"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_daily_quota_user_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    used: Mapped[int] = mapped_column(Integer, default=0)
