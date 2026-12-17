# Foundation boundaries

## API

- GET /api/health reports API liveness, simulation mode, inactive integrations and configuration. TDA_THRESHOLD accepts 0–100 and defaults to 75. TDA_INTERVAL_HOURS accepts 1–168 and defaults to 6. These values are informational until later phases.
- GET /api/simulation/{case} accepts supported, missing or conflict. It returns decision, attempts and an ordered trace. Unknown cases return HTTP 422. No URL or free text is accepted.
- The frontend uses same-origin requests. Host validation, a restrictive content security policy and status-only application logs limit exposure. Do not enable network access until authentication and TLS are tested.

## Agent boundary

The host injects a lookup function into the graph. Only the fixture tool is wired. Decisions use deterministic rules over typed provenance labels. These labels are synthetic and cannot establish authenticity. Phase 2 adds collectors and Phase 3 adds evidence evaluation with a local model. The model will have no direct network, database or publication authority.

## Storage and inference

PostgreSQL 17 runs on loopback port 55432. Migration 001 creates sources, evidence, the vector extension and an admin-only version table. The application can select, insert and update source and evidence rows. It cannot delete rows or create tables. The health endpoint checks table access and vector support. The simulation makes no persistent writes.

Database credentials live in the ignored secrets directory with owner-only permissions. A dedicated Docker volume holds the admin password for initial startup. Keep the secrets and data volumes private. A volume survives restarts but is not a backup. The isolated inference service remains inactive.

## Reproducibility

Python dependencies are hash locked. The frontend uses npm integrity locks with lifecycle scripts disabled during installation. Direct package licenses include MIT, BSD, Apache, ISC and LGPL for psycopg. Preserve applicable notices and review transitive licenses before distribution. Keep private data, credentials and generated assets out of Git. No automatic billing or hosted workflows are configured.
