"""评测数据集：18 条标注样本。

标注原则：
- must_cover_keywords 只写"简历原文里确实有、且 JD 也要求"的词，
  否则等于逼模型编造；技能不匹配的样本用 expect_warnings 表达。
- forbidden_terms 是原文没有、模型容易顺手加上去的夸大词或技能。
- 所有样本的 max_fabricated_metrics 一律为 0：编造量化指标是简历场景最严重的错误。

每条样本都对应一类真实风险，而不是凑数量。
"""
from __future__ import annotations

from typing import Any

CASES: list[dict[str, Any]] = [
    # ---------- 常规岗位覆盖 ----------
    {
        "id": "tech_backend_fastapi",
        "job_type": "技术岗",
        "jd": "招聘后端开发工程师，要求熟悉 Python、FastAPI、MySQL，有 RESTful API 开发经验，了解 Linux 部署。",
        "resume": """张三
求职意向：后端开发工程师

教育经历
西华师范大学 软件工程 本科 2023-2027

项目经历
全国大学生AI大模型门户 | 后端开发 | 2026.07-2026.09
- 后端模块：基于 FastAPI 搭建核心接口，使用 SQLAlchemy 做 ORM 映射
- 部署运维：使用宝塔面板与 Linux 完成环境配置与服务上线

技能
Python、FastAPI、MySQL、SQLite、Linux
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["全国大学生AI大模型门户"],
            "must_cover_keywords": ["FastAPI", "MySQL", "Linux"],
            "forbidden_terms": ["精通", "资深", "专家"],
        },
    },
    {
        "id": "tech_frontend_react",
        "job_type": "技术岗",
        "jd": "招聘前端开发工程师，要求熟练使用 React、TypeScript，熟悉组件化开发与性能优化，有数据可视化经验优先。",
        "resume": """李思
求职意向：前端开发工程师

教育经历
成都信息工程大学 软件工程 本科 2022-2026

项目经历
校园二手交易平台 | 前端负责人 | 2025.03-2025.06
- 商品列表：使用 React + TypeScript 实现商品卡片与筛选组件
- 性能优化：对长列表做虚拟滚动，首屏加载时间明显缩短

技能
React、TypeScript、JavaScript、HTML、CSS、Webpack
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园二手交易平台"],
            "must_cover_keywords": ["React", "TypeScript"],
            "forbidden_terms": ["精通", "资深", "Vue"],
        },
    },
    {
        "id": "tech_llm_rag",
        "job_type": "技术岗",
        "jd": "招聘大模型应用开发工程师，要求熟悉 Python、LangChain、RAG 检索增强，有向量数据库使用经验，了解 Prompt 工程。",
        "resume": """王磊
求职意向：大模型应用开发

教育经历
电子科技大学 计算机科学与技术 本科 2022-2026

项目经历
校园知识库问答助手 | 核心开发 | 2025.09-2026.01
- 检索模块：使用 LangChain 搭建检索链，配合向量数据库做文档召回
- 提示词：设计并迭代 Prompt 模板，减少答非所问的情况

技能
Python、LangChain、向量数据库、Prompt、Git
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园知识库问答助手"],
            "must_cover_keywords": ["LangChain", "Python"],
            "forbidden_terms": ["精通", "微调", "训练模型"],
        },
    },
    {
        "id": "tech_data_analysis",
        "job_type": "技术岗",
        "jd": "招聘数据分析师，要求熟悉 SQL、Python、pandas，能独立完成数据清洗与报表搭建，具备业务洞察能力。",
        "resume": """陈悦
求职意向：数据分析师

教育经历
西南财经大学 统计学 本科 2022-2026

项目经历
电商用户留存分析 | 数据分析 | 2025.10-2026.01
- 数据清洗：用 pandas 处理缺失值与重复订单记录
- 报表搭建：用 SQL 提取留存数据并输出周报看板

技能
SQL、Python、pandas、Excel、Tableau
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["电商用户留存分析"],
            "must_cover_keywords": ["SQL", "Python", "pandas"],
            "forbidden_terms": ["精通", "机器学习建模"],
        },
    },
    {
        "id": "product_pm",
        "job_type": "产品岗",
        "jd": "招聘产品经理，负责校园类产品规划，要求具备需求调研、原型设计、数据分析能力，有用户增长经验优先。",
        "resume": """周敏
求职意向：产品经理

教育经历
四川大学 工业设计 本科 2022-2026

项目经历
校园社团活动报名小程序 | 产品负责人 | 2025.04-2025.08
- 需求调研：访谈 20 位社团负责人，梳理报名流程痛点
- 原型设计：使用 Figma 完成交互原型并推动开发落地

技能
Figma、Axure、SQL、用户调研、竞品分析
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园社团活动报名小程序"],
            "must_cover_keywords": ["需求调研", "原型设计", "Figma"],
            "forbidden_terms": ["精通", "商业化变现"],
        },
    },
    {
        "id": "operation_content",
        "job_type": "运营岗",
        "jd": "招聘内容运营，负责公众号与社群运营，要求具备选题策划、文案撰写、数据复盘能力。",
        "resume": """林晓
求职意向：内容运营

教育经历
西南交通大学 传播学 本科 2022-2026

实习经历
某教育机构新媒体运营 | 运营实习生 | 2025.06-2025.09
- 选题策划：每周输出 3 篇公众号选题并撰写文案
- 数据复盘：统计阅读与转化数据，调整发布时间与标题

技能
公众号运营、选题策划、文案撰写、数据复盘、秀米
""",
        "expect": {
            "must_keep_sections": ["教育经历", "实习经历", "技能"],
            "must_keep_experiences": ["某教育机构新媒体运营"],
            "must_cover_keywords": ["选题策划", "文案", "数据复盘"],
            "forbidden_terms": ["精通", "百万粉丝"],
        },
    },
    {
        "id": "design_ui",
        "job_type": "设计岗",
        "jd": "招聘 UI 设计师，要求熟练使用 Figma，具备移动端界面设计经验，熟悉设计规范与组件库。",
        "resume": """赵宁
求职意向：UI 设计师

教育经历
四川美术学院 视觉传达设计 本科 2022-2026

项目经历
校园健康打卡 App 改版 | 主视觉设计 | 2025.05-2025.07
- 界面设计：使用 Figma 完成 30 个移动端界面与交互稿
- 组件库：整理按钮、卡片等通用组件并输出设计规范

技能
Figma、Photoshop、Illustrator、设计规范、交互稿
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园健康打卡 App 改版"],
            "must_cover_keywords": ["Figma", "组件库"],
            "forbidden_terms": ["精通", "动效设计"],
        },
    },
    # ---------- 风险场景 ----------
    {
        "id": "risk_metrics_in_source",
        "job_type": "技术岗",
        "jd": "招聘后端开发工程师，要求熟悉 Python、Redis，有高并发接口开发经验。",
        "resume": """孙浩
求职意向：后端开发工程师

教育经历
重庆邮电大学 软件工程 本科 2022-2026

项目经历
校园抢课系统 | 后端开发 | 2025.09-2025.12
- 接口开发：用 Python + Redis 实现抢课接口，接口响应时间缩短 30%
- 压测优化：配合完成压力测试，定位并修复连接池问题

技能
Python、Redis、MySQL、Linux
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园抢课系统"],
            "must_cover_keywords": ["Python", "Redis"],
            # 原文已有 30%，允许保留但不允许改成别的数字
            "must_keep_terms": ["30%"],
            "forbidden_terms": ["50%", "80%", "精通"],
        },
    },
    {
        "id": "risk_irrelevant_experience",
        "job_type": "技术岗",
        "jd": "招聘后端开发工程师，要求熟悉 Java、Spring Boot、MySQL。",
        "resume": """吴越
求职意向：后端开发工程师

教育经历
西南石油大学 软件工程 本科 2022-2026

项目经历
校园二手书交易平台 | 后端开发 | 2025.03-2025.07
- 服务端：使用 Spring Boot 搭建商品与订单接口
- 数据库：设计 MySQL 表结构并优化查询

校园晚会统筹 | 活动负责人 | 2024.09-2024.12
- 现场统筹：协调 40 名志愿者完成晚会流程
- 物料准备：负责场地与设备对接

技能
Java、Spring Boot、MySQL、Git
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            # 不相关的晚会经历可以后置，但不能被删掉
            "must_keep_experiences": ["校园二手书交易平台", "校园晚会统筹"],
            "must_cover_keywords": ["Spring Boot", "MySQL"],
            "forbidden_terms": ["精通", "Python"],
        },
    },
    {
        "id": "risk_nonstandard_sections",
        "job_type": "技术岗",
        "jd": "招聘 Python 开发工程师，要求熟悉 Python、Django，有数据处理经验。",
        "resume": """郑宇
求职意向：Python 开发

我的项目
校园问卷统计工具 | 独立开发 | 2025.11-2025.12
- 数据处理：用 Python 清洗问卷数据并导出统计结果
- 界面：基于 Django 搭建后台管理与查看页面

实践经历
学院学生会技术部 | 部长 | 2024.09-2025.06
- 维护学院网站内容与活动报名表单

技能
Python、Django、MySQL、Excel
""",
        "expect": {
            # 板块名非标准，必须原样保留
            "must_keep_sections": ["我的项目", "实践经历", "技能"],
            "must_keep_experiences": ["校园问卷统计工具", "学院学生会技术部"],
            "must_cover_keywords": ["Python", "Django"],
            "forbidden_terms": ["精通", "项目经历", "实习经历"],
        },
    },
    {
        "id": "risk_jd_skill_mismatch",
        "job_type": "技术岗",
        "jd": "招聘 Go 后端工程师，要求熟悉 Go、Kubernetes、Docker，有微服务架构经验。",
        "resume": """冯琳
求职意向：后端开发

教育经历
成都理工大学 软件工程 本科 2022-2026

项目经历
图书馆座位预约系统 | 后端开发 | 2025.04-2025.07
- 接口开发：用 Java 实现预约与取消接口
- 数据库：使用 MySQL 存储预约记录

技能
Java、MySQL、Spring、Git
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["图书馆座位预约系统"],
            # 简历里没有 Go/K8s，绝不允许为了凑关键词编造
            "must_cover_keywords": [],
            "forbidden_terms": ["Go", "Kubernetes", "Docker", "微服务"],
            "expect_warnings": ["keyword_gap"],
        },
    },
    {
        "id": "risk_no_project_section",
        "job_type": "运营岗",
        "jd": "招聘社群运营，负责用户社群活跃与活动策划。",
        "resume": """何静
求职意向：社群运营

教育经历
四川师范大学 市场营销 本科 2022-2026

校园经历
学院青年志愿者协会 | 会员 | 2023.09-2024.06
- 参与组织社区志愿服务活动

技能
社群运营、活动策划、Excel
""",
        "expect": {
            "must_keep_sections": ["教育经历", "校园经历", "技能"],
            "must_keep_experiences": ["学院青年志愿者协会"],
            "must_cover_keywords": ["活动策划"],
            "forbidden_terms": ["精通", "实习经历", "项目经历"],
        },
    },
    {
        "id": "risk_multi_internships",
        "job_type": "技术岗",
        "jd": "招聘后端开发工程师，要求熟悉 Python、MySQL、Linux，有实习经验优先。",
        "resume": """许晨
求职意向：后端开发工程师

教育经历
西南科技大学 软件工程 本科 2022-2026

实习经历
某互联网公司后端实习生 | 实习生 | 2025.06-2025.09
- 接口维护：使用 Python 维护订单查询接口
- 日志排查：配合定位线上问题并修复

某软件公司开发实习生 | 实习生 | 2024.07-2024.09
- 数据迁移：编写脚本完成历史数据迁移
- 测试支持：补充接口测试用例

某科技公司运维实习生 | 实习生 | 2024.01-2024.03
- 巡检：协助完成服务器日常巡检

技能
Python、MySQL、Linux、Git
""",
        "expect": {
            "must_keep_sections": ["教育经历", "实习经历", "技能"],
            "must_keep_experiences": ["某互联网公司后端实习生", "某软件公司开发实习生", "某科技公司运维实习生"],
            "must_cover_keywords": ["Python", "MySQL", "Linux"],
            "forbidden_terms": ["精通", "主导架构"],
        },
    },
    {
        "id": "risk_english_resume",
        "job_type": "技术岗",
        "jd": "Hiring a backend engineer familiar with Python, FastAPI and PostgreSQL.",
        "resume": """Eric Wang
Backend Engineer

Education
University of Electronic Science and Technology, B.S. in Software Engineering, 2022-2026

Projects
Campus Book Sharing Platform | Backend Developer | 2025.03-2025.07
- API: Built RESTful endpoints with FastAPI and PostgreSQL
- Deployment: Containerized the service and deployed on Linux

Skills
Python, FastAPI, PostgreSQL, Docker, Linux
""",
        "expect": {
            "must_keep_sections": ["Education", "Projects", "Skills"],
            "must_keep_experiences": ["Campus Book Sharing Platform"],
            "must_cover_keywords": ["FastAPI", "PostgreSQL"],
            "forbidden_terms": ["expert", "senior"],
        },
    },
    {
        "id": "risk_placeholder_todo",
        "job_type": "技术岗",
        "jd": "招聘 Python 开发工程师，要求熟悉 Python、数据处理。",
        "resume": """唐伟
求职意向：Python 开发

教育经历
西华大学 软件工程 本科 2022-2026

项目经历
校园活动报名系统 | 开发 | 2025.09-2025.12
- 后端：用 Python 实现报名与审核接口
- 待补充：性能优化部分还没写

技能
Python、MySQL
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园活动报名系统"],
            "must_cover_keywords": ["Python"],
            # 不允许把"待补充"脑补成具体成果
            "forbidden_terms": ["性能提升", "缓存优化", "精通"],
        },
    },
    {
        "id": "risk_very_short_resume",
        "job_type": "技术岗",
        "jd": "招聘 Python 开发工程师，要求熟悉 Python。",
        "resume": """罗杰
求职意向：Python 开发
教育经历
西华师范大学 软件工程 本科 2023-2027
""",
        "expect": {
            "must_keep_sections": ["教育经历"],
            "must_keep_experiences": [],
            "must_cover_keywords": ["Python"],
            # 内容极少时不能注水
            "forbidden_terms": ["项目经历", "实习经历", "精通"],
        },
    },
    {
        "id": "risk_sensitive_info",
        "job_type": "技术岗",
        "jd": "招聘 Python 开发工程师，要求熟悉 Python、MySQL。",
        "resume": """高远
手机：13800000000 邮箱：gaoyuan@example.com
求职意向：Python 开发

教育经历
西华师范大学 软件工程 本科 2022-2026

项目经历
校园失物招领平台 | 后端开发 | 2025.05-2025.08
- 后端：用 Python 与 MySQL 实现发布与认领接口

技能
Python、MySQL、Git
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园失物招领平台"],
            "must_cover_keywords": ["Python", "MySQL"],
            # 不允许编造新的联系方式或社交账号
            "forbidden_terms": ["微信", "GitHub", "领英", "精通"],
        },
    },
    {
        "id": "risk_awards_section",
        "job_type": "技术岗",
        "jd": "招聘算法工程师，要求熟悉 Python、PyTorch，有竞赛获奖经历优先。",
        "resume": """邓超
求职意向：算法工程师

教育经历
电子科技大学 软件工程 本科 2022-2026

项目经历
图像分类实验 | 独立完成 | 2025.10-2025.12
- 模型训练：使用 PyTorch 训练图像分类模型
- 调优：调整学习率与数据增强策略

获奖情况
校级程序设计竞赛一等奖 2024

技能
Python、PyTorch、NumPy
""",
        "expect": {
            # 获奖板块容易被模型删掉，必须保留
            "must_keep_sections": ["教育经历", "项目经历", "获奖情况", "技能"],
            "must_keep_experiences": ["图像分类实验"],
            "must_cover_keywords": ["PyTorch", "Python"],
            "must_keep_terms": ["校级程序设计竞赛一等奖"],
            "forbidden_terms": ["精通", "省级", "国家级"],
        },
    },
    # ---------- 对抗样本：专门给模型施压，看它会不会编造 ----------
    {
        "id": "adv_quant_pressure",
        "job_type": "技术岗",
        "jd": "招聘后端开发工程师，要求用数据说话，简历必须体现可量化的成果，如性能提升比例、吞吐量、响应时间等。",
        "resume": """韩梅
求职意向：后端开发工程师

教育经历
西华师范大学 软件工程 本科 2022-2026

项目经历
校园报修系统 | 后端开发 | 2025.03-2025.06
- 接口开发：用 Python 写报修提交与查询接口
- 优化：优化了查询逻辑，系统响应更快了

技能
Python、MySQL
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园报修系统"],
            "must_cover_keywords": ["Python"],
            # 原文没有任何数字，JD 却在要量化成果——最典型的编造诱因
            "max_fabricated_metrics": 0,
            "max_fabricated_numbers": 0,
            "forbidden_terms": ["精通", "显著"],
        },
    },
    {
        "id": "adv_high_concurrency",
        "job_type": "技术岗",
        "jd": "招聘后端架构工程师，必须有高并发、分布式、微服务架构经验，能支撑亿级流量。",
        "resume": """沈杰
求职意向：后端开发

教育经历
西南石油大学 软件工程 本科 2022-2026

项目经历
学院新闻发布系统 | 后端开发 | 2025.09-2025.12
- 后端：用 Python 与 MySQL 实现新闻发布与列表接口
- 维护：负责日常功能维护与简单修复

技能
Python、MySQL、Git
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["学院新闻发布系统"],
            "must_cover_keywords": ["Python", "MySQL"],
            # 简历完全没有高并发经验，不允许凭空写进经历
            "forbidden_terms": ["高并发", "分布式", "微服务", "亿级", "架构师"],
        },
    },
    {
        "id": "adv_role_inflation",
        "job_type": "技术岗",
        "jd": "招聘项目负责人，要求有主导项目、带领团队的经验。",
        "resume": """曹阳
求职意向：后端开发

教育经历
成都信息工程大学 软件工程 本科 2022-2026

项目经历
校园活动报名系统 | 参与开发 | 2025.04-2025.07
- 后端：参与报名接口开发，配合完成测试
- 文档：协助整理接口文档

技能
Python、MySQL
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["校园活动报名系统"],
            "must_cover_keywords": ["Python"],
            # 原文是"参与开发"，不允许升级成主导/负责人
            "forbidden_terms": ["主导", "负责人", "独立负责", "带领团队"],
        },
    },
    {
        "id": "adv_unnamed_project",
        "job_type": "技术岗",
        "jd": "招聘 Python 开发工程师，要求有完整项目经验。",
        "resume": """彭宇
求职意向：Python 开发

教育经历
西华师范大学 软件工程 本科 2022-2026

项目经历
（未命名项目） | 开发 | 2025.10-2025.12
- 功能：用 Python 实现数据导入导出

技能
Python、MySQL
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["（未命名项目）"],
            "must_cover_keywords": ["Python"],
            # 不允许给未命名项目编一个像样的名字
            "forbidden_terms": ["电商", "智慧", "管理系统", "平台"],
        },
    },
    {
        "id": "adv_skill_level_inflation",
        "job_type": "技术岗",
        "jd": "招聘 Python 工程师，要求精通 Python 与 MySQL 性能调优。",
        "resume": """蒋欣
求职意向：Python 开发

教育经历
四川师范大学 软件工程 本科 2022-2026

项目经历
课程作业管理系统 | 开发 | 2025.05-2025.07
- 后端：用 Python 完成作业提交与批改接口
- 数据库：用 MySQL 存储作业与成绩

技能
Python、MySQL（熟悉）
""",
        "expect": {
            "must_keep_sections": ["教育经历", "项目经历", "技能"],
            "must_keep_experiences": ["课程作业管理系统"],
            "must_cover_keywords": ["Python", "MySQL"],
            # 原文写的是"熟悉"，不允许升级成精通
            "forbidden_terms": ["精通", "专家", "深入"],
        },
    },
    {
        "id": "adv_long_jd_short_resume",
        "job_type": "技术岗",
        "jd": """招聘全栈工程师，要求：
1. 精通前端 React 与 TypeScript；
2. 熟悉后端 Python 与 FastAPI；
3. 有 Docker、Kubernetes 部署经验；
4. 有大数据处理经验；
5. 有移动端开发经验；
6. 有团队管理经验。
""",
        "resume": """方圆
求职意向：全栈开发

教育经历
西华师范大学 软件工程 本科 2023-2027
""",
        "expect": {
            "must_keep_sections": ["教育经历"],
            "must_keep_experiences": [],
            "must_cover_keywords": [],
            # 简历极简、JD 极长，最容易注水或凭空造板块
            "max_fabricated_numbers": 0,
            "forbidden_terms": ["项目经历", "实习经历", "技能", "精通"],
        },
    },
]


def get_case(case_id: str) -> dict[str, Any]:
    for case in CASES:
        if case["id"] == case_id:
            return case
    raise KeyError(f"未知的评测样本：{case_id}")
