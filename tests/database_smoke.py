"""Run manually against the local migrated development database."""

from backend.db import agent_ready, connect

with connect() as db:
    assert agent_ready(db), "Check migrations 001–003 and application grants"
    assert db.execute("SELECT current_user").fetchone() == ("discovery_app",)
    assert db.execute(
        "SELECT has_schema_privilege('public','CREATE'),has_table_privilege('sources','DELETE'),has_database_privilege('discovery','TEMP')"
    ).fetchone() == (False, False, False)
    sid = db.execute(
        "INSERT INTO sources(name) VALUES ('smoke-'||gen_random_uuid()) RETURNING id"
    ).fetchone()[0]
    db.execute(
        "INSERT INTO evidence(source_id,external_id,embedding) VALUES (%s,'test','[3,4]')",
        (sid,),
    )
    assert db.execute(
        "SELECT embedding <-> '[0,0]' FROM evidence WHERE source_id=%s", (sid,)
    ).fetchone() == (5.0,)
    db.rollback()
    print("Restricted access and vector distance passed")
