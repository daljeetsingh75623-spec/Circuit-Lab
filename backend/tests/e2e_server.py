"""Disposable API for Playwright. Run from backend/ via the frontend test config."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

# Override local settings before importing the app and constructing the engine.
workspace = TemporaryDirectory(prefix="circuitlab-e2e-")
os.environ.update(
    DATABASE_URL=f"sqlite:///{Path(workspace.name).as_posix()}/test.db",
    LLM_API_KEY="",
    GROQ_API_KEY="",
    CORS_ORIGINS='["http://127.0.0.1:5189"]',
)

from app.core.database import Base, engine
from app.main import app

Base.metadata.create_all(engine)
