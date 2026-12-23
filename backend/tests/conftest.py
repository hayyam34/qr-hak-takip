import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-jwt-secret-key-at-least-32-chars-long"
os.environ["QR_SIGNING_SECRET"] = "test-qr-hmac-secret-at-least-32-chars-long"
os.environ["SMTP_MODE"] = "console"
os.environ["EXPOSE_DEV_OTP"] = "false"
os.environ["CORS_ORIGINS"] = "https://hayyam34.github.io"

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.email_service import email_service  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import otp_attempts, rate_limiter  # noqa: E402
from app import models  # noqa: E401, E402

get_settings.cache_clear()


@pytest.fixture()
def db_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield TestingSessionLocal
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session_factory):
    email_service.clear()
    rate_limiter.reset()
    otp_attempts.reset()

    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
