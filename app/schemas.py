"""Request/response schemas (Pydantic)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import EmailStatus, JobStatus


class VerifyRequest(BaseModel):
    email: str = Field(..., examples=["john.doe@gmail.com"])


class VerificationResult(BaseModel):
    email: str
    status: EmailStatus
    reason: str
    checks: dict[str, bool]


class BulkRequest(BaseModel):
    emails: list[str] = Field(..., min_length=1)


class EmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    address: str
    domain: str
    status: EmailStatus
    reason: str | None
    job_id: int | None
    created_at: datetime
    verified_at: datetime | None


class EmailPage(BaseModel):
    total: int
    page: int
    size: int
    items: list[EmailOut]


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: JobStatus
    total: int
    processed: int
    duplicates: int
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    progress: float = 0.0


class Stats(BaseModel):
    total: int
    by_status: dict[str, int]
    top_domains: list[dict]
