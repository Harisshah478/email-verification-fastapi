"""Endpoints for single and bulk email verification."""
import csv
import io

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import repository as repo
from app.config import settings
from app.database import get_db
from app.models import EmailStatus
from app.schemas import BulkRequest, EmailOut, EmailPage, JobOut, Stats, VerificationResult, VerifyRequest
from app.services import jobs, verifier

router = APIRouter(prefix="/emails", tags=["emails"])


@router.post("/verify", response_model=VerificationResult)
def verify_one(body: VerifyRequest, db: Session = Depends(get_db)):
    """Verify a single email right away and store the result."""
    result = verifier.verify(body.email)
    if result.checks.get("syntax"):
        repo.upsert_single(db, result.email, result.domain, result.status, result.reason)
    return VerificationResult(email=result.email, status=result.status,
                              reason=result.reason, checks=result.checks)


def _start_job(raw: list[str], background: BackgroundTasks, db: Session):
    if len(raw) > settings.max_bulk_emails:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"Max {settings.max_bulk_emails} emails per request")
    job = jobs.create_import_job(db, raw)
    background.add_task(jobs.run_job, job.id)
    return job


@router.post("/bulk", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def bulk_json(body: BulkRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Insert a JSON list of emails and verify them in the background."""
    return _start_job(body.emails, background, db)


@router.post("/upload", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
async def bulk_csv(background: BackgroundTasks, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload a CSV (column 'email', or one email per line). Handles 10k+ rows."""
    if not file.filename or not file.filename.lower().endswith((".csv", ".txt")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload a .csv or .txt file")
    raw = jobs.parse_csv(await file.read())
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File contains no emails")
    return _start_job(raw, background, db)


@router.get("", response_model=EmailPage)
def list_emails(
    status_: EmailStatus | None = Query(None, alias="status"),
    domain: str | None = None,
    job_id: int | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    total, items = repo.list_emails(db, status_, domain, job_id, page, size)
    return EmailPage(total=total, page=page, size=size, items=items)


@router.get("/stats", response_model=Stats)
def get_stats(job_id: int | None = None, db: Session = Depends(get_db)):
    return repo.stats(db, job_id)


@router.get("/export")
def export_csv(job_id: int | None = None, status_: EmailStatus | None = Query(None, alias="status"),
               db: Session = Depends(get_db)):
    """Download verification results as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["email", "status", "reason", "verified_at"])
    for address, st, reason, verified_at in repo.all_emails_for_export(db, job_id, status_):
        writer.writerow([address, st.value, reason or "", verified_at or ""])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=results.csv"})


@router.get("/{address}", response_model=EmailOut)
def get_email(address: str, db: Session = Depends(get_db)):
    email = repo.get_email(db, verifier.normalize(address))
    if email is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Email not found")
    return email


@router.delete("/{email_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_email(email_id: int, db: Session = Depends(get_db)):
    if not repo.delete_email(db, email_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Email not found")
