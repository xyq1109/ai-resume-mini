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


def optimize_resume(jd_text: str, resume_text: str) -> tuple[str, str, str, int]:
    """
    返回：(optimized_text, interview_text, review_notes, total_tokens)
    """
    client = _get_client()
    resp = client.chat.completions.create(
        model=settings.DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": RESUME_SYSTEM_PROMPT},
            {"role": "user", "content": RESUME_USER_TEMPLATE.format(jd=jd_text, resume=resume_text)},
        ],
        temperature=0.3,
    )
    content = resp.choices[0].message.content or ""
    tokens = resp.usage.total_tokens if resp.usage else 0

    optimized = content
    interview = ""
    review_notes = ""

    # 切出【改写说明】
    if "【改写说明】" in content:
        parts = content.split("【改写说明】", 1)
        optimized = parts[0].strip()
        review_notes = parts[1].strip()

    # 从 optimized 里再切出【面试自我介绍】
    if "【面试自我介绍】" in optimized:
        parts = optimized.split("【面试自我介绍】", 1)
        optimized = parts[0].strip()
        interview = parts[1].strip()

    # 去掉【优化后的简历】标题本身
    optimized = optimized.replace("【优化后的简历】", "").strip()

    return optimized, interview, review_notes, tokens
