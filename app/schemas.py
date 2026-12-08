from pydantic import BaseModel, Field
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
    token: str          # JWT，含签名与有效期
    remaining_today: int
    expires_in: int = 0  # token 剩余有效秒数


class PdfExportRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=50000)
