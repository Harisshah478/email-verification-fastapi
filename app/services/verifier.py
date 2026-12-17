"""Email verification logic.

Checks performed, in order:
  1. syntax      - RFC-compliant format (email-validator library)
  2. disposable  - domain is not a throw-away mailbox provider
  3. mx          - domain publishes MX (or A) records, i.e. can receive mail
  4. role        - local part is not a role account (admin@, info@ ...)

Result:
  invalid -> fails syntax, is disposable, or has no mail server
  risky   -> role account, or DNS lookup could not be completed
  valid   -> passes every check
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import dns.exception
import dns.resolver
from email_validator import EmailNotValidError, validate_email

from app.config import settings
from app.models import EmailStatus

DISPOSABLE_DOMAINS = frozenset({
    "mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com",
    "temp-mail.org", "yopmail.com", "trashmail.com", "getnada.com",
    "throwawaymail.com", "dispostable.com", "fakeinbox.com", "sharklasers.com",
    "maildrop.cc", "mintemail.com", "emailondeck.com",
})

ROLE_ACCOUNTS = frozenset({
    "admin", "administrator", "info", "support", "sales", "contact", "help",
    "noreply", "no-reply", "postmaster", "webmaster", "billing", "office", "team",
})


@dataclass
class Result:
    email: str
    status: EmailStatus
    reason: str
    domain: str = ""
    checks: dict[str, bool] = field(default_factory=dict)


def normalize(raw: str) -> str:
    return raw.strip().lower()


def check_syntax(email: str) -> tuple[bool, str, str]:
    """Return (ok, normalized_email_or_error, domain)."""
    try:
        info = validate_email(email, check_deliverability=False)
        return True, info.normalized.lower(), info.domain.lower()
    except EmailNotValidError as exc:
        domain = email.rsplit("@", 1)[-1] if "@" in email else ""
        return False, str(exc), domain


_mx_cache: dict[str, bool] = {}


def domain_has_mail_server(domain: str) -> bool | None:
    """True/False if known, None if DNS could not answer (timeout, no network).

    Only definite answers are cached, so a transient timeout is retried later.
    """
    if domain in _mx_cache:
        return _mx_cache[domain]
    for _ in range(settings.dns_retries + 1):
        answer = _lookup(domain)
        if answer is not None:
            _mx_cache[domain] = answer
            return answer
    return None


def _lookup(domain: str) -> bool | None:
    resolver = dns.resolver.Resolver()
    resolver.lifetime = settings.dns_timeout
    try:
        resolver.resolve(domain, "MX")
        return True
    except (dns.resolver.NXDOMAIN, dns.resolver.NoNameservers):
        return False
    except dns.resolver.NoAnswer:
        # RFC 5321: fall back to an A record when no MX exists
        try:
            resolver.resolve(domain, "A")
            return True
        except dns.exception.DNSException:
            return False
    except dns.exception.DNSException:
        return None


def prefetch_domains(domains: set[str]) -> None:
    """Warm the MX cache in parallel; one lookup per unique domain, not per email."""
    if not settings.check_mx or not domains:
        return
    with ThreadPoolExecutor(max_workers=settings.dns_workers) as pool:
        list(pool.map(domain_has_mail_server, domains))


def verify(raw: str, check_mx: bool | None = None) -> Result:
    check_mx = settings.check_mx if check_mx is None else check_mx
    email = normalize(raw)

    ok, value, domain = check_syntax(email)
    checks = {"syntax": ok}
    if not ok:
        return Result(email, EmailStatus.INVALID, f"Invalid syntax: {value}", domain, checks)
    email = value
    local = email.split("@", 1)[0]

    checks["not_disposable"] = domain not in DISPOSABLE_DOMAINS
    if not checks["not_disposable"]:
        return Result(email, EmailStatus.INVALID, "Disposable email provider", domain, checks)

    if check_mx:
        has_mx = domain_has_mail_server(domain)
        checks["mx"] = bool(has_mx)
        if has_mx is False:
            return Result(email, EmailStatus.INVALID, "Domain has no mail server", domain, checks)
        if has_mx is None:
            return Result(email, EmailStatus.RISKY, "DNS lookup failed", domain, checks)

    checks["not_role"] = local not in ROLE_ACCOUNTS
    if not checks["not_role"]:
        return Result(email, EmailStatus.RISKY, "Role-based address", domain, checks)

    return Result(email, EmailStatus.VALID, "Passed all checks", domain, checks)
