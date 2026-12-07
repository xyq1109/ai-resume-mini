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
- 历史记录可查看、可删除（结果页可本地编辑后复制）
- 输入内容自动保存，退出不丢失
- 支持分享给好友

## 效果展示

| 填写 JD + 简历 | AI 优化简历段落 | 面试自我介绍 |
|---|---|---|
| ![填写页](docs/fill.png) | ![结果页](docs/result.png) | ![自我介绍](docs/intro.png) |

## Agent 工作流

生成请求不再是一次大模型调用，而是一条显式状态机：

```
analyze → plan → act → verify →（repair → verify）* → finalize
```

| 节点 | 工具 | 产出 |
|---|---|---|
| analyze | `extract_jd_profile` / `extract_resume_profile` | JD 画像、简历结构化数据（板块/经历/要点） |
| plan | `plan_rewrite` | 板块新顺序、目标关键词、逐板块改写指令 |
| act | `rewrite_resume` | 结构化改写稿 |
| verify | 确定性校验 + `judge_draft` | 校验报告、各项指标得分 |
| repair | `repair_resume` | 只针对校验问题做最小修复，然后回到 verify |
| finalize | `generate_interview` / `write_review_notes` | 自我介绍、改写说明 |

设计要点：

- **结构化输出**：所有工具通过 function calling 强制产出 JSON Schema 规定的数据结构，不再靠字符串标记切分；结构校验失败会把 Pydantic 错误回灌给模型自修一次。
- **确定性校验兜底**：板块保留率、经历保留率、编造数字、JD 关键词覆盖率、篇幅比例、Markdown 符号都由 `app/agent/checks.py` 机器判定，模型无法自证清白。
- **有界修复循环**：校验不通过才进入 repair，最多 `AGENT_MAX_RETRIES` 轮；用尽后标记 `degraded` 交付，不会无限循环。
- **全链路可观测**：每个节点的工具、策略、token、耗时、校验结论写入 `agent_runs` 表，可通过 `/api/agent-runs/{id}` 查询。
- **降级路径**：策略按 forced_tool → required → auto → json_object 逐级降级；整条链路异常时回退到单轮调用（`AGENT_FALLBACK_LEGACY`）。
- **离线可测**：`AGENT_MOCK=true` 时由确定性桩函数替代大模型，不花钱不联网即可验证状态机、校验器与渲染器。

## 技术栈

**前端**：微信小程序原生（WXML / WXSS / JS）

**后端**：
- Python + FastAPI
- SQLAlchemy ORM
- SQLite（MVP 阶段，可平滑切换 PostgreSQL）
- Uvicorn ASGI 服务器

**大模型**：DeepSeek Chat API（OpenAI 兼容协议），function calling 强制结构化输出

**PDF 解析**：pdfplumber

## 项目结构

```
ai-resume-mini/
├── app/                    # 后端
│   ├── main.py            # FastAPI 入口，启动时自动建表
│   ├── config.py          # 环境变量配置
│   ├── database.py       # SQLAlchemy 连接
│   ├── models.py          # User / Generation / AgentRun 数据模型
│   ├── schemas.py         # Pydantic 请求响应模型
│   ├── prompts.py         # 旧版单轮 Prompt（降级路径使用）
│   ├── agent/             # Agent 工作流
│   │   ├── schemas.py     # 工具输入输出的结构化契约
│   │   ├── tools.py       # 工具注册与调用封装
│   │   ├── llm.py         # 结构化调用、策略降级、token 计量
│   │   ├── checks.py      # 确定性校验器
│   │   ├── graph.py       # 状态机编排
│   │   ├── render.py      # 结构化结果渲染为纯文本
│   │   ├── state.py       # 运行状态与步骤 trace
│   │   └── mock.py        # 离线桩函数
│   ├── routers/
│   │   ├── auth.py        # 登录接口
│   │   └── resume.py      # 生成 + 历史 + PDF 解析 + Agent 轨迹
│   └── services/
│       ├── llm.py         # 单轮调用（降级路径）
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
├── tests/                 # 离线测试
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
- **成本控制**：按用户每日生成次数限流 + 输入长度上限
- **Prompt 工程**：保留原简历结构，针对岗位类型优化，不编造经历；硬约束由校验器机器判定
- **PDF 解析**：pdfplumber 提取文字，用户不用手动复制

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /auth/login | 登录，返回 token 和今日剩余次数 |
| POST | /api/generate | 提交 JD + 简历 + 岗位类型，返回 AI 优化结果与 Agent 指标 |
| GET  | /api/history  | 当前用户历史记录 |
| DELETE | /api/history/{id} | 删除单条历史记录 |
| GET  | /api/agent-runs/{id} | 查询某次生成的 Agent 执行轨迹 |
| POST | /api/parse-pdf | 上传 PDF，返回提取的文字 |

## 测试

```bash
# 离线跑通状态机、校验器、渲染器与修复循环，不请求大模型
AGENT_MOCK=true python -m unittest discover -s tests -t . -v
```
