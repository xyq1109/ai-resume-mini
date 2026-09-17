from openai import OpenAI
from app.config import settings
from app.prompts import RESUME_SYSTEM_PROMPT, RESUME_USER_TEMPLATE

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.DEEPSEEK_BASE_URL,
        )
    return _client


def optimize_resume(jd_text: str, resume_text: str, job_type: str = "其他") -> tuple[str, str, str, int]:
    """
    返回：(optimized_text, interview_text, review_notes, total_tokens)
    """
    client = _get_client()
    resp = client.chat.completions.create(
        model=settings.DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": RESUME_SYSTEM_PROMPT},
            {"role": "user", "content": RESUME_USER_TEMPLATE.format(
                jd=jd_text,
                resume=resume_text,
                job_type=job_type,
            )},
        ],
        temperature=0.3,
    )
    content = resp.choices[0].message.content or ""
    tokens = resp.usage.total_tokens if resp.usage else 0

    optimized = content
    interview = ""
    review_notes = ""

    markers = {
        "optimized": "【优化简历】",
        "interview": "【自我介绍】",
        "review": "【改写说明】",
    }
    positions = {}
    for key, marker in markers.items():
        idx = content.find(marker)
        if idx >= 0:
            positions[key] = idx

    if "optimized" in positions and "interview" in positions and "review" in positions:
        order = sorted(positions.items(), key=lambda x: x[1])
        for i, (key, pos) in enumerate(order):
            end = order[i + 1][1] if i + 1 < len(order) else len(content)
            seg = content[pos + len(markers[key]):end].strip()
            if key == "optimized":
                optimized = seg
            elif key == "interview":
                interview = seg
            else:
                review_notes = seg
    else:
        if "【改写说明】" in content:
            parts = content.split("【改写说明】", 1)
            optimized = parts[0].strip()
            review_notes = parts[1].strip()
        if "【自我介绍】" in optimized:
            parts = optimized.split("【自我介绍】", 1)
            optimized = parts[0].strip()
            interview = parts[1].strip()

    for marker in markers.values():
        optimized = optimized.replace(marker, "").strip()

    return optimized, interview, review_notes, tokens
