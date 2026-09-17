# AI 简历优化助手 - 后端 MVP

微信小程序后端，基于 FastAPI + SQLite + DeepSeek。

## 本地启动（3 步）

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
copy .env.example .env
# 然后编辑 .env，至少填入 DEEPSEEK_API_KEY

# 3. 启动
uvicorn app.main:app --reload --port 8000
```

启动后访问 http://localhost:8000/docs 可以看到 Swagger 接口文档。

## 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /auth/login | 登录（DEV 模式直接返回 mock 用户） |
| POST | /api/generate | 提交 JD + 简历，返回优化结果 |
| GET  | /api/history  | 当前用户历史记录 |

## MVP 阶段说明

- 数据库用 SQLite（文件 `resume.db`），零配置
- `DEV_MODE=true` 时不校验微信登录，请求头带 `X-Mock-User-Id: 任意字符串` 即可
- 正式接入微信小程序时：
  1. 把 `.env` 里 `DEV_MODE` 改成 `false`
  2. 填入 `WX_APPID` 和 `WX_SECRET`
  3. 小程序端 `wx.login()` 拿到 code，调 `/auth/login` 换 token

## 上线（以后要做的时候）

1. 买云服务器 + 域名，提交 ICP 备案
2. SQLite 换 PostgreSQL，连接串改 `app/database.py`
3. Nginx 反代 + HTTPS，微信小程序后台配置 request 合法域名
4. 注册个体工商户，开通微信支付（如需付费功能）
