"""Data-access layer: every SQL query lives here."""
from datetime import datetime, timezone

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Email, EmailStatus, JobStatus, VerificationJob


def create_job(db: Session, total: int) -> VerificationJob:
    job = VerificationJob(total=total, status=JobStatus.QUEUED)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_job(db: Session, job_id: int) -> VerificationJob | None:
    return db.get(VerificationJob, job_id)


def list_jobs(db: Session) -> list[VerificationJob]:
    return list(db.scalars(select(VerificationJob).order_by(VerificationJob.id.desc())))


def set_job_status(db: Session, job: VerificationJob, status: JobStatus, error: str | None = None) -> None:
    job.status = status
    job.error = error
    if status in (JobStatus.COMPLETED, JobStatus.FAILED):
        job.finished_at = datetime.now(timezone.utc)
    db.commit()


def existing_addresses(db: Session, addresses: list[str]) -> set[str]:
    found: set[str] = set()
    step = 900  # stay under SQLite's bound-parameter limit
    for i in range(0, len(addresses), step):
        found.update(db.scalars(select(Email.address).where(Email.address.in_(addresses[i:i + step]))))
    return found


def bulk_insert(db: Session, rows: list[dict]) -> None:
    """Insert in chunks with executemany: 10k rows in well under a second."""
    size = settings.insert_chunk_size
    for i in range(0, len(rows), size):
        db.execute(insert(Email), rows[i:i + size])
    db.commit()


def bulk_update_results(db: Session, rows: list[dict]) -> None:
    db.execute(update(Email), rows)  # rows contain primary key "id"
    db.commit()


def job_email_ids(db: Session, job_id: int) -> list[tuple[int, str]]:
    return list(db.execute(select(Email.id, Email.address).where(Email.job_id == job_id)))


def get_email(db: Session, address: str) -> Email | None:
    return db.scalar(select(Email).where(Email.address == address))


def upsert_single(db: Session, address: str, domain: str, status: EmailStatus, reason: str) -> Email:
    email = get_email(db, address)
    now = datetime.now(timezone.utc)
    if email is None:
        email = Email(address=address, domain=domain)
        db.add(email)
    email.status, email.reason, email.verified_at = status, reason, now
    db.commit()
    db.refresh(email)
    return email


def list_emails(db: Session, status: EmailStatus | None, domain: str | None,
                job_id: int | None, page: int, size: int) -> tuple[int, list[Email]]:
    query = select(Email)
    if status:
        query = query.where(Email.status == status)
    if domain:
        query = query.where(Email.domain == domain.lower())
    if job_id:
        query = query.where(Email.job_id == job_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Email.id).offset((page - 1) * size).limit(size))
    return total, list(items)


def delete_email(db: Session, email_id: int) -> bool:
    email = db.get(Email, email_id)
    if email is None:
        return False
    db.delete(email)
    db.commit()
    return True


def stats(db: Session, job_id: int | None = None) -> dict:
    base = select(Email.status, func.count()).group_by(Email.status)
    dom = select(Email.domain, func.count().label("n")).group_by(Email.domain).order_by(func.count().desc()).limit(10)
    if job_id:
        base, dom = base.where(Email.job_id == job_id), dom.where(Email.job_id == job_id)
    by_status = {s.value: 0 for s in EmailStatus}
    for status, count in db.execute(base):
        by_status[status.value] = count
    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "top_domains": [{"domain": d, "count": n} for d, n in db.execute(dom)],
    }


def all_emails_for_export(db: Session, job_id: int | None, status: EmailStatus | None):
    query = select(Email.address, Email.status, Email.reason, Email.verified_at).order_by(Email.id)
    if job_id:
        query = query.where(Email.job_id == job_id)
    if status:
        query = query.where(Email.status == status)
    return db.execute(query)
