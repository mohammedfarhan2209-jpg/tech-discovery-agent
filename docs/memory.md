# Phase 5 • Agent memory and recovery

## What the agent remembers

The agent reads the existing PostgreSQL observation and assessment history. This phase needs no schema change. Rechecks can recover an earlier primary-source finding even if the most recent assessment only recorded metadata. The candidate, full primary document hash, provider and finding contract version must match. The lookup excludes assessments after the run cutoff. An invalid finding schema triggers fresh extraction. The agent checks quoted support again and still looks for independent evidence and conflicts. It never reuses a previous score or decision as evidence.

The assessment records the earlier assessment ID in `recalled_from` when it uses memory. That reference is excluded from the deduplication hash. Identical source material can still yield different decisions as independent evidence changes. Providers are identified by their configured name. Bump the extraction contract version if the local model or prompt changes incompatibly.

## Milestones and duplicates

- The same source and external ID are idempotent. Different headlines that point to the same version of an arXiv paper through its abstract, PDF, HTML or arXiv DOI share a candidate.
- A shared long title cannot merge distinct arXiv identifiers, DOI links or GitHub URLs during new ingestion. Explicit paper revisions and different release tags have separate candidate histories. The dashboard groups them by paper ID or repository, without treating them as independent studies.
- Replacement announcements need an explicit positive arXiv version. An unpinned link does not establish which revision appeared. The timeline shows the resolved version when the primary record provides one.
- This policy is conservative. Unpinned and pinned observations may describe the same revision. Related software releases require a recognizable GitHub tag URL. Generic links still have the title heuristic. The change does not rewrite earlier records or split previously merged candidates.

## Inspect history

In **View analysis**, expand **Assessment history**. The dashboard loads this section on demand. If history is unavailable, close and reopen the section to retry. If the assessment changed, refresh the main feed. Saved items still live in the browser.

`GET /api/history/{candidate_id}` returns up to 20 most recent assessments, the full assessment count and up to 10 related observations. Ties use the assessment ID. A prior decision is historical. A failed publication audit appears as an audit failure. The response excludes scores, raw findings, prompts and full source documents. The endpoint reads one consistent snapshot and does not start research.

## Local backup and recovery drill

With the existing Docker Compose database healthy, run from the repository root while no scan or assessment is active.

```sh
PYTHONPATH=. .venv/bin/python scripts/backup.py
```

The script takes the agent lock during capture and uses PostgreSQL's custom dump format. It restores into a second, temporary PostgreSQL cluster in the database container's shared memory, with its own data directory and private Unix socket. TCP is disabled for that cluster. An isolated non-login role stands in for the application account. The script checks all 11 application tables by row counts and content checksums, sequence values, table grants, sequence usage and database connect privileges before and after restarting the temporary server. It stops and removes the temporary cluster. The running application database stays in place.

Only a successful drill creates a time-stamped private dump under `secrets/backups/`. Keep the printed SHA-256 checksum with your recovery records. Treat each dump as sensitive. Stored reports and research history are included. Role passwords, model files, browser bookmarks and full source articles are outside this backup. The dump is local and unencrypted. It cannot protect against loss of the entire workspace.

For recovery, verify the checksum and use a fresh, isolated PostgreSQL 17 cluster with the matching pgvector extension available. Create the restricted application role from migration 001 without a password, then use `pg_restore --exit-on-error --create` connected to that cluster's maintenance database. The archive creates the discovery database and its schema. Never run this against the active cluster. Verify the recovered data and access permissions before setting a new application password or switching connections. No automatic switch is performed.

The drill checks available shared memory before restoring. Larger databases will need more recovery space. On a low-space host, free capacity before starting new scans or creating additional local archives.

## Validation

```sh
sh scripts/check-phase3.sh
PYTHONPATH=. .venv/bin/python tests/memory_smoke.py
(cd frontend && npm test && npm run build)
```

The integration check uses rolled-back fixtures for duplicate links, releases, revisions, tied timestamps and recall boundaries. Database sequences can advance. Run the [dashboard checks](dashboard.md#checks) against a freshly started service for history, error recovery and mobile layout coverage.

Proposed commit — `feat: recall matching evidence, track assessment history and verify local recovery`
