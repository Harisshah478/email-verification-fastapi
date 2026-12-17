"""FastAPI application entry point.  Run:  uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import init_db
from app.routers import emails, jobs

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Verify single emails or bulk-import ~10k emails (CSV/JSON) and verify them in the background.",
    lifespan=lifespan,
)
app.include_router(emails.router)
app.include_router(jobs.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "mx_checks": settings.check_mx}
