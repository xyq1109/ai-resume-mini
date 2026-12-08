"""离线桩函数：AGENT_MOCK=true 时替代大模型。

作用是让状态机、校验器、渲染器可以在不花钱、不联网的情况下被完整验证，
后续接 CI 时直接复用。桩函数只做确定性的规则解析，不做任何"智能"判断。
"""
from __future__ import annotations

import re
from typing import Any

SECTION_TITLES = [
    "基本信息", "个人简介", "个人优势", "自我评价", "求职意向", "教育经历", "专业技能",
    "技能", "技能清单", "技术栈", "项目经历", "项目经验", "实习经历", "工作经历",
    "校园经历", "获奖情况", "获奖经历", "证书", "语言能力", "个人技能", "开源经历",
    "竞赛经历", "论文", "专利", "兴趣爱好",
]

TECH_VOCAB = [
    "Python", "Java", "Go", "Golang", "C++", "JavaScript", "TypeScript", "Rust", "SQL",
    "FastAPI", "Flask", "Django", "Spring", "SpringBoot", "Express", "Node.js", "React", "Vue",
    "MySQL", "PostgreSQL", "SQLite", "Redis", "MongoDB", "Elasticsearch", "Kafka", "RabbitMQ",
    "Docker", "Kubernetes", "Linux", "Nginx", "Git", "CI/CD", "AWS", "阿里云", "腾讯云",
    "LangChain", "LangGraph", "Agent", "RAG", "向量数据库", "大模型", "Prompt", "MCP",
    "PyTorch", "TensorFlow", "pandas", "NumPy", "Spark", "Flink", "Hadoop", "ETL",
    "数据分析", "数据清洗", "机器学习", "深度学习", "微服务", "分布式", "高并发", "性能优化",
    "自动化测试", "单元测试", "产品设计", "用户增长", "内容运营", "活动策划", "Figma", "Photoshop",
]

DATE_RE = re.compile(r"(20\d{2})\s*[-./年]\s*(\d{1,2})?")
ASCII_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.\-]{1,}")
STACK_RE = re.compile(r"\s*(?:技术栈|技能栈|技术|技能)\s*[:：]\s*(.*)$")
STACK_SPLIT_RE = re.compile(r"[、,，/|＋+]")


def _jd_keywords(jd_text: str) -> list[str]:
    found: list[str] = []
    lower = jd_text.lower()
    for word in TECH_VOCAB:
        if word.lower() in lower and word not in found:
            found.append(word)
    for token in ASCII_TOKEN_RE.findall(jd_text):
        if token.lower() in {w.lower() for w in found}:
            continue
        if len(token) >= 3 and token not in found:
            found.append(token)
    return found[:12]


def _is_title(line: str) -> str | None:
    candidate = line.rstrip("：:").strip()
    if candidate in SECTION_TITLES:
        return candidate
    if len(candidate) <= 8 and line.endswith(("：", ":")):
        return candidate
    return None


def _split_bullet(text: str) -> dict[str, str]:
    for sep in ("：", ":", "，", ","):
        if sep in text:
            head, _, tail = text.partition(sep)
            if 2 <= len(head) <= 16 and tail.strip():
                return {"module": head.strip(), "detail": tail.strip()}
    return {"module": "", "detail": text.strip()}


def _extract_stack(line: str) -> list[str]:
    """从一行里提取技术栈，支持全角/半角冒号与 +、/、顿号等分隔符。"""
    m = STACK_RE.search(line)
    if not m:
        return []
    return [s.strip() for s in STACK_SPLIT_RE.split(m.group(1)) if s.strip()]


def _parse_experiences(lines: list[str]) -> list[dict[str, Any]]:
    experiences: list[dict[str, Any]] = []
    for line in lines:
        date = DATE_RE.search(line)
        is_header = bool(date) or "|" in line
        if is_header:
            period = date.group(0) if date else ""
            head = line
            if "|" in line:
                parts = [p.strip() for p in line.split("|")]
                name = parts[0]
                role = parts[1] if len(parts) > 1 else ""
                period = parts[2] if len(parts) > 2 else period
            else:
                name = line[: date.start()].strip(" （()") if date else line
                role = ""
            experiences.append({
                "name": name or line.strip(),
                "role": role,
                "period": period,
                "tech_stack": _extract_stack(line),
                "bullets": [],
            })
            continue

        if not experiences:
            experiences.append({
                "name": lines[0].strip() if lines else "未命名经历",
                "role": "", "period": "", "tech_stack": [], "bullets": [],
            })

        current = experiences[-1]
        stripped = line.lstrip("-•·* ").strip()
        stack = _extract_stack(stripped)
        if stack:
            current["tech_stack"] = stack
        else:
            current["bullets"].append(_split_bullet(stripped))
    return experiences


