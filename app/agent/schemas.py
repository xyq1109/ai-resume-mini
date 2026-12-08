"""工具输入输出的结构化契约。

所有大模型产物都必须是这里定义的 Pydantic 模型，不允许再靠字符串标记切分。
每个模型同时作为 function calling 的 JSON Schema 来源。
"""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


# ---------- 输入解析：JD ----------

class JDProfile(BaseModel):
    """从 JD 中抽取的结构化岗位画像。"""

    role_title: str = Field(default="", description="岗位名称")
    seniority: str = Field(default="", description="职级或经验要求，如 3年/校招/资深")
    must_have_skills: list[str] = Field(default_factory=list, description="硬性技能要求")
    nice_to_have_skills: list[str] = Field(default_factory=list, description="加分项技能")
    responsibilities: list[str] = Field(default_factory=list, description="核心职责，3-6 条")
    keywords: list[str] = Field(default_factory=list, description="用于覆盖度检查的关键词，5-15 个，原词照抄")
    tone: str = Field(default="", description="表达风格偏好，如 结果导向/技术深度")


# ---------- 输入解析：简历 ----------

class ResumeBullet(BaseModel):
    module: str = Field(default="", description="模块名，如 权限模块/数据清洗")
    detail: str = Field(default="", description="技术 + 做了什么，一条一个模块")


class ResumeExperience(BaseModel):
    name: str = Field(description="项目名或公司名，必须与原文一致")
    role: str = Field(default="", description="担任角色")
    period: str = Field(default="", description="起止时间，原文照抄")
    tech_stack: list[str] = Field(default_factory=list, description="技术栈关键词")
    bullets: list[ResumeBullet] = Field(default_factory=list, description="工作内容，逐条")


class ResumeBlock(BaseModel):
    """简历的一个板块，标题与顺序来自原文。"""

    title: str = Field(description="板块标题，必须与原文一致，如 项目经历/教育经历")
    kind: Literal["experiences", "skills", "education", "text"] = Field(
        default="text", description="板块类型，决定渲染方式"
    )
    experiences: list[ResumeExperience] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    paragraphs: list[str] = Field(default_factory=list, description="其他原文段落，保留原文不要删")


class ResumeProfile(BaseModel):
    """简历原文的结构化抽取结果。"""

    name: str = Field(default="", description="姓名，原文没有就留空")
    headline: str = Field(default="", description="一句话求职意向或头衔")
    summary: str = Field(default="", description="个人简介/优势段落")
    blocks: list[ResumeBlock] = Field(default_factory=list, description="板块列表，保持原文顺序")


# ---------- 规划 ----------

class SectionDirective(BaseModel):
    section: str = Field(description="板块标题，必须来自原文板块")
    position: int = Field(description="改写后的排列位置，从 1 开始")
    emphasis_keywords: list[str] = Field(default_factory=list, description="该板块需要强化的 JD 关键词")
    instruction: str = Field(default="", description="该板块的改写指令")


class RewritePlan(BaseModel):
    """改写计划：先想清楚怎么改，再动手。"""

    strategy: str = Field(default="", description="整体改写策略，一两句话")
    target_keywords: list[str] = Field(default_factory=list, description="必须在成稿中出现的 JD 关键词，5-12 个")
    section_order: list[str] = Field(default_factory=list, description="板块标题的新顺序，必须包含原文全部板块")
    directives: list[SectionDirective] = Field(default_factory=list, description="逐板块改写指令")
    interview_focus: list[str] = Field(default_factory=list, description="自我介绍要突出的匹配点，2-4 条")


# ---------- 行动：改写产物 ----------

class OptimizedResume(BaseModel):
    """改写后的简历，结构与 ResumeProfile 对齐以便校验保留率。"""

    name: str = Field(default="")
    headline: str = Field(default="")
    summary: str = Field(default="", description="个人简介，可润色但不得新增事实")
    blocks: list[ResumeBlock] = Field(default_factory=list, description="板块列表，标题必须与原文一致")


class ReviewNote(BaseModel):
    change: str = Field(description="改了什么")
    reason: str = Field(description="为什么这么改")


class FinalDeliverables(BaseModel):
    """收尾产物：自我介绍与改写说明合并成一次调用。

    两者互不依赖但都要读同一份简历与岗位画像，合并后只需上传一份上下文，
    省掉一整轮重复输入 token。
    """

    interview: str = Field(description="60 秒面试自我介绍，200 字左右，纯文本不分点")
    review_notes: list[ReviewNote] = Field(default_factory=list, description="3-5 条改写说明")


# ---------- 校验 ----------

class Issue(BaseModel):
    code: str = Field(description="问题类型，如 fabricated_number/section_lost/keyword_gap")
    severity: Literal["blocker", "warning"] = Field(default="warning")
    message: str = Field(description="问题描述")
    evidence: str = Field(default="", description="原文或成稿中的证据片段")


class JudgeIssue(BaseModel):
    """语义评审的问题。code 限定枚举，避免评审自创类别导致误判。"""

    code: Literal["fabricated_fact", "experience_lost", "section_lost", "redundancy", "jd_mismatch"] = Field(
        description=(
            "fabricated_fact=编造原文没有的经历/技能/数字；"
            "experience_lost=经历丢失；section_lost=板块丢失；"
            "redundancy=明显冗余重复；jd_mismatch=与 JD 严重脱节"
        )
    )
    severity: Literal["blocker", "warning"] = Field(default="warning")
    message: str = Field(description="问题描述")
    evidence: str = Field(default="", description="原文或成稿中的证据片段")


class VerificationReport(BaseModel):
    passed: bool = Field(description="是否存在 blocker 级问题")
    issues: list[Issue] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict, description="各项指标得分，0-1")


class JudgeReport(BaseModel):
    """语义评审报告：字段与 VerificationReport 对齐，但问题类别受枚举约束。"""

    passed: bool = Field(description="是否存在 blocker 级问题")
    issues: list[JudgeIssue] = Field(default_factory=list)
    scores: dict[str, float] = Field(default_factory=dict, description="各项指标得分，0-1")


# ---------- docx 保格式改写 ----------

class DocxRewriteItem(BaseModel):
    """一个 run 的原位改写结果。id 必须与输入编号严格一致。"""

    id: int = Field(description="输入片段的编号，必须原样返回")
    text: str = Field(description="改写后的文字，纯文本，不含 Markdown 符号")


class DocxRewriteBatch(BaseModel):
    """整篇文档所有片段的改写结果；不允许增删改片段。"""

    items: list[DocxRewriteItem] = Field(description="每一项对应输入的一个 run，数量与编号必须完全一致")
    interview: str = Field(default="", description="60 秒面试自我介绍，纯文本一段话")
    review_notes: list[str] = Field(default_factory=list, description="2-3 条改写说明，每条一句话")
