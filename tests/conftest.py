import os
import tempfile

# TEST_DATABASE_URL points tests at PostgreSQL. Its tables are dropped, so never
# point it at real data.
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")
os.environ["JWT_SECRET"] = "test-only-secret-" + "x" * 32
os.environ["ADMIN_PASSWORD"] = "test-admin-password"
os.environ["ANALYST_PASSWORD"] = "test-analyst-password"
os.environ.pop("GEMINI_API_KEY", None)

import pytest
from fastapi.testclient import TestClient

from api.db import Base, engine
from api.main import app


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


def auth(client, user):
    r = client.post("/auth/token", data={"username": user, "password": f"test-{user}-password"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return auth(client, "admin")


@pytest.fixture
def analyst(client):
    return auth(client, "analyst")
