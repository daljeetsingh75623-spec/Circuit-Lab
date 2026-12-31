from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


def _build_engine_kwargs(database_url: str) -> dict:
    if database_url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {}


engine = create_engine(
    settings.DATABASE_URL,
    **_build_engine_kwargs(settings.DATABASE_URL),
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def ensure_nullable_design_project_id(target_engine=engine) -> None:
    """Migrate legacy SQLite `designs.project_id` from NOT NULL to NULLABLE."""
    if not str(target_engine.url).startswith("sqlite"):
        return
    with target_engine.begin() as conn:
        cols = conn.execute(text("PRAGMA table_info(designs)")).fetchall()
        if not cols:
            return
        proj_col = next((c for c in cols if c[1] == "project_id"), None)
        if not proj_col or proj_col[3] == 0:
            return
        col_names = ", ".join(c[1] for c in cols)
        create_sql = conn.execute(
            text("SELECT sql FROM sqlite_master WHERE type='table' AND name='designs'")
        ).scalar()
        if not create_sql:
            return
        new_sql = create_sql.replace(
            "project_id VARCHAR(36) NOT NULL", "project_id VARCHAR(36)"
        )
        if new_sql == create_sql:
            return
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        conn.execute(text(new_sql.replace("CREATE TABLE designs", "CREATE TABLE designs_new", 1)))
        conn.execute(text(f"INSERT INTO designs_new ({col_names}) SELECT {col_names} FROM designs"))
        conn.execute(text("DROP TABLE designs"))
        conn.execute(text("ALTER TABLE designs_new RENAME TO designs"))
        conn.execute(text("PRAGMA foreign_keys=ON"))


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is closed after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
