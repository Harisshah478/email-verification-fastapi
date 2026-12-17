"""Endpoints to track bulk verification jobs."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import repository as repo
from app.database import get_db
from app.models import VerificationJob
from app.schemas import JobOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _out(job: VerificationJob) -> JobOut:
    out = JobOut.model_validate(job)
    out.progress = round(100 * job.processed / job.total, 1) if job.total else 100.0
    return out


@router.get("", response_model=list[JobOut])
def list_jobs(db: Session = Depends(get_db)):
    return [_out(j) for j in repo.list_jobs(db)]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = repo.get_job(db, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return _out(job)
