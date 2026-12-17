"""Bulk import + background verification workflow."""
import csv
import io
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app import repository as repo
from app.database import SessionLocal
from app.models import EmailStatus, JobStatus, VerificationJob
from app.services import verifier

log = logging.getLogger(__name__)
PROGRESS_BATCH = 500


def parse_csv(content: bytes) -> list[str]:
    """Accept a CSV with an 'email' column, or a plain one-email-per-line file."""
    text = content.decode("utf-8-sig", errors="ignore")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0]]
    if "email" in header:
        idx = header.index("email")
        return [r[idx].strip() for r in rows[1:] if len(r) > idx and r[idx].strip()]
    return [r[0].strip() for r in rows if r and r[0].strip()]


def create_import_job(db: Session, raw_emails: list[str]) -> VerificationJob:
    """Dedupe, bulk-insert new addresses as PENDING and register a job."""
    unique = list(dict.fromkeys(verifier.normalize(e) for e in raw_emails if e.strip()))
    already = repo.existing_addresses(db, unique)
    new = [e for e in unique if e not in already]

    job = repo.create_job(db, total=len(new))
    job.duplicates = len(raw_emails) - len(new)
    db.commit()

    repo.bulk_insert(db, [
        {"address": e, "domain": e.rsplit("@", 1)[-1] if "@" in e else "",
         "status": EmailStatus.PENDING, "job_id": job.id}
        for e in new
    ])
    return job


def run_job(job_id: int) -> None:
    """Runs in the background with its own DB session."""
    db = SessionLocal()
    try:
        job = repo.get_job(db, job_id)
        if job is None:
            return
        repo.set_job_status(db, job, JobStatus.RUNNING)
        rows = repo.job_email_ids(db, job_id)

        verifier.prefetch_domains({addr.rsplit("@", 1)[-1] for _, addr in rows if "@" in addr})

        batch: list[dict] = []
        for email_id, address in rows:
            r = verifier.verify(address)
            batch.append({"id": email_id, "status": r.status, "reason": r.reason,
                          "verified_at": datetime.now(timezone.utc)})
            if len(batch) >= PROGRESS_BATCH:
                _flush(db, job, batch)
        _flush(db, job, batch)
        repo.set_job_status(db, job, JobStatus.COMPLETED)
    except Exception as exc:  # keep the failure visible on the job
        log.exception("Job %s failed", job_id)
        db.rollback()
        job = repo.get_job(db, job_id)
        if job:
            repo.set_job_status(db, job, JobStatus.FAILED, str(exc)[:500])
    finally:
        db.close()


def _flush(db: Session, job: VerificationJob, batch: list[dict]) -> None:
    if not batch:
        return
    repo.bulk_update_results(db, batch)
    job.processed += len(batch)
    db.commit()
    batch.clear()