def _parse_resume(resume_text: str) -> dict[str, Any]:
    lines = [l.strip() for l in resume_text.splitlines() if l.strip()]
    if not lines:
        return {"name": "", "headline": "", "summary": "", "blocks": []}

    title_indices: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        title = _is_title(line)
        if title:
            title_indices.append((i, title))

    header = lines[: title_indices[0][0]] if title_indices else lines
    name = header[0] if header else ""
    headline = header[1] if len(header) > 1 else ""
    summary = " ".join(header[2:]) if len(header) > 2 else ""

    blocks: list[dict[str, Any]] = []
    if not title_indices:
        blocks.append({"title": "个人简介", "kind": "text", "paragraphs": lines,
                       "experiences": [], "skills": [], "education": []})
        return {"name": name, "headline": headline, "summary": "", "blocks": blocks}

    for idx, (start, title) in enumerate(title_indices):
        end = title_indices[idx + 1][0] if idx + 1 < len(title_indices) else len(lines)
        body = lines[start + 1 : end]
        if not body:
            continue

        block: dict[str, Any] = {
            "title": title, "kind": "text", "paragraphs": body,
            "experiences": [], "skills": [], "education": [],
        }
        if "教育" in title:
            block["kind"] = "education"
            block["paragraphs"] = []
            block["education"] = body
        elif any(k in title for k in ("经历", "经验")) and any(DATE_RE.search(l) or "|" in l for l in body):
            experiences = _parse_experiences(body)
            # 没有任何要点的"经历"说明解析错了，退回纯文本，避免凭空造结构
            if any(exp["bullets"] for exp in experiences):
                block["kind"] = "experiences"
                block["paragraphs"] = []
                block["experiences"] = experiences
        elif any(k in title for k in ("技能", "技术栈")):
            block["kind"] = "skills"
            block["paragraphs"] = []
            joined = " ".join(body)
            block["skills"] = [s.strip() for s in re.split(r"[、,，;；/]", joined) if s.strip()]
        blocks.append(block)

    return {"name": name, "headline": headline, "summary": summary, "blocks": blocks}


def _rewrite(profile: dict[str, Any], jd_keywords: list[str]) -> dict[str, Any]:
    """在保持结构不变的前提下做最小改写，用于跑通闭环。

    技术栈必须原样保留：JD 关键词即使出现在正文里，也不能塞进“技术栈”字段，
    否则会把“Vue/Node/MySQL”改写成“Agent”这类与原文不符的内容。
    """
    blocks = []
    for block in profile.get("blocks", []):
        new_block = {
            "title": block.get("title", ""),
            "kind": block.get("kind", "text"),
            "paragraphs": list(block.get("paragraphs", [])),
            "skills": list(block.get("skills", [])),
            "education": list(block.get("education", [])),
            "experiences": [],
        }
        for exp in block.get("experiences", []):
            stack = list(exp.get("tech_stack", []))
            bullets = []
            for b in exp.get("bullets", []):
                detail = b.get("detail", "")
                module = b.get("module", "")
                if not module:
                    split = _split_bullet(detail)
                    module, detail = split["module"], split["detail"]
                bullets.append({"module": module, "detail": detail})
            new_block["experiences"].append({
                "name": exp.get("name", ""),
                "role": exp.get("role", ""),
                "period": exp.get("period", ""),
                "tech_stack": stack,
                "bullets": bullets,
            })
        blocks.append(new_block)

    return {
        "name": profile.get("name", ""),
        "headline": profile.get("headline", ""),
        "summary": profile.get("summary", ""),
        "blocks": blocks,
    }


