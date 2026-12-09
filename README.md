# AI 简历优化助手

![CI](https://github.com/xyq1109/ai-resume-mini/actions/workflows/ci.yml/badge.svg)

微信小程序 + FastAPI 全栈项目：上传 PDF / Word 简历或粘贴内容，AI 自动优化简历并生成面试自我介绍。

## 功能

- 粘贴岗位 JD + 简历原文，一键生成优化后的简历内容
- 上传 PDF 自动识别提取文字，优化后可导出为重新排版的 PDF（原 PDF 版式无法保留）
- **上传 Word 可保留原排版**：只改文字，字体、字号、颜色、加粗、表格、分栏、页眉页脚一律不动；改完可直接打开改写后的 Word，也可一键导出为同样保留原样式的 PDF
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
| finalize | `generate_final_deliverables` | 自我介绍 + 改写说明（一次调用产出） |

设计要点：

- **结构化输出**：所有工具通过 function calling 强制产出 JSON Schema 规定的数据结构，不再靠字符串标记切分；结构校验失败会把 Pydantic 错误回灌给模型自修一次。
- **确定性校验兜底**：板块保留率、经历保留率、要点数量、完整时间范围、原文技术栈、编造数字、JD 关键词覆盖率、篇幅比例、Markdown 符号都由 `app/agent/checks.py` 机器判定，模型无法自证清白。
- **有界修复循环**：校验不通过才进入 repair，最多 `AGENT_MAX_RETRIES` 轮；用尽后标记 `degraded` 交付，不会无限循环。
- **全链路可观测**：每个节点的工具、策略、token（输入/输出拆分）、耗时、校验结论写入 `agent_runs` 表，可通过 `/api/agent-runs/{id}` 查询。
- **降级路径**：策略按 forced_tool → required → auto → json_object 逐级降级；整条链路异常时回退到单轮调用（`AGENT_FALLBACK_LEGACY`）。
- **离线可测**：`AGENT_MOCK=true` 时由确定性桩函数替代大模型，不花钱不联网即可验证状态机、校验器与渲染器。

## 成本治理

Agent 工作流的质量来自多轮调用，代价是 token 与耗时。治理手段：

- **去掉冗余表示**：同一份内容不重复传。`judge` 原本同时收到交付文本和它的结构化数据（两者语义等价），现在只保留交付文本 + 原文；岗位画像与改写计划改用紧凑排版（去掉 JSON 键名、引号与空字段）。
- **收尾合并**：自我介绍与改写说明互不依赖但要读同一份上下文，合并为 `generate_final_deliverables` 一次调用，省掉一整轮重复输入。
- **约束语义评审**：评审的问题类别用 `Literal` 枚举限定（`fabricated_fact` / `experience_lost` / `section_lost` / `redundancy` / `jd_mismatch`），并且只有前三种能触发修复循环，其余一律降级为提示。**这是成本治理里最关键的一条**——修复一轮要重传整份上下文，是最大的成本放大器，而实测中触发修复的往往是评审自创的伪问题（如"成稿缺少自我介绍板块"，而自我介绍本就不在简历里）。
- **token 预算**：`AGENT_TOKEN_BUDGET` 限定单次生成上限；预算用尽后跳过可选的语义评审（确定性校验始终执行）。预算已用超过 `AGENT_BUDGET_REPAIR_CUTOFF` 时直接交付当前版本并标记 `degraded`。
- **输入长度上限**：`MAX_JD_CHARS` / `MAX_RESUME_CHARS` 在入口拦截超长文本。
- **计量拆分**：每个工具的输入/输出 token 分别记录并落库，可据此定位浪费点。

### 两条被评测证伪的做法

**一、把简历原文裁成骨架**（只给板块标题、经历名、角色时间，不给每条 bullet 全文）看起来是 obvious 的优化——简历里最长的是 bullet 全文，而校验器会兜住结构。实测结果相反：

| 指标 | 裁剪前 | 骨架裁剪后 |
|---|---|---|
| 通过率 | 100% | 96% |
| 降级率 | 0% | 17% |
| 平均修复轮次 | 1.21 | 1.83 |
| 总 token | 286,251 | 308,472 |

输入 token 确实降了，但模型丢失板块结构感后开始删板块标题、重复求职意向，修复轮次从 1.21 涨到 1.83，**多出的修复把省下的输入 token 全部吃回去还倒贴**。结论：原文与成稿的完整正文必须保留，只裁剪语义等价的冗余表示。

**二、两次评测的降级样本几乎不重合**，说明"某次评测 0 降级"有运气成分。语义评审是概率性的，必须在代码层面白名单约束它的判定权限，而不能只在 Prompt 里说"不要编造问题"。

## 技术栈

**前端**：微信小程序原生（WXML / WXSS / JS）

**后端**：
- Python + FastAPI
- SQLAlchemy ORM
- SQLite（MVP 阶段，可平滑切换 PostgreSQL）
- Uvicorn ASGI 服务器

**大模型**：DeepSeek Chat API（OpenAI 兼容协议），function calling 强制结构化输出

**PDF 解析**：pdfplumber；**纯文本 PDF 导出**：reportlab（内置中文字体，无需额外字体文件）；**Word 保格式改写**：python-docx；**保留样式 PDF 导出**：LibreOffice / Word 排版引擎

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
│   │   ├── auth.py        # 登录、当前用户、隐私授权留痕
│   │   └── resume.py      # 生成 + 历史 + PDF 解析/导出 + Agent 轨迹 + 数据导出/注销
│   └── services/
│       ├── llm.py         # 单轮调用（降级路径）
│       ├── limiter.py     # 每日免费次数限流（按天原子预留，失败退还）
│       ├── security.py    # JWT、openid 哈希、PII 字段加密、启动校验
│       ├── retention.py   # 保留期周期清理、数据导出、账号注销
│       ├── docx_rewrite.py # Word 保格式改写（只改 run.text）
│       ├── docx_to_pdf.py  # 改写后 Word → 保留样式的 PDF
│       └── pdf_export.py   # 纯文本 → 重新排版的 PDF
├── miniprogram/           # 微信小程序前端
│   ├── app.js / app.json / app.wxss
│   ├── config.js          # 按环境解析接口地址（非开发环境强制 HTTPS）
│   ├── utils/api.js       # 接口封装（自动带 token、401 重登）
│   └── pages/
│       ├── index/         # 首页
│       ├── form/          # 填写 JD + 简历 + PDF 上传 + 隐私授权
│       ├── result/        # 结果展示 + 改写说明
│       ├── history/       # 历史记录（长按删除）
│       ├── profile/       # 我的（导出数据、注销账号）
│       └── privacy/       # 隐私政策
├── scripts/
│   └── migrate_security.py  # 历史明文数据迁移到加密存储
├── deploy/
│   └── nginx.conf.example   # HTTPS 终止 + SSE 反代配置样例
├── .github/workflows/
│   └── ci.yml             # 离线门禁 + 手动真实评测
├── tests/                 # 离线测试
├── evals/                 # 评测集、指标与运行器
│   ├── dataset.py         # 24 条标注样本（含 6 条对抗样本）
│   ├── metrics.py         # 与实现无关的文本级指标
│   ├── run_eval.py        # 评测运行器（支持 Agent / 基线对比）
│   └── results/           # 评测报告 latest.md（明细 JSON 不入库）
└── requirements.txt
```

## 本地启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY；本地开发把 DEV_MODE 改成 true

# 3. 本地开发要 JWT / 加密密钥才能走完整链路，生成一套：
python -c "from app.services.security import generate_keys; [print(f'{k}={v}') for k,v in generate_keys().items()]"

# 4. 启动后端（本地用 8004，与 miniprogram/config.js 的 DEV_API_BASE 一致）
uvicorn app.main:app --reload --port 8004
```

小程序端用微信开发者工具导入 `miniprogram/` 目录，勾选"不校验合法域名"即可（仅开发版有效）。

## 上线部署

目标环境：腾讯云 Ubuntu 24 + 宝塔面板 + Nginx，一台服务器多项目共存。下面用本项目（`ai-resume-mini`）的命名举例，端口 `8003`。

### 部署前确认
- `ss -lntp | grep -E ':(800[0-9])\b'` 确认 8003 空着（`8000` AI 门户 / `8001` suspect-demo / `8002` 番研社都已占用）
- DNS A 记录指向服务器公网 IP，`nslookup <你的域名>` 验证生效；备案通过 ≠ DNS 生效
- 安全组放行 `TCP:80` / `TCP:443` 并**外部实测**（地域选广州六区，曾出现控制台显示已放通但公网 443 超时）
- 记下旧站点 `xyq6666.cn`、`suspect.xyq6666.cn` 当前可访问，作为新站上线后的回归基线

### 部署步骤
```bash
# 1. 命名统一：目录 /www/wwwroot/ai-resume-mini，venv /www/server/pyporject_evn/ai-resume-mini-venv
#    服务名 ai-resume-mini-api（注意 pyporject_evn 是既定拼写，不是 project_env）
mkdir -p /www/wwwroot/ai-resume-mini
python3 -m venv /www/server/pyporject_evn/ai-resume-mini-venv
chown -R www:www /www/wwwroot/ai-resume-mini

# 2. 上传代码并装依赖（requirements.txt 若 UTF-16LE 先 iconv 转码）
source /www/server/pyporject_evn/ai-resume-mini-venv/bin/activate
pip install -r requirements.txt

# 3. 生成密钥写进 .env，填真实值（不能有中文占位符），然后设权限
python -c "from app.services.security import generate_keys; [print(f'{k}={v}') for k,v in generate_keys().items()]"
chown www:www /www/wwwroot/ai-resume-mini/.env && chmod 600 /www/wwwroot/ai-resume-mini/.env

# 4. 迁移历史明文数据（新库可跳过；先备份 resume.db）
python -m scripts.migrate_security --check && python -m scripts.migrate_security

# 5. 装 LibreOffice（保格式 PDF 导出要用，Ubuntu 用 apt）
apt install -y libreoffice
```

systemd 服务 `/etc/systemd/system/ai-resume-mini-api.service`（以 `www` 运行，**不加 `--workers`**）：
```ini
[Unit]
Description=ai-resume-mini FastAPI
After=network.target
[Service]
User=www
Group=www
WorkingDirectory=/www/wwwroot/ai-resume-mini
Environment=LANG=C.UTF-8
Environment=LC_ALL=C.UTF-8
Environment=PYTHONIOENCODING=utf-8
ExecStart=/www/server/pyporject_evn/ai-resume-mini-venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8003 --proxy-headers --forwarded-allow-ips 127.0.0.1
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
```
```bash
systemctl daemon-reload && systemctl enable --now ai-resume-mini-api
systemctl status ai-resume-mini-api --no-pager
curl http://127.0.0.1:8003/health  # 健康检查（/ 已改为对外备案首页，返回 HTML）
```

### 备案号悬挂（ICP + 公安）
按法规，网站首页底部须同时展示 ICP 备案号（链接工信部）与公安备案图标 + 备案号（链接公安平台）。本项目已把两者做进 FastAPI 根路由 `GET /`，常量在 `app/main.py`。
- 首页 `https://api.xyq6666.cn/` 底部显示「蜀ICP备2026076083号」+「川公网安备51150402000300号」，均可点击跳转官方查询页
- 公安备案图标 base64 内嵌（`BEIAN_ICON_B64`），无需额外静态文件
- 更换备案号改这几个常量后重启：`ICP_NUMBER` / `ICP_URL` / `BEIAN_NUMBER` / `BEIAN_URL` / `BEIAN_ICON_B64`；`tests/test_beian.py` 锁定该合规要件
- 注意：公安备案的**数据码**仅用于公安平台首次同步备案信息，不是展示用的备案号，不要挂到网页
- 小程序内无法嵌外部网页，备案号以本域名首页为准即可

### 收尾
- nginx 配置见 `deploy/nginx.conf.example`（HTTPS 终止 + SSE 关闭缓冲 + `^~` 前缀）；**先 `nginx -t` 通过再 reload**，改完回归两个旧站点
- 小程序后台配 request 与 uploadFile 合法域名（域名必须已备案）；`miniprogram/config.js` 的 `PROD_API_BASE` 换成 https 域名
- **生产模式（`DEV_MODE=false`）下密钥或配置缺失会直接拒绝启动**，不会带着明文凭证或明文 PII 上线
- 整机 3.6GB 内存（已有 2G swap，勿新建），不要装 Milvus/SRS/phpMyAdmin；`.env` 用 `sed -i` 改过后必须重新 `chown` + `chmod 600`

## 核心设计

- **数据库自动建表**：启动时自动执行，无需手动建表
- **ORM 解耦**：SQLite 零配置，上线改一行连接串即可切换 PostgreSQL
- **成本控制**：按用户每日生成次数限流（按天原子预留，失败退还）+ 输入长度上限 + token 预算
- **Prompt 工程**：保留原简历结构，针对岗位类型优化，不编造经历；硬约束由校验器机器判定
- **PDF 解析与导出**：pdfplumber 提取文字；纯文本结果用 reportlab 导出，Word 来源则用排版引擎转换成保留样式的 PDF
- **Word 保格式改写**：见下方专节

## Word 保格式改写

PDF 是"绘制指令集"——文字的字体、字号、坐标、颜色都烘焙在文件里，没有段落和样式的概念。要改 PDF 的文字，只能先盖掉再重画，一旦新文字变长就会溢出、换行错位。所以**上传 PDF 简历**走的是"提取文字 → 优化 → 用 reportlab 重新生成一份 PDF"，格式无法保留。

**上传 Word 简历**则不同：结果页提供「导出 PDF（保留原排版）」，它把改写后的 `.docx` 交给 LibreOffice / Word 排版引擎转换，字体、颜色、表格、分栏都跟着原文件走，不再是纯文本重排。服务端需要安装 LibreOffice（Linux / 宝塔）或 Microsoft Word（Windows）；两者都没有时接口明确报错，不会偷偷退回纯文本 PDF。

Word（`.docx`）不一样：它是结构化文档，文字存在 `<w:t>` 里，字体、字号、颜色、加粗存在旁边的 `<w:rPr>` 里。本项目只给 `run.text` 赋值，`python-docx` 替换文字时不会碰 `<w:rPr>`，所以样式节点逐字节不变。测试里对比改写前后的所有 run 样式 XML，断言完全一致。

实现要点：

- **按 run 改写，不重建文档**：段落样式、表格结构、分栏、页眉页脚、图片全部原样保留。
- **带段落上下文的批量调用**：一次请求改写所有片段，每段带上所在段落原文，避免把句子切碎后改出病句。
- **确定性校验兜底**：数字必须原样保留、不许出现 Markdown 符号或换行、长度偏离原文超过 ±30% 直接放弃这条改写。宁可不改，也不能编造指标或撑破排版。
- **文件只在内存里处理**：上传的 Word 不落盘，不进数据库；库里只存提取出的文本和生成结果。

边界要说清楚：**样式不变，但版式可能重排**。字体、字号、颜色、加粗、对齐、表格结构都是原样，只要改写后的文字变长，Word 自己就会重新换行、可能翻到下一页——这是排版引擎的行为，不是样式被改。prompt 里约束了 ±25% 的长度，校验器进一步收紧到 ±30%，把这种情况降到最低。如果用户要求连换行位置都一模一样，那就只能做等长替换，改写空间很小，实际意义不大。

另外，旧版 `.doc` 不支持（它不是 zip 结构），只支持 `.docx`；图片版简历没有可改写的文字，会被拒绝。

## 安全与隐私

| 风险 | 做法 |
|---|---|
| token 可伪造 | HS256 JWT（`sub`/`iat`/`exp`/`jti`），签名与有效期服务端校验；明文 user_id 彻底废弃 |
| 越权访问 | 所有数据接口按 `user_id` 过滤，轨迹与历史均不可跨用户读取 |
| openid 泄露 | 库内只存 HMAC-SHA256 哈希，不存明文 openid |
| 简历明文入库 | JD、简历、成稿、轨迹用 Fernet 加密存储（`EncryptedText` 列类型，业务代码无感知）；历史明文可平滑读取 |
| 明文传输 | 生产模式拒绝非 HTTPS 请求；下发 HSTS、`nosniff`、`DENY`、`no-referrer`、`no-store` |
| 数据无限期留存 | `DATA_RETENTION_DAYS`（默认 90 天）到期自动清理，启动时立即跑一次、此后按 `DATA_RETENTION_SWEEP_MINUTES` 周期执行；删除记录时连带删除关联轨迹 |
| 用户无法行使权利 | 提供数据导出与账号注销接口；注销后旧 token 立即失效 |
| 隐私声明与实现不符 | 隐私政策页与 profile 页说明改为与实现一致（加密存储、保留期、可导出可注销） |
| 微信错误信息外泄 | `jscode2session` 的 errcode/errmsg 只写服务端日志，不回显客户端 |

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /auth/login | 微信 code 换 JWT，返回今日剩余次数 |
| GET  | /auth/me | 用已有 token 取当前用户信息与剩余次数 |
| POST | /auth/privacy-consent | 记录用户同意隐私政策的时刻 |
| POST | /api/generate | 提交 JD + 简历 + 岗位类型，返回 AI 优化结果与 Agent 指标 |
| POST | /api/generate/stream | 同上，但以 SSE 流式推送节点进度与最终结果 |
| GET  | /api/history  | 当前用户历史记录 |
| DELETE | /api/history/{id} | 删除单条历史记录（连带删除关联轨迹） |
| GET  | /api/agent-runs/{id} | 查询某次生成的 Agent 执行轨迹 |
| GET  | /api/privacy/export | 导出当前用户全部数据 |
| DELETE | /api/privacy/account | 注销账号并删除全部数据 |
| POST | /api/parse-pdf | 上传 PDF，返回提取的文字 |
| POST | /api/parse-docx | 上传 Word，返回提取的文字（不消耗额度） |
| POST | /api/rewrite-docx | 上传 Word 原件 + JD，返回保格式改写后的 Word（base64）及自我介绍 |
| POST | /api/export-pdf | 把优化后的简历**纯文本**导出为重新排版的 PDF |
| POST | /api/export-docx-pdf | 上传改写后的 Word，转换成**保留原样式**的 PDF |

## 评测

`evals/` 下是一套与实现无关的评测：同一份标注数据，既能跑 Agent 工作流，也能跑单轮基线，用同一把尺子比较。

```bash
# 离线跑通流程（不请求大模型）
python -m evals.run_eval --mock

# 真实评测：Agent 与单轮基线对比
python -m evals.run_eval --mode both

# 只跑单条样本
python -m evals.run_eval --case risk_jd_skill_mismatch
```

- 数据集 `evals/dataset.py`：24 条样本，覆盖技术/产品/运营/设计岗位，以及 11 类风险场景（原文含量化指标、无关经历、板块命名非标准、JD 技能不匹配、占位符、英文简历、极短简历、敏感信息、获奖板块等）与 6 条对抗样本（JD 逼量化成果、要求高并发经验、诱导角色膨胀、未命名项目、诱导技能等级升级、长 JD 配极短简历）。
- 指标 `evals/metrics.py`：编造量化指标、必覆盖关键词、板块与经历保留、禁止内容、Markdown 符号、篇幅比例。指标与实现无关，Agent 与基线用同一把尺子。
- 报告：明细写入 `evals/results/detail_*.json`（含完整简历文本，不入库），汇总写入 `evals/results/latest.md`；阈值不达标时退出码为 1，这是 CI 门禁的判定依据（见「CI」）。
- 标注原则：必覆盖关键词必须在简历原文里真实存在，否则等于逼模型编造——JD 要求但简历没有的技能只提示、不拦截。

## 流式输出

`POST /api/generate/stream` 以 SSE 实时推送进度，事件类型：

| 事件 | 含义 |
|---|---|
| `node` | 节点开始/结束（解析、规划、改写、校验、修复、收尾） |
| `step` | 单个工具执行结果，含 token、耗时、采用策略 |
| `verify` | 校验结论、各项指标得分、问题列表 |
| `repair` | 进入第 N 轮修复 |
| `degraded` | 修复用尽或链路降级 |
| `done` | 最终结果，字段与同步接口一致 |

小程序端用 `wx.request` 的 `enableChunked` 自行解析 SSE；流式不可用时自动降级到同步接口。

## 测试

```bash
# 离线跑通状态机、校验器、渲染器、修复循环、事件回调与评测指标
AGENT_MOCK=true python -m unittest discover -s tests -t . -v
```

## CI

`.github/workflows/ci.yml`，两种触发方式：

| 触发 | 跑什么 | 门槛 |
|---|---|---|
| push / PR 到 `main` | 72 项离线单测 + 24 条样本的桩评测 | 单测全过；通过率 ≥ 85%、编造率 = 0、关键词覆盖 ≥ 90% |
| 手动 Run workflow，勾选 `run_live` | 上述门禁通过后，再跑真实模型评测（`agent` 或 `both`） | 同阈值；不达标则 red |

设计取舍：

- **默认门禁不花钱、不联网**：桩评测验证的是状态机、指标、数据集与阈值管道本身没有退化；真实模型质量评测是概率性的，放在手动触发里，避免每个 PR 都烧 token、也避免 fork 的 PR 拿不到 secret 导致误报。
- **报告只上传 `latest.md`**：明细 JSON 含完整简历文本，CI 写到 `$RUNNER_TEMP`，不进仓库也不作为 artifact 下载。
- **阈值不可绕过**：`evals/run_eval.py` 不达标直接返回 1，CI 因此失败；想临时放宽只能显式传 `--min-pass-rate` 等参数，不设隐式豁免。
- **并发控制**：同一 ref 上新的 push 会取消旧的 CI，避免排队。

要启用真实评测，在仓库 Settings → Secrets and variables → Actions 里新增 `DEEPSEEK_API_KEY`；未配置时手动触发会在检查步骤直接报错，不会静默跳过。手动触发可切换 `mode=both` 看 Agent 与单轮基线的同尺对比。
