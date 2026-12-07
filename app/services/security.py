"""安全基础设施：JWT 签发校验、openid 哈希、PII 字段加密。

三件事对应三类上线硬伤：

1. 鉴权：token 不再是明文 user_id，而是带签名与有效期的 JWT。
   改一个数字就能冒充任意用户的问题从根上消失。
2. 隐私：openid 不明文入库，改存 HMAC 哈希——库泄露也无法反推微信用户身份。
3. 隐私：简历、JD、成稿、Agent 轨迹都是 PII，落库前用 Fernet 加密。

密钥全部来自环境变量，缺失时生产模式直接拒绝启动（见 validate_production_config）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.types import Text, TypeDecorator

from app.config import settings

logger = logging.getLogger(__name__)

JWT_ALGORITHM = "HS256"
# 加密字段的版本前缀：便于将来换算法时区分，并让历史明文可被识别
CIPHER_PREFIX = "enc:v1:"


class SecurityError(RuntimeError):
    """安全配置或凭证校验失败。"""


# ---------- 密钥获取 ----------

def _require_secret(name: str, value: str) -> str:
    if not value or len(value) < 32:
        raise SecurityError(
            f"{name} 未配置或长度不足 32 位。"
            f"生成方式：python -c \"import secrets; print(secrets.token_urlsafe(48))\""
        )
    return value


def jwt_secret() -> str:
    return _require_secret("JWT_SECRET", settings.JWT_SECRET)


def openid_pepper() -> str:
    return _require_secret("OPENID_PEPPER", settings.OPENID_PEPPER)


def _fernet() -> Fernet:
    key = settings.DATA_ENCRYPTION_KEY
    if not key:
        raise SecurityError(
            "DATA_ENCRYPTION_KEY 未配置。生成方式："
            "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    try:
        return Fernet(key.encode() if isinstance(key, str) else key)
    except (ValueError, TypeError) as e:
        raise SecurityError(f"DATA_ENCRYPTION_KEY 不是合法的 Fernet 密钥：{e}") from e


# ---------- JWT ----------

def create_access_token(user_id: int) -> str:
    """签发访问令牌。sub 存 user_id，附带签发时间、过期时间与随机 jti。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> int:
    """校验并解出 user_id。任何异常都收敛成 SecurityError，不泄露具体原因。"""
    try:
        payload = jwt.decode(token, jwt_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as e:
        raise SecurityError("登录已过期，请重新登录") from e
    except jwt.InvalidTokenError as e:
        raise SecurityError("登录凭证无效，请重新登录") from e

    sub = payload.get("sub")
    try:
        return int(sub)
    except (TypeError, ValueError) as e:
        raise SecurityError("登录凭证无效，请重新登录") from e


# ---------- openid ----------

def hash_openid(openid: str) -> str:
    """openid 不可逆哈希。登录时用它查库，库里不出现真实 openid。"""
    return hmac.new(
        openid_pepper().encode("utf-8"), openid.encode("utf-8"), hashlib.sha256
    ).hexdigest()


# ---------- 字段加密 ----------

def encrypt_text(plain: str) -> str:
    """加密明文。已加密的值原样返回，避免迁移脚本与正常写入混用时二次加密。"""
    if plain is None:
        return plain
    if plain.startswith(CIPHER_PREFIX):
        return plain
    return CIPHER_PREFIX + _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_text(stored: str) -> str:
    """解密。历史明文（无前缀）原样返回，实现平滑迁移。"""
    if stored is None:
        return stored
    if not stored.startswith(CIPHER_PREFIX):
        return stored
    token = stored[len(CIPHER_PREFIX):]
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as e:
        # 密钥轮换或数据损坏：不能静默返回密文，否则会当成正文展示给用户
        raise SecurityError("数据解密失败：密钥不匹配或数据已损坏") from e


class EncryptedText(TypeDecorator):
    """SQLAlchemy 列类型：写入时加密、读取时解密，业务代码无感知。

    幂等性：已带前缀的值不会二次加密，便于迁移脚本与正常写入混用。
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return encrypt_text(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return decrypt_text(value)


# ---------- 启动校验 ----------

def validate_production_config() -> list[str]:
    """生产模式（DEV_MODE=false）下的强制校验，返回警告列表。

    任何一项不满足都抛 SecurityError —— 宁可启动失败，也不能带着明文 token
    或明文 PII 上线。
    """
    warnings: list[str] = []
    if settings.DEV_MODE:
        warnings.append(
            "DEV_MODE=true：跳过微信登录，用 X-Mock-User-Id 识别用户，仅限本地开发"
        )
        return warnings

    jwt_secret()
    openid_pepper()
    _fernet()

    if not settings.WX_APPID or not settings.WX_SECRET:
        raise SecurityError("生产模式必须配置 WX_APPID 与 WX_SECRET")

    if settings.CORS_ORIGINS.strip() in ("", "*"):
        raise SecurityError("生产模式必须配置具体的 CORS_ORIGINS，不允许通配")

    if settings.PUBLIC_BASE_URL and not settings.PUBLIC_BASE_URL.startswith("https://"):
        raise SecurityError("PUBLIC_BASE_URL 必须是 https://")

    if settings.JWT_EXPIRE_MINUTES > 60 * 24 * 30:
        warnings.append(f"JWT 有效期 {settings.JWT_EXPIRE_MINUTES} 分钟偏长，建议不超过 30 天")

    if settings.DATA_RETENTION_DAYS <= 0:
        warnings.append("DATA_RETENTION_DAYS<=0：历史记录不会自动清理，注意合规风险")

    return warnings


def generate_keys() -> dict[str, str]:
    """生成一套新密钥，用于初始化 .env。"""
    return {
        "JWT_SECRET": secrets.token_urlsafe(48),
        "OPENID_PEPPER": secrets.token_urlsafe(48),
        "DATA_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
    }
