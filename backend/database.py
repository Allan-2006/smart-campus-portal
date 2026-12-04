"""
Smart Campus Portal - Database Connection & Schema Initialization
Course: MG6SECBCA300 - Software Development Lab
"""

from pathlib import Path
import sqlite3
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

# Resolve project root and file paths cleanly across Windows/Linux
BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_DIR = BASE_DIR / "database"
DB_PATH = DATABASE_DIR / "smart_campus.db"
SCHEMA_PATH = DATABASE_DIR / "schema.sql"

DATABASE_URL = f"sqlite:///{DB_PATH.as_posix()}"

# Configure SQLAlchemy Engine for SQLite + FastAPI multi-threaded requests
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
    future=True,
)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, connection_record) -> None:
    """Enforce foreign key constraints and WAL mode on every SQLite connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    cursor.execute("PRAGMA journal_mode = WAL;")
    cursor.close()


SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)

Base = declarative_base()


def init_db() -> None:
    """
    Create the database directory if missing and execute database/schema.sql
    to initialize all 3NF tables, indexes, and default seed records.
    """
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found at: {SCHEMA_PATH}")

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    # Use raw sqlite3 executescript to cleanly run multi-statement DDL + seed SQL
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(schema_sql)
        conn.commit()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_health() -> dict:
    """Verify database connectivity and return table counts for diagnostics."""
    with engine.connect() as conn:
        tables = conn.execute(
            text(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            )
        ).scalars().all()
    return {
        "database_path": str(DB_PATH),
        "tables": list(tables),
        "table_count": len(tables),
    }


if __name__ == "__main__":
    init_db()
    status = check_db_health()
    print(f"Database initialized at: {status['database_path']}")
    print(f"Tables created ({status['table_count']}): {', '.join(status['tables'])}")
