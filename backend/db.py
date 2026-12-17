"""Metadata only. Importing this module never opens a connection."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    func,
)

metadata = MetaData()
sources = Table(
    "sources",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=False, unique=True),
)
evidence = Table(
    "evidence",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("source_id", ForeignKey("sources.id"), nullable=False),
    Column("external_id", String(512), nullable=False),
    Column(
        "retrieved_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    ),
    Column("embedding", Vector()),
    UniqueConstraint("source_id", "external_id"),
)


def connect():
    """Open an application connection with no administrative fallback."""
    from pathlib import Path

    import psycopg

    password = Path(__file__).resolve().parents[1] / "secrets/app_password"
    return psycopg.connect(
        host="127.0.0.1",
        port=55432,
        user="discovery_app",
        dbname="discovery",
        password=password.read_text().strip(),
        connect_timeout=3,
    )


def status():
    import psycopg

    try:
        with connect() as db:
            db.execute("SELECT embedding FROM evidence LIMIT 0")
            return (
                "ready"
                if db.execute("SELECT vector_dims('[1]'::vector)").fetchone() == (1,)
                else "unavailable"
            )
    except FileNotFoundError:
        return "unconfigured"
    except (OSError, psycopg.Error):
        return "unavailable"
