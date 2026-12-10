"""Pytest configuration and shared fixtures for Backtrack.

Forces MOCK MODE via environment variables and isolates every test with a
fresh temporary SQLite database and temporary media directory.
"""

from __future__ import annotations

import io
import os
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

# Force mock mode before any app modules are imported.
os.environ["MOCK_MODE"] = "1"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ENVIRONMENT"] = "test"


def make_test_image_bytes(
    color: tuple[int, int, int] = (30, 120, 220),
    size: tuple[int, int] = (160, 160),
) -> bytes:
    """Create a small valid JPEG image in memory for multipart upload tests."""
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


@pytest.fixture()
def temp_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Configure environment and app paths to use a per-test temp SQLite DB."""
    db_file = tmp_path / "test_app.db"
    media_dir = tmp_path / "media"
    (media_dir / "private").mkdir(parents=True, exist_ok=True)
    (media_dir / "public").mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("MOCK_MODE", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("MEDIA_DIR", str(media_dir))
    return db_file


@pytest.fixture()
def db_session(temp_db_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Any, None, None]:
    """Yield an isolated SQLAlchemy session backed by a fresh temp SQLite DB."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app import db as app_db

    engine = create_engine(
        f"sqlite:///{temp_db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Ensure models are imported so Base.metadata has all tables.
    import app.models  # noqa: F401
    from app.services.events import rate_limiter

    rate_limiter.clear()

    if hasattr(app_db, "engine"):
        monkeypatch.setattr(app_db, "engine", engine)
    if hasattr(app_db, "SessionLocal"):
        monkeypatch.setattr(app_db, "SessionLocal", TestingSessionLocal)

    app_db.Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        app_db.Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(
    db_session: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Any, None, None]:
    """Yield a FastAPI TestClient wired to the isolated test database."""
    from fastapi.testclient import TestClient

    from app import config
    from app import db as app_db
    from app.main import app

    # Patch settings for isolated mock mode and temp media directory.
    settings = getattr(config, "settings", None)
    if settings is not None:
        media_dir = tmp_path / "media"
        (media_dir / "private").mkdir(parents=True, exist_ok=True)
        (media_dir / "public").mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(settings, "MEDIA_DIR", str(media_dir))
        monkeypatch.setattr(settings, "MOCK_MODE", True)
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "")

    def _override_get_db() -> Generator[Any, None, None]:
        try:
            yield db_session
        finally:
            pass

    if hasattr(app_db, "get_db"):
        app.dependency_overrides[app_db.get_db] = _override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
