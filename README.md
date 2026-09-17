# AI 简历优化助手

微信小程序 + FastAPI 全栈项目：上传 PDF 简历或粘贴内容，AI 自动优化简历并生成面试自我介绍。

## 功能

- 粘贴岗位 JD + 简历原文，一键生成优化后的简历内容
- 上传 PDF 自动识别提取文字
- 自动生成 60 秒面试自我介绍
- 改写说明：告诉你 AI 改了哪几处、为什么改
- 岗位类型选择（技术/产品/运营/设计），针对性优化
- 保留原简历结构，只优化文字
- 每日免费 3 次，超出需等待次日
- 历史记录可查看、可编辑、可删除
- 输入内容自动保存，退出不丢失
- 支持分享给好友

## 效果展示

| 填写 JD + 简历 | AI 优化简历段落 | 面试自我介绍 |
|---|---|---|
| ![填写页](docs/fill.png) | ![结果页](docs/result.png) | ![自我介绍](docs/intro.png) |

## 技术栈

**前端**：微信小程序原生（WXML / WXSS / JS）

**后端**：
- Python + FastAPI
- SQLAlchemy ORM
- SQLite（MVP 阶段，可平滑切换 PostgreSQL）
- Uvicorn ASGI 服务器

**大模型**：DeepSeek Chat API（OpenAI 兼容协议）

**PDF 解析**：pdfplumber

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
│   │   └── resume.py      # 生成 + 历史 + PDF 解析
│   └── services/
│       ├── llm.py         # DeepSeek API 调用
│       └── limiter.py     # 每日免费次数限流
├── miniprogram/           # 微信小程序前端
│   ├── app.js / app.json / app.wxss
│   ├── utils/api.js       # 接口封装
│   └── pages/
│       ├── index/         # 首页
│       ├── form/          # 填写 JD + 简历 + PDF 上传
│       ├── result/        # 结果展示 + 改写说明
│       ├── history/       # 历史记录（长按删除）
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

- **数据库自动建表**：启动时自动执行，无需手动建表
- **ORM 解耦**：SQLite 零配置，上线改一行连接串即可切换 PostgreSQL
- **成本控制**：按用户每日生成次数限流
- **Prompt 工程**：保留原简历结构，针对岗位类型优化，不编造经历
- **PDF 解析**：pdfplumber 提取文字，用户不用手动复制

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /auth/login | 登录，返回 token 和今日剩余次数 |
| POST | /api/generate | 提交 JD + 简历 + 岗位类型，返回 AI 优化结果 |
| GET  | /api/history  | 当前用户历史记录 |
| DELETE | /api/history/{id} | 删除单条历史记录 |
| POST | /api/parse-pdf | 上传 PDF，返回提取的文字 |
