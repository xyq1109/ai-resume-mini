import asyncio
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import Base, engine
from app.routers import auth, resume
from app.services.retention import retention_loop
from app.services.security import SecurityError, validate_production_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

# 启动时自动建表（MVP 阶段用，生产环境建议用 Alembic 做迁移）
Base.metadata.create_all(bind=engine)

# 生产模式下密钥或配置缺失直接拒绝启动，不带着明文 token / 明文 PII 上线
try:
    for warning in validate_production_config():
        logger.warning(warning)
except SecurityError as e:
    logger.error("安全配置校验失败，服务拒绝启动：%s", e)
    raise

app = FastAPI(title="AI Resume Mini", version="0.2.0")

# 小程序请求不涉及浏览器跨域；CORS 只为调试工具准备，生产必须配白名单
origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """强制 HTTPS 并附加安全响应头。

    小程序正式版只接受 https 合法域名，后端这里再兜一层：
    明文 HTTP 请求直接拒绝，避免有人用 http 域名绕过小程序校验。
    """
    if not settings.DEV_MODE:
        scheme = request.url.scheme
        if settings.TRUST_PROXY_HEADERS:
            # 只在自己可控的反向代理后开启，否则客户端能伪造该头绕过校验
            scheme = request.headers.get("X-Forwarded-Proto", scheme)
        if scheme != "https":
            return JSONResponse(
                status_code=403,
                content={"detail": "仅允许 HTTPS 访问"},
            )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    # 简历内容属敏感数据，任何中间节点都不该缓存
    response.headers["Cache-Control"] = "no-store"
    if not settings.DEV_MODE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.include_router(auth.router)
app.include_router(resume.router)


_retention_stop = asyncio.Event()
_retention_task: asyncio.Task | None = None


@app.on_event("startup")
def cleanup_expired_data():
    """启动时立即清理一次，并拉起长驻周期任务。"""
    from app.database import SessionLocal
    from app.services.retention import purge_expired

    db = SessionLocal()
    try:
        purge_expired(db)
    except Exception:
        logger.exception("保留期清理失败")
    finally:
        db.close()

    global _retention_task
    _retention_task = asyncio.create_task(retention_loop(stop_event=_retention_stop))


@app.on_event("shutdown")
async def stop_retention_loop():
    """停止周期任务，避免 reload / 关停时留下孤儿协程。"""
    _retention_stop.set()
    if _retention_task is not None:
        try:
            await _retention_task
        except asyncio.CancelledError:
            pass


@app.get("/")
def health():
    return {"status": "ok", "service": "ai-resume-mini"}
