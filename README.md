# Email Verification System (FastAPI)

A small but complete **email verification REST API** built with FastAPI for the
*Software Construction & Development (SCD)* course.
It verifies single emails instantly and can **bulk-import ~10,000 emails** from a CSV
file or JSON list, verifying them in the background while you track progress.

---

## 1. Features

| Feature | Description |
|---|---|
| Single verification | `POST /emails/verify` returns the result immediately |
| Bulk import (CSV) | Upload a `.csv`/`.txt` with 10k+ emails, processed as a background job |
| Bulk import (JSON) | `POST /emails/bulk` with a list of emails |
| De-duplication | Case-insensitive; already-stored emails are skipped and counted |
| Job tracking | `GET /jobs/{id}` shows status, processed count and % progress |
| Search & paging | Filter by status, domain or job, with pagination |
| Statistics | Totals per status and the top 10 domains |
| CSV export | Download results, optionally filtered |
| Automated tests | 13 pytest tests, including a 10,000-email upload |

## 2. Verification rules

Each email goes through these checks in order:

1. **Syntax**: RFC-compliant format (`email-validator` library)
2. **Disposable domain**: rejects throw-away providers (mailinator, yopmail, …)
3. **MX record**: the domain must have a mail server (DNS MX, or A as a fallback)
4. **Role account**: flags generic inboxes (`admin@`, `info@`, `support@`, …)

| Result | Meaning |
|---|---|
| `valid` | Passed every check |
| `risky` | Role-based address, or the DNS lookup could not finish |
| `invalid` | Bad syntax, disposable provider, or no mail server |
| `pending` | Imported, not verified yet |

**Performance:** DNS is looked up **once per unique domain** (cached, done in parallel),
not once per email, and rows are written with chunked bulk inserts/updates. 10,000 emails
are imported in under a second; verification takes from a few seconds (MX checks off)
to about 2 minutes (live DNS, ~330 unique domains).

## 3. Tech stack / requirements

- **Python 3.10+** (tested on 3.12)
- FastAPI, Uvicorn: web framework and ASGI server
- SQLAlchemy 2.0 + SQLite: database (no setup needed)
- Pydantic v2 / pydantic-settings: validation and configuration
- email-validator, dnspython: verification
- pytest, httpx: testing

All versions are pinned in `requirements.txt`.

## 4. Project structure

```
SCD Project/
├── app/
│   ├── main.py            # FastAPI app, router registration, startup (creates tables)
│   ├── config.py          # Settings (env vars with EV_ prefix)
│   ├── database.py        # Engine, session, Base, get_db dependency
│   ├── models.py          # ORM models: Email, VerificationJob + status enums
│   ├── schemas.py         # Pydantic request/response models
│   ├── repository.py      # Data-access layer (all SQL queries)
│   ├── routers/
│   │   ├── emails.py      # /emails endpoints
│   │   └── jobs.py        # /jobs endpoints
│   └── services/
│       ├── verifier.py    # Verification rules (syntax, disposable, MX, role)
│       └── jobs.py        # CSV parsing, bulk import, background processing
├── scripts/
│   └── generate_emails.py # Creates a sample CSV of 10,000 test emails
├── tests/
│   ├── conftest.py        # Test DB + client fixture (MX checks off)
│   ├── test_verifier.py   # Unit tests for the rules
│   └── test_api.py        # API tests incl. 10k CSV upload
├── requirements.txt
└── README.md
```

**Architecture (layered):** `Router (HTTP)` → `Service (business logic)` → `Repository (DB)` → `Models`.
Each layer has one job, so the code is easy to test and change. This follows the SCD
principles of separation of concerns, single responsibility and modularity.

## 5. Setup & run

```bash
# 1. Clone
git clone https://github.com/Harisshah478/email-verification-fastapi.git
cd email-verification-fastapi

# 2. Virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the API
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000/docs** for the interactive Swagger UI, where every
endpoint can be tried from the browser.

### Insert 10,000 emails

```bash
python scripts/generate_emails.py 10000 sample_emails.csv
curl -F "file=@sample_emails.csv" http://127.0.0.1:8000/emails/upload
# returns {"id": 1, "status": "queued", "total": 10000, ...}

curl http://127.0.0.1:8000/jobs/1           # progress
curl http://127.0.0.1:8000/emails/stats?job_id=1
curl -o results.csv http://127.0.0.1:8000/emails/export?job_id=1
```

Or use the `/emails/upload` endpoint in Swagger (`/docs`) and choose the file.

### Run tests

```bash
pytest -q
```

## 6. API reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/emails/verify` | Verify one email `{"email": "a@b.com"}` |
| POST | `/emails/bulk` | Bulk import JSON `{"emails": [...]}` → job |
| POST | `/emails/upload` | Bulk import CSV/TXT file → job |
| GET | `/emails` | List emails, filters `status`, `domain`, `job_id`, `page`, `size` |
| GET | `/emails/stats` | Counts per status and top domains (optional `job_id`) |
| GET | `/emails/export` | Download CSV (optional `job_id`, `status`) |
| GET | `/emails/{address}` | Get one stored email |
| DELETE | `/emails/{id}` | Delete an email |
| GET | `/jobs` | List all import jobs |
| GET | `/jobs/{id}` | Job status and progress |

Example response from `/emails/verify`:

```json
{
  "email": "john.doe@gmail.com",
  "status": "valid",
  "reason": "Passed all checks",
  "checks": {"syntax": true, "not_disposable": true, "mx": true, "not_role": true}
}
```

## 7. Configuration

Set environment variables (or put them in a `.env` file):

| Variable | Default | Purpose |
|---|---|---|
| `EV_DATABASE_URL` | `sqlite:///./emails.db` | Any SQLAlchemy URL (e.g. PostgreSQL) |
| `EV_CHECK_MX` | `true` | Turn DNS MX checks off for offline/fast runs |
| `EV_DNS_TIMEOUT` | `5.0` | Seconds per DNS query |
| `EV_DNS_RETRIES` | `1` | Retries after a DNS timeout |
| `EV_DNS_WORKERS` | `10` | Parallel DNS lookups |
| `EV_MAX_BULK_EMAILS` | `50000` | Max emails per request |

## 8. Database design

**emails**: `id`, `address` (unique, indexed), `domain` (indexed), `status` (indexed),
`reason`, `job_id` → verification_jobs, `created_at`, `verified_at`

**verification_jobs**: `id`, `status` (queued/running/completed/failed), `total`,
`processed`, `duplicates`, `error`, `created_at`, `finished_at`

## 9. Limitations / future work

- No SMTP mailbox check (many providers block it, so it isn't reliable)
- Background jobs run in-process; a queue such as Celery/RQ would suit larger loads
- Disposable/role lists are small built-in sets and could load from a maintained list
- No authentication or rate limiting yet
