"""Put the database into a known state before a test or an evaluation scenario."""

from sqlalchemy import text

from backend.database import SessionLocal, engine
from backend.models import Base
from seed import seed

SAFE_NAMES = ("test", "eval")


def reset_database(keep_knowledge: bool = False) -> None:
    """Empty every table and seed the demo event again.

    This deletes data, so it refuses to touch a database that is not
    clearly meant for it.
    """
    name = engine.url.database or ""
    if not any(word in name for word in SAFE_NAMES):
        raise RuntimeError(
            f"Refusing to reset database {name!r}. "
            "Use one whose name contains 'test' or 'eval'."
        )

    tables = ", ".join(
        f'"{table.name}"'
        for table in Base.metadata.sorted_tables
        if not (keep_knowledge and table.name.startswith("knowledge_"))
    )
    with SessionLocal() as db:
        db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        db.commit()
    seed(quiet=True)
