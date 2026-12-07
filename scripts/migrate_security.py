"""把历史明文数据迁移到加密存储。

迁移内容：
1. users.openid（明文）-> users.openid_hash（HMAC），明文置空
2. generations / agent_runs 的 PII 字段由明文改为 Fernet 密文

幂等：已迁移的数据会被跳过，可重复执行。

用法：
    python -m scripts.migrate_security            # 执行迁移
    python -m scripts.migrate_security --check    # 只统计，不写库
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import text
from sqlalchemy.orm.attributes import flag_modified

from app.database import SessionLocal, engine
from app.models import AgentRun, Generation, User
from app.services.security import CIPHER_PREFIX, hash_openid


def ensure_schema() -> None:
    """给已有表补齐新列。

    SQLite 的 create_all 只建新表、不改已有表，因此必须显式加列。
    幂等：列已存在时跳过。唯一索引要等 openid_hash 回填后再建，见 ensure_index()。
    """
    with engine.begin() as conn:
        cols = {row[1]: row for row in conn.execute(text("pragma table_info(users)")).fetchall()}
        if "openid_hash" not in cols:
            conn.execute(text("alter table users add column openid_hash varchar(64)"))
            print("已添加 users.openid_hash")
        if "privacy_agreed_at" not in cols:
            conn.execute(text("alter table users add column privacy_agreed_at datetime"))
            print("已添加 users.privacy_agreed_at")

        # 旧表 openid 带 NOT NULL，迁移后要置空，必须先去掉该约束。
        # SQLite 不支持直接改列约束，只能重建表。
        openid_col = cols.get("openid")
        if openid_col and openid_col[3] == 1:  # notnull 标志位
            conn.execute(text("alter table users rename to users_old"))
            conn.execute(text("""
                create table users (
                    id integer primary key,
                    openid_hash varchar(64),
                    openid varchar(64),
                    privacy_agreed_at datetime,
                    created_at datetime default current_timestamp
                )
            """))
            conn.execute(text("""
                insert into users (id, openid_hash, openid, privacy_agreed_at, created_at)
                select id, openid_hash, openid, privacy_agreed_at, created_at from users_old
            """))
            conn.execute(text("drop table users_old"))
            print("已重建 users 表，去掉 openid 的 NOT NULL 约束")

        # 成本治理引入的 token 拆分列（旧库可能缺失）
        run_cols = {
            row[1] for row in conn.execute(text("pragma table_info(agent_runs)")).fetchall()
        }
        for col in ("prompt_tokens", "completion_tokens"):
            if col not in run_cols:
                conn.execute(
                    text(f"alter table agent_runs add column {col} integer default 0")
                )
                print(f"已添加 agent_runs.{col}")


def ensure_index() -> None:
    """回填完成后建唯一索引。"""
    with engine.begin() as conn:
        idx = conn.execute(
            text("select name from sqlite_master where type='index' and name='ix_users_openid_hash'")
        ).fetchone()
        if not idx:
            conn.execute(
                text("create unique index ix_users_openid_hash on users(openid_hash)")
            )
            print("已添加 users.openid_hash 唯一索引")


def _count_plaintext(db) -> dict[str, int]:
    """统计仍为明文的记录数（用 SQL 直接查，避开 ORM 的自动解密）。"""
    stats: dict[str, int] = {}
    stats["users_plain_openid"] = db.execute(
        text("select count(*) from users where openid is not null and openid != ''")
    ).scalar() or 0
    for table, cols in (
        ("generations", ("jd_text", "resume_text", "optimized_text", "interview_text")),
        ("agent_runs", ("degraded_reason", "steps")),
    ):
        for col in cols:
            stats[f"{table}.{col}"] = db.execute(
                text(
                    f"select count(*) from {table} "
                    f"where {col} is not null and {col} != '' and {col} not like :prefix"
                ),
                {"prefix": CIPHER_PREFIX + "%"},
            ).scalar() or 0
    return stats


def migrate(check_only: bool = False) -> int:
    db = SessionLocal()
    try:
        before = _count_plaintext(db)
        print("迁移前明文统计：")
        for key, value in before.items():
            print(f"  {key:<32} {value}")

        if check_only:
            print("\n--check 模式：未写入数据库")
            return 0

        if not any(before.values()):
            print("\n没有需要迁移的数据")
            ensure_index()
            return 0

        # 1) openid -> openid_hash
        migrated_users = 0
        for user in db.query(User).filter(User.openid.isnot(None), User.openid != "").all():
            if not user.openid_hash:
                user.openid_hash = hash_openid(user.openid)
            user.openid = None
            migrated_users += 1
        db.commit()

        # 2) PII 字段加密：直接走 ORM 赋值触发 TypeDecorator 加密。
        #    注意：读出来的值已经解密，赋回同一个值 ORM 检测不到变化，
        #    必须用 flag_modified 强制标脏，否则不会发出 UPDATE。
        migrated_rows = 0
        for record in db.query(Generation).all():
            changed = False
            for col in ("jd_text", "resume_text", "optimized_text", "interview_text"):
                value = getattr(record, col)
                if value and not value.startswith(CIPHER_PREFIX):
                    setattr(record, col, value)  # 重新赋值即触发加密
                    flag_modified(record, col)
                    changed = True
            if changed:
                migrated_rows += 1
        for run in db.query(AgentRun).all():
            changed = False
            for col in ("degraded_reason", "steps"):
                value = getattr(run, col)
                if value and not value.startswith(CIPHER_PREFIX):
                    setattr(run, col, value)
                    flag_modified(run, col)
                    changed = True
            if changed:
                migrated_rows += 1
        db.commit()
        ensure_index()

        after = _count_plaintext(db)
        print(f"\n迁移完成：用户 {migrated_users} 个，加密记录 {migrated_rows} 条")
        print("迁移后明文统计（应全部为 0）：")
        for key, value in after.items():
            print(f"  {key:<32} {value}")

        remaining = sum(after.values())
        if remaining:
            print(f"\n仍有 {remaining} 项未迁移，请检查", file=sys.stderr)
            return 1
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="历史明文数据迁移到加密存储")
    parser.add_argument("--check", action="store_true", help="只统计，不写库")
    args = parser.parse_args()
    ensure_schema()
    return migrate(check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
