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


def agent_ready(db):
    """Check installed capabilities without writing data or needing admin access."""
    # schema_versions is intentionally readable only by the database owner.
    # Probe the relations and privileges that the agent actually needs instead.
    return db.execute("""
        WITH columns_check AS (
            SELECT embedding, checkpoint, report, available_at
            FROM public.evidence, public.source_state,
                 public.assessments, public.research_checkpoints LIMIT 0
        ), required(name, mutable) AS (VALUES
            ('sources', true), ('evidence', true),
            ('scan_runs', true), ('scan_results', false), ('source_state', true),
            ('candidates', false), ('candidate_keys', false), ('observations', false),
            ('assessments', false), ('research_checkpoints', true)
        )
        SELECT current_user = 'discovery_app'
            AND vector_dims('[1]'::vector) = 1
            AND NOT has_schema_privilege('public', 'CREATE')
            AND NOT has_database_privilege(current_database(), 'TEMP')
            AND (SELECT bool_and(
                has_table_privilege('public.' || name, 'SELECT')
                AND has_table_privilege('public.' || name, 'INSERT')
                AND has_table_privilege('public.' || name, 'UPDATE') = mutable
                AND NOT has_table_privilege('public.' || name, 'DELETE,TRUNCATE')
            ) FROM required)
            AND (SELECT bool_and(has_sequence_privilege(name, 'USAGE'))
                 FROM unnest(ARRAY['public.sources_id_seq', 'public.evidence_id_seq',
                     'public.scan_runs_id_seq', 'public.candidates_id_seq',
                     'public.assessments_id_seq']) AS seq(name))
    """).fetchone() == (True,)


def status():
    import psycopg

    try:
        with connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            return "ready" if agent_ready(db) else "unavailable"
    except FileNotFoundError:
        return "unconfigured"
    except (OSError, psycopg.Error):
        return "unavailable"
