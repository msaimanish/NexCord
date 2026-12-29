"""Tests run against a real Postgres with pgvector, never against your own data.

Set TEST_DATABASE_URL to use an existing server (its database name must contain
"test"). Without it, an embedded Postgres from the `pgserver` package is used.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _database_url(tmp: Path) -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        return url
    pgserver = pytest.importorskip("pgserver")
    server = pgserver.get_server(tmp, cleanup_mode="stop")
    server.psql("CREATE DATABASE nexcord_test")
    uri = server.get_uri().replace("/postgres?", "/nexcord_test?")
    return uri.replace("postgresql://", "postgresql+psycopg://")


def pytest_configure(config):
    import shutil
    import tempfile

    # A short path: Postgres sockets fail on long ones.
    config._nexcord_tmp = tempfile.mkdtemp(prefix="nx")
    os.environ["DATABASE_URL"] = _database_url(Path(config._nexcord_tmp))
    os.environ["ML_URL"] = "http://127.0.0.1:9"  # nothing listens here
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("GOOGLE_API_KEY", None)
    config.add_cleanup(lambda: shutil.rmtree(config._nexcord_tmp, ignore_errors=True))

    from sqlalchemy import create_engine, text

    engine = create_engine(os.environ["DATABASE_URL"], isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    engine.dispose()
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        check=True,
        capture_output=True,
    )

    from backend.agent.graph import get_graph

    get_graph()


@pytest.fixture(autouse=True)
def fresh_database():
    from evaluation.reset import reset_database

    reset_database()


@pytest.fixture
def db():
    from backend.database import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture
def incident(db):
    """Look an incident up by type, on the Robotics Final unless told otherwise."""
    from sqlalchemy import select

    from backend.models import Incident

    def find(type_: str) -> Incident:
        return db.scalars(select(Incident).where(Incident.type == type_).order_by(Incident.id)).first()

    return find
