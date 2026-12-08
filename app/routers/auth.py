import json
import logging
from urllib.parse import parse_qs

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import LoginResponse
from app.services.limiter import remaining_today
from app.services.security import (
    SecurityError,
    create_access_token,
    decode_access_token,
    hash_openid,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

WX_CODE2SESSION = "https://api.weixin.qq.com/sns/jscode2session"


def _get_or_create_user(db: Session, openid: str) -> User:
    """按 openid 哈希查或建用户。库里不保存明文 openid。"""
    digest = hash_openid(openid)
    user = db.query(User).filter(User.openid_hash == digest).first()
    if user:
        return user
    user = User(openid_hash=digest)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """统一用户识别。

    - DEV_MODE=true：读 X-Mock-User-Id，仅供本地开发，生产模式此通道完全关闭。
    - DEV_MODE=false：只认 Authorization: Bearer <JWT>，签名与有效期由服务端校验。
    """
    if settings.DEV_MODE:
        mock_id = request.headers.get("X-Mock-User-Id", "").strip()
        if not mock_id:
            raise HTTPException(status_code=401, detail="缺少 X-Mock-User-Id（开发模式）")
        return _get_or_create_user(db, f"mock_{mock_id}")

    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")

    try:
        user_id = decode_access_token(auth[7:].strip())
    except SecurityError as e:
        raise HTTPException(status_code=401, detail=str(e))

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="登录凭证无效，请重新登录")
    return user


async def _exchange_code_for_openid(code: str) -> str:
    """用小程序 code 换取 openid。

    微信返回的 errcode/errmsg 只写进服务端日志，不回显给客户端——
    避免把 appid、secret 相关线索暴露出去。
    """
    params = {
        "appid": settings.WX_APPID,
        "secret": settings.WX_SECRET,
        "js_code": code,
        "grant_type": "authorization_code",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(WX_CODE2SESSION, params=params)
            data = resp.json()
    except Exception:
        logger.exception("请求微信 jscode2session 失败")
        raise HTTPException(status_code=502, detail="微信登录服务暂时不可用，请稍后重试")

    if not isinstance(data, dict) or "openid" not in data:
        logger.warning("微信登录失败 errcode=%s errmsg=%s", data.get("errcode"), data.get("errmsg"))
        raise HTTPException(status_code=401, detail="微信登录失败，请重新进入小程序")

    return data["openid"]


@router.post("/login", response_model=LoginResponse)
async def login(request: Request, db: Session = Depends(get_db)):
    """小程序端调用 wx.login() 拿到 code，传给本接口换取 JWT。

    code 可能来自三种位置，全部兼容：
    - JSON body（wx.request 默认，小程序实际用的方式）
    - form 表单（application/x-www-form-urlencoded）
    - URL 查询参数（旧调用方式）
    """
    code = request.query_params.get("code", "") or ""
    if not code:
        body = await request.body()
        if body:
            text = body.decode("utf-8", "replace")
            # 先按 JSON 解析（小程序 wx.request 默认 Content-Type: application/json）
            try:
                payload = json.loads(text)
                if isinstance(payload, dict):
                    code = str(payload.get("code") or "")
            except (ValueError, TypeError):
                pass
            # 再按表单解析兜底
            if not code:
                try:
                    form = parse_qs(text, keep_blank_values=False)
                    code = (form.get("code") or [""])[0]
                except (ValueError, TypeError):
                    pass

    if settings.DEV_MODE:
        openid = "mock_dev-user"
    else:
        if not code:
            raise HTTPException(status_code=400, detail="缺少 code")
        openid = await _exchange_code_for_openid(code)

    user = _get_or_create_user(db, openid)

    return LoginResponse(
        token=create_access_token(user.id),
        remaining_today=remaining_today(db, user.id),
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
    )


@router.get("/me")
def current_user_info(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """用已有 token 换取当前用户信息与剩余次数，避免为刷新配额重复走微信登录。"""
    return {
        "user_id": user.id,
        "remaining_today": remaining_today(db, user.id),
        "privacy_agreed_at": user.privacy_agreed_at,
    }


@router.post("/privacy-consent")
def record_privacy_consent(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """记录用户同意隐私政策的时刻，作为合规留痕。"""
    from datetime import datetime

    if user.privacy_agreed_at is None:
        user.privacy_agreed_at = datetime.now()
        db.commit()
    return {"ok": True, "agreed_at": user.privacy_agreed_at}
