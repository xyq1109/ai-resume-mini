# AI 简历优化助手

一个微信小程序 + FastAPI 全栈项目：粘贴目标岗位 JD 和简历原文，AI 自动优化简历段落并生成 60 秒面试自我介绍。

## 功能

- 粘贴岗位 JD + 简历原文，一键生成优化后的简历经历段落
- 自动生成 60 秒面试自我介绍
- 每日免费 3 次，超出需等待次日（成本控制）
- 历史记录可查看、可复制
- 微信登录（DEV 模式支持 mock 用户）

## 效果展示

| 填写 JD + 简历 | AI 优化简历段落 | 面试自我介绍 |
|---|---|---|
| ![填写页](docs/fill.png) | ![结果页](docs/result.png) | ![自我介绍](docs/intro.png) |

## 技术栈

**前端**：微信小程序原生（WXML / WXSS / JS）

**后端**：
- Python 3.11 + FastAPI
- SQLAlchemy ORM
- SQLite（MVP 阶段，可平滑切换 PostgreSQL）
- Uvicorn ASGI 服务器

**大模型**：DeepSeek Chat API（OpenAI 兼容协议）

## 项目结构

```
ai-resume-mini/
├── app/                    # 后端
│   ├── main.py            # FastAPI 入口，启动时自动建表
│   ├── config.py          # 环境变量配置
│   ├── database.py       # SQLAlchemy 连接
│   ├── models.py          # User / Generation 数据模型
│   ├── schemas.py         # Pydantic 请求响应模型
│   ├── prompts.py         # 大模型 Prompt 模板
│   ├── routers/
│   │   ├── auth.py        # 登录接口
│   │   └── resume.py      # 生成接口 + 历史记录
│   └── services/
│       ├── llm.py         # DeepSeek API 调用
│       └── limiter.py     # 每日免费次数限流
├── miniprogram/           # 微信小程序前端
│   ├── app.js / app.json / app.wxss
│   ├── utils/api.js       # 接口封装
│   └── pages/
│       ├── index/         # 首页
│       ├── form/          # 填写 JD + 简历
│       ├── result/        # 结果展示
│       ├── history/       # 历史记录
│       └── profile/      # 我的
└── requirements.txt
```

## 本地启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 3. 启动后端
uvicorn app.main:app --reload --port 8000
```

小程序端用微信开发者工具导入 `miniprogram/` 目录，勾选"不校验合法域名"即可。

## 核心设计

- **数据库自动建表**：`Base.metadata.create_all()` 在服务启动时自动执行，无需手动建表
- **ORM 解耦**：SQLite 零配置跑 MVP，上线时改一行连接串即可切换 PostgreSQL
- **成本控制**：按用户每日生成次数限流，避免大模型 API 费用失控
- **Prompt 工程**：约束模型"不得编造用户未提及的经历"，降低幻觉

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /auth/login | 登录，返回 token 和今日剩余次数 |
| POST | /api/generate | 提交 JD + 简历，返回 AI 优化结果 |
| GET  | /api/history  | 当前用户历史记录 |
