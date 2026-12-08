import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

    WX_APPID: str = os.getenv("WX_APPID", "")
    WX_SECRET: str = os.getenv("WX_SECRET", "")

    DAILY_FREE_LIMIT: int = int(os.getenv("DAILY_FREE_LIMIT", "3"))
    # 开发模式：true 时跳过微信登录，用 X-Mock-User-Id 识别用户（仅限本地）
    DEV_MODE: bool = os.getenv("DEV_MODE", "false").lower() == "true"

    # ---------- 鉴权 ----------
    # JWT 签名密钥，生产模式必须配置且不少于 32 位
    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    # token 有效期（分钟），默认 7 天
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", str(60 * 24 * 7)))
    # openid 哈希用的 pepper，生产模式必须配置且不少于 32 位
    OPENID_PEPPER: str = os.getenv("OPENID_PEPPER", "")

    # ---------- 隐私合规 ----------
    # PII 字段加密密钥（Fernet），生产模式必须配置
    DATA_ENCRYPTION_KEY: str = os.getenv("DATA_ENCRYPTION_KEY", "")
    # 历史记录保留天数，到期自动清理；0 表示不清理
    DATA_RETENTION_DAYS: int = int(os.getenv("DATA_RETENTION_DAYS", "90"))
    # 清理任务的轮询间隔（分钟）。启动即跑一次，此后长驻进程按此间隔重复清理
    DATA_RETENTION_SWEEP_MINUTES: int = int(os.getenv("DATA_RETENTION_SWEEP_MINUTES", "60"))

    # ---------- 网络 ----------
    # 允许跨域的来源，逗号分隔；生产模式不允许通配
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "")
    # 对外访问地址，用于校验是否为 https
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "")
    # 是否信任反向代理传来的 X-Forwarded-Proto（仅在你自己的 nginx 后面开启）
    TRUST_PROXY_HEADERS: bool = os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true"

    # ---------- Agent 工作流 ----------
    # true：走 analyze→plan→act→verify→repair 状态机；false：回退到单轮调用
    AGENT_MODE: bool = os.getenv("AGENT_MODE", "true").lower() == "true"
    # 校验不通过时最多修复几轮
    AGENT_MAX_RETRIES: int = int(os.getenv("AGENT_MAX_RETRIES", "2"))
    # 是否启用大模型语义评审（确定性校验始终执行）
    AGENT_ENABLE_JUDGE: bool = os.getenv("AGENT_ENABLE_JUDGE", "true").lower() == "true"
    # Agent 链路异常时是否回退到旧的单轮调用
    AGENT_FALLBACK_LEGACY: bool = os.getenv("AGENT_FALLBACK_LEGACY", "true").lower() == "true"
    # 离线测试用：true 时不请求大模型，由确定性桩函数产出结构化结果
    AGENT_MOCK: bool = os.getenv("AGENT_MOCK", "false").lower() == "true"
    # 单次大模型调用超时（秒）
    AGENT_TIMEOUT: int = int(os.getenv("AGENT_TIMEOUT", "90"))
    # 关键词覆盖率低于该值判定为 warning
    AGENT_KEYWORD_COVERAGE_MIN: float = float(os.getenv("AGENT_KEYWORD_COVERAGE_MIN", "0.5"))

    # 输入长度上限，防止超长文本打爆成本
    MAX_JD_CHARS: int = int(os.getenv("MAX_JD_CHARS", "6000"))
    MAX_RESUME_CHARS: int = int(os.getenv("MAX_RESUME_CHARS", "20000"))

    # ---------- 成本治理 ----------
    # 单次生成允许消耗的 token 预算；超出后跳过可选的语义评审，避免长简历成本失控
    AGENT_TOKEN_BUDGET: int = int(os.getenv("AGENT_TOKEN_BUDGET", "40000"))
    # 预算紧张时（已用超过该比例）不再进入修复循环，直接交付当前最好的一版
    AGENT_BUDGET_REPAIR_CUTOFF: float = float(os.getenv("AGENT_BUDGET_REPAIR_CUTOFF", "0.7"))


settings = Settings()
