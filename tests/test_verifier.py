from app.models import EmailStatus
from app.services import verifier
from app.services.jobs import parse_csv


def test_valid_email():
    r = verifier.verify("John.Doe@Gmail.com", check_mx=False)
    assert r.status == EmailStatus.VALID
    assert r.email == "john.doe@gmail.com"


def test_bad_syntax():
    for bad in ["plainaddress", "a@@b.com", "@nouser.com", "space in@mail.com"]:
        assert verifier.verify(bad, check_mx=False).status == EmailStatus.INVALID


def test_disposable():
    r = verifier.verify("x@mailinator.com", check_mx=False)
    assert r.status == EmailStatus.INVALID
    assert "Disposable" in r.reason


def test_role_account_is_risky():
    assert verifier.verify("admin@example.com", check_mx=False).status == EmailStatus.RISKY


def test_mx_missing_is_invalid(monkeypatch):
    monkeypatch.setattr(verifier, "domain_has_mail_server", lambda d: False)
    assert verifier.verify("a@nowhere-domain.com", check_mx=True).status == EmailStatus.INVALID


def test_mx_timeout_is_risky(monkeypatch):
    monkeypatch.setattr(verifier, "domain_has_mail_server", lambda d: None)
    assert verifier.verify("a@slow-domain.com", check_mx=True).status == EmailStatus.RISKY


def test_parse_csv_with_header_and_plain():
    assert parse_csv(b"name,email\nA,a@x.com\nB,b@x.com\n") == ["a@x.com", "b@x.com"]
    assert parse_csv(b"a@x.com\nb@x.com\n") == ["a@x.com", "b@x.com"]
