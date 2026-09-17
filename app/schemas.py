from pydantic import BaseModel
from datetime import datetime


class GenerateRequest(BaseModel):
    jd_text: str
    resume_text: str
    job_type: str = "其他"


class GenerationOut(BaseModel):
    id: int
    jd_text: str
    resume_text: str
    optimized_text: str
    interview_text: str
    created_at: datetime

    class Config:
        from_attributes = True


class LoginResponse(BaseModel):
    token: str          # MVP 阶段直接用 user_id 当 token，上线可换成 JWT
    remaining_today: int
