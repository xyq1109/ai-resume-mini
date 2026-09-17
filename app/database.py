from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# MVP 阶段用 SQLite，零配置；上线时改成 postgresql://user:pass@host/db 即可
DATABASE_URL = "sqlite:///./resume.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # SQLite 专用
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
