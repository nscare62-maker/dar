"""Pytest fixtures for isolated in-memory / temp-dir testing of GRIDGUARD AI."""

import os
import tempfile
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Ensure isolated test database and ML store before importing app modules
_TEST_DIR = Path(tempfile.mkdtemp(prefix="gridguard_test_"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(_TEST_DIR / 'test_gridguard.db').as_posix()}"
os.environ["ML_MODEL_DIR"] = str(_TEST_DIR / "models")
os.environ["ML_BACKEND"] = "auto"
os.environ["ALLOW_LOCAL_DEMO_AUTH"] = "true"
os.environ["FIREBASE_PROJECT_ID"] = ""
os.environ["LOCAL_JWT_SECRET"] = "test-secret-key-for-gridguard-unit-tests-32b"
os.environ["IOT_DEVICE_HMAC_PEPPER"] = "test-iot-pepper-for-unit-tests"

from app.core.config import get_settings

get_settings.cache_clear()

from app.db.database import AsyncSessionLocal, init_db  # noqa: E402
from app.db.seed import bootstrap_application_data  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest_asyncio.fixture(scope="session")
async def test_app():
    await init_db()
    async with AsyncSessionLocal() as db:
        await bootstrap_application_data(db)
    app = create_app(enable_background_worker=False, enable_rate_limit=False)
    yield app


@pytest_asyncio.fixture
async def client(test_app):
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


async def login_as(client: AsyncClient, email: str, password: str) -> dict:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
