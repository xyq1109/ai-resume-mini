import asyncio
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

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


# 公安联网备案：图标以 base64 内嵌，避免部署时遗漏静态文件。
# 备案号与链接来自全国互联网安全管理服务平台通过后的官方悬挂代码。
BEIAN_ICON_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAACQAAAAoCAYAAACWwljjAAAFQklEQVRYw+3Wa1BUdRjH8SOpMeg4WhZGpDIxiaaTeUFgWrxE4AVRQJGlRRAVIV1JkbgMgQLi5AVBQSVLSp0xlEAUKBEEFZCrCstll8UV2AV2YbmoGCrYv31+R95UL5pmmtamZ+bz6rz5nvOc/5zDcX9jGLs/iTxuyvIlWYkRFeTHA2HVRFtzfhthTG5KuH96/vUgNlC4mMgyw1NJit/aAXLKazYje9xtIMZ/OZz50gW+9hcNkvoLEemEPbnrSP47QYwxQ5Ifv54RqzcXwFFvSyjaOhfavN8F7Y5ZcC/HH9JOB4LNa9Zw5YA76OZV8vIGMdZtSp7cDrtOnOavYiQhTAiPwi1AMtIQaqyngsxpBtw2GAGDKfaQmpUAa6xc4Vfp4UtEdzAMycsT9JQ1Tyctl/2eEkuTlYysF/rCUNxMqDEzgTqzSXBnpgnIHCzgjvEEuD52DLBr3rA1MAaWmNtB582wdtIljZ9G9D+IPU6aTxIPBjHCcXvg3CEh9K2fDLWvjIH6D6fwTIyheuwEqLUyhzLOALq8pkN+bgRw3HY4FBsMzxojZxP9DequLjAlQwVrbpIjhyIY4UYGQ/buhdBqPxlk3Gion2IMDQIz3kJe/ZS34I7uHkmD7VSQVgYDNyIAwsNCgfXGXoOBPjP9DKrOCAogA2etGTmTHAMcFwFZye7wS5QlVHGjoEw4A2qPCUBZ6AzNcQ5Q/YYRdO+YB1U3dsDwypLio4FJ3ECryIzWz6Cm3NgTRHN8HiPF6eHAGSbAdh8feFZkB7krzaHE9h2o85sDsiAbkIsXQMN+e2CtGyF0kzdwXCgU5++D/ouLQFV4OEU/g2Q/iNuIPNaKkQflAWBqexxGjhLDVUcL6IwSQN3SGVChe6FJg9dckCx6D1QBliDZLIAxo7eA8eyv4KE0BJqTrHkZvnL9DJKn+Twmt0NsGGHZy2Dn3kQYfsQ53Hh4/r4RNGz8AIpdzKEuaAF0RC2E57MmQgE3ATjuM/CPiANW7AqSfQJQ5vk362eQKmd3JrmXsoSRocpNIMnbB9zbceDIWUPmuHFQNMkISqa9DpUvNK6YDpW2s8DfwBK48WFQnhMCgzUBoLy0BrRVe5P0NWjPLdKUsJiR1tR1wGp8IeZwMgx/SrgRvjxuAziNcwLvyathLOcJHLflhRDYGRYFrNET2rJ5yvPLoas0tOj/oL8UpC4JHyTSU+6MNCS4gvKoAB5WiKG+MAQSg0WwLXQ/ZJ3xhao0FxB5hYCbUwAEfhEF3Td8QP2dAOQnPwFlxgrolUVq9TPoaX+ZB2nLc2Gk6awj1MU78HZZwJMid2Byb550JQwVO0NfxlJgdz14vWKeRAiK6DlQF28PLZdcoLNcBIO92bb6GTQ8Q/13RURT6tlH2gvXMlITLYD6uI+gp2ozdF0VQXumM6ivCqGvahM8kPiDItkeGo8tB025GFQ3xFrSr06zI3/4yde7oN7m0sWk5eKWDqK5JWJQvAHac9ygq3Adr9gTNNc3QG85rzPfHe5/7wDtPwuhp/Zz6CjyhaZzwi6ivfetHdH/oP77+3PJQOsuRnqkQdCa4wWqyx6gyecpL64GTaEX7ycXUJz4GJp1B4O0X/Hg0Xp1tFV+8Ei1k6c5coHofxBrrzQinbKYo0SVJ+wn6iurGHlY5gY911aDJnMFaHXXiDp9GQyvtKfUA9QFTtBZ7gPdit0tpFd9OpwwFmlA9D/o9yNLDpxIKmI8PMnNSNtviCLVpYTITzrXEGWaq4qos0WgOPdpCenIF+eRrurjB4k0PXopYZG6gMg/D/gNBUxhAbSAmKMAAAAASUVORK5CYII="
)

BEIAN_NUMBER = "川公网安备51150402000300号"
BEIAN_URL = "https://beian.mps.gov.cn/#/query/webSearch?code=51150402000300"

# 工信部 ICP 备案号：按《互联网信息服务管理办法》须在首页底部标明并链接工信部
ICP_NUMBER = "蜀ICP备2026076083号"
ICP_URL = "https://beian.miit.gov.cn/"

_INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI 简历优化 · 服务运行中</title>
<style>
  body { margin:0; min-height:100vh; display:flex; flex-direction:column;
         font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
         color:#1f2329; background:#f7f8fa; }
  main { flex:1; display:flex; align-items:center; justify-content:center; padding:32px; }
  .card { max-width:560px; background:#fff; border:1px solid #e5e6eb; border-radius:12px;
          padding:40px; box-shadow:0 2px 12px rgba(0,0,0,.04); }
  h1 { font-size:22px; margin:0 0 12px; }
  p { color:#646a73; line-height:1.8; margin:0 0 8px; }
  footer { text-align:center; padding:20px 16px 32px; color:#8f959e; font-size:13px; }
  footer a { display:inline-flex; align-items:center; gap:6px; color:#4e5969; text-decoration:none; }
  footer img { width:20px; height:20px; }
  footer .beian-row { display:flex; align-items:center; justify-content:center; gap:24px; flex-wrap:wrap; }
</style>
</head>
<body>
  <main>
    <div class="card">
      <h1>AI 简历优化服务</h1>
      <p>这是 AI 简历优化微信小程序的后端服务，当前运行正常。</p>
      <p>请在微信内搜索小程序使用完整功能。</p>
    </div>
  </main>
  <footer>
    <div class="beian-row">
      <a href="__ICP_URL__" rel="noreferrer" target="_blank">
        <span>__ICP_NUMBER__</span>
      </a>
      <a href="__BEIAN_URL__" rel="noreferrer" target="_blank">
        <img src="data:image/png;base64,__BEIAN_ICON__" alt="公安备案">
        <span>__BEIAN_NUMBER__</span>
      </a>
    </div>
  </footer>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    """对外域名首页，底部悬挂公安联网备案号（图标 + 可点击链接）。"""
    return (
        _INDEX_HTML.replace("__ICP_URL__", ICP_URL)
        .replace("__ICP_NUMBER__", ICP_NUMBER)
        .replace("__BEIAN_URL__", BEIAN_URL)
        .replace("__BEIAN_ICON__", BEIAN_ICON_B64)
        .replace("__BEIAN_NUMBER__", BEIAN_NUMBER)
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-resume-mini"}
