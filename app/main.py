from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base, engine
from app.routers import auth, resume

# 启动时自动建表（MVP 阶段用，生产环境建议用 Alembic 做迁移）
Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI Resume Mini", version="0.1.0")

# 小程序开发者工具跨域放开
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(resume.router)


@app.get("/")
def health():
    return {"status": "ok", "service": "ai-resume-mini"}
