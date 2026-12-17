import os
import tempfile

# Isolated DB and no network calls during tests (must be set before importing app)
_tmp = tempfile.mkdtemp()
os.environ["EV_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["EV_CHECK_MX"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
