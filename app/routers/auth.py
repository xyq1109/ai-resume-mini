import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.schemas import LoginResponse
from app.services.limiter import remaining_today
from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """
    统一用户识别：
    - DEV_MODE=true：读请求头 X-Mock-User-Id，没有就用 'dev-user'
    - DEV_MODE=false：读 Authorization: Bearer <token>，token 即 user_id
    上线正式微信登录时，把 /auth/login 里的 code 换 openid 逻辑接上即可。
    """
    if settings.DEV_MODE:
        mock_id = request.headers.get("X-Mock-User-Id", "dev-user")
        openid = f"mock_{mock_id}"
    else:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="未登录")
        # MVP：token 直接存的是 user_id
        token = auth[7:]
        try:
            user_id = int(token)
        except ValueError:
            raise HTTPException(status_code=401, detail="token 非法")
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=401, detail="用户不存在")
        return user

    # 查或建
    user = db.query(User).filter(User.openid == openid).first()
    if not user:
        user = User(openid=openid)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@router.post("/login", response_model=LoginResponse)
async def login(code: str = "", db: Session = Depends(get_db)):
    """
    小程序端调用 wx.login() 拿到 code，传给本接口。
    MVP 阶段 DEV_MODE=true 时直接走 mock；正式时取消下面注释接微信接口。
    """
    if settings.DEV_MODE:
        # DEV 模式：用固定 openid 即可，前端不用管 code
        openid = "mock_dev-user"
    else:
        if not code:
            raise HTTPException(status_code=400, detail="缺少 code")
        url = (
            f"https://api.weixin.qq.com/sns/jscode2session"
            f"?appid={settings.WX_APPID}&secret={settings.WX_SECRET}"
            f"&js_code={code}&grant_type=authorization_code"
        )
        async with httpx.AsyncClient() as client:
            resp = await client.get(url)
            data = resp.json()
        if "openid" not in data:
            raise HTTPException(status_code=400, detail=f"微信登录失败: {data}")
        openid = data["openid"]

    user = db.query(User).filter(User.openid == openid).first()
    if not user:
        user = User(openid=openid)
        db.add(user)
        db.commit()
        db.refresh(user)

    return LoginResponse(
        token=str(user.id),
        remaining_today=remaining_today(db, user.id),
    )
