from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db import Base, engine
from app.main import app

os.environ["DATABASE_URL"] = "sqlite:///./test_repolens.db"
os.environ["REPOSITORY_STORAGE_ROOT"] = "./test_repository_storage"

get_settings.cache_clear()


@pytest.fixture(autouse=True)
def clean_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.core import config

    storage = tmp_path / "repositories"
    monkeypatch.setenv("REPOSITORY_STORAGE_ROOT", str(storage))
    config.get_settings.cache_clear()

    # The app's settings object was created at import time,
    # so update the path directly for tests.
    from app.api import routes

    routes.get_settings().repository_storage_root = storage

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    yield

    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client