def stub(tool_name: str, ctx: dict[str, Any]) -> dict[str, Any]:
    jd_text = ctx.get("jd_text", "")
    resume_text = ctx.get("resume_text", "")
    job_type = ctx.get("job_type", "其他")

    if tool_name == "extract_jd_profile":
        lines = [l.strip() for l in jd_text.splitlines() if l.strip()]
        keywords = _jd_keywords(jd_text)
        responsibilities = [
            s.strip() for s in re.split(r"[；;。\n]", jd_text) if len(s.strip()) > 6
        ][:5]
        return {
            "role_title": lines[0][:40] if lines else "",
            "seniority": "",
            "must_have_skills": keywords[:5],
            "nice_to_have_skills": keywords[5:10],
            "responsibilities": responsibilities,
            "keywords": keywords,
            "tone": "",
        }

    if tool_name == "extract_resume_profile":
        return _parse_resume(resume_text)

    if tool_name == "plan_rewrite":
        profile = ctx.get("profile") or _parse_resume(resume_text)
        jd = ctx.get("jd") or {}
        keywords = jd.get("keywords") or _jd_keywords(jd_text)
        titles = [b.get("title", "") for b in profile.get("blocks", [])]
        return {
            "strategy": f"面向{job_type}岗位，保持原有板块，按 JD 关键词强化表达",
            "target_keywords": keywords[:8],
            "section_order": titles,
            "directives": [
                {
                    "section": title,
                    "position": i + 1,
                    "emphasis_keywords": keywords[:3],
                    "instruction": "保留原文事实，用更专业的表达突出与 JD 相关的内容",
                }
                for i, title in enumerate(titles)
            ],
            "interview_focus": keywords[:3],
        }

    if tool_name in ("rewrite_resume", "repair_resume"):
        draft = ctx.get("draft")
        profile = ctx.get("profile") or _parse_resume(resume_text)
        base = draft if (tool_name == "repair_resume" and draft) else profile
        return _rewrite(base, _jd_keywords(jd_text))

    if tool_name == "generate_final_deliverables":
        profile = ctx.get("profile") or {}
        jd = ctx.get("jd") or {}
        scores = ctx.get("scores") or {}
        name = profile.get("name") or "我"
        role = jd.get("role_title") or f"{job_type}岗位"
        keywords = (jd.get("keywords") or [])[:3]
        focus = "、".join(keywords) if keywords else "相关技术"
        coverage = round(float(scores.get("keyword_coverage", 0)) * 100)
        return {
            "interview": (
                f"面试官您好，我是{name}，本次应聘的是{role}。"
                f"在校期间我做过多个真实项目，主要围绕{focus}展开，"
                f"能够独立完成接口开发、数据处理与部署上线。"
                f"我习惯把事情做闭环，遇到问题会主动定位并验证，"
                f"也很愿意和团队对齐需求。希望能在贵司的{role}岗位上继续深入。"
            ),
            "review_notes": [
                {"change": "按 JD 关键词强化了经历描述", "reason": f"关键词覆盖率约 {coverage}%"},
                {"change": "把每段经历改写为模块化要点", "reason": "便于面试官快速扫读"},
                {"change": "保留原有板块与时间线", "reason": "不编造经历，避免面试被追问"},
            ],
        }

    if tool_name == "judge_draft":
        return {"passed": True, "issues": [], "scores": {}}

    if tool_name == "rewrite_docx_runs":
        from app.services.docx_rewrite import mock_rewrite_runs

        name = "我"
        jd_lines = [l.strip() for l in jd_text.splitlines() if l.strip()]
        role = jd_lines[0][:30] if jd_lines else f"{job_type}岗位"
        return {
            "items": mock_rewrite_runs(ctx.get("runs", [])),
            "interview": (
                f"面试官您好，我是{name}，本次应聘的是{role}。"
                f"我有扎实的专业基础，也做过多个真实项目，"
                f"习惯把事情做闭环，遇到问题会主动定位并验证。"
                f"希望能在贵司的{role}岗位上继续深入。"
            ),
            "review_notes": [
                "在不改变事实的前提下强化了动词表达",
                "保留了原有板块、时间与数字，避免编造",
                "结合岗位 JD 调整了措辞重点",
            ],
        }

    raise ValueError(f"未知的工具：{tool_name}")
