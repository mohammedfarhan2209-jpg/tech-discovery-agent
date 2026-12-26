# Manual discovery

Use Python 3.12 and the existing locked dependencies. With the Phase 1 database initialized, check the schema version before upgrading.

```sh
docker compose exec -T database psql -U postgres -d discovery -c 'TABLE schema_versions'
```

Only on an approved version 1 database, apply the additive migration once.

```sh
docker compose exec -T database psql -X -v ON_ERROR_STOP=1 -U postgres -d discovery < migrations/002.sql
```

Run one scan from the project root with `.venv/bin/python -m backend.discovery.engine`. This contacts four public services without account credentials and stores metadata locally. Do not expose the local API publicly. GET /api/discovery/status returns the latest run, last complete scan, source results, success and failure counts, earliest retry times, unverified candidate count and disabled scheduling state. The evidence lab remains independent. No endpoint starts a scan.

## Sampling and dates

- arXiv reads cs.AI and one rotating topic per scan. RSS timestamps describe announcements. Matching IDs collapse cross-listings. Replacement announcements are accepted only with a pinned revision. If neither feed yields items, a fixed arXiv API query requests up to ten recent cs.AI submissions. It shares the arXiv request limit and accepts only versioned arXiv links updated within seven days. A completed fallback check sets a 24-hour checkpoint. Only metadata enters the discovery queue.
- Anonymous GitHub search samples up to 15 machine learning repositories with over 100 stars, filtered to the last 90 days of creation and excluding the project owner's namespace. The first development scan used an unrestricted creation window. Release sampling reads up to 10 Ollama releases, excluding drafts and previews. Repository creation and release dates have distinct meanings.
- Hacker News samples eight newest IDs and skips IDs seen on the previous scan. Story time is a lead timestamp. No linked pages are fetched.
- Crossref rotates six title searches and samples up to 50 publication records with complete dates. The separate publication_matches tool compares DOI, normalized title and publication date against the registry on demand. It is not an independent verification of the paper or its claims.

Sampling can miss developments between runs. Exact source IDs, canonical URLs and normalized long titles drive deduplication. Matching titles may conflate distinct work on generic links. See [milestone rules](memory.md#milestones-and-duplicates) for stronger identifiers. Changed titles or URLs can split reports. Source counts measure availability only. Categories are keyword estimates. All candidates remain unverified, including old entries, routine releases and unrelated stories. No model or publication decision runs here.

## Controls and recovery

Only hardcoded HTTPS API roots are contacted. Redirects are refused. Each response is bounded to 4 MB. Requests have a 15 second inactivity timeout and at most two retries for transport and server errors. Rate limit signals defer processing. Requests are sequential with pauses per source. Per-run request caps are 6 arXiv, 6 GitHub, 30 Hacker News and 3 Crossref. Minimum scan spacing per source is 60, 900, 300 and 60 seconds respectively. Shared IP consumers may have used part of the provider quota already.

A PostgreSQL advisory lock excludes concurrent scans. Each source commits candidate records, observations and its checkpoint together. ETags enable conditional requests when available. Unexpected interruptions are flagged on the next scan. A cooldown is recorded as a skipped source. The [separate foreground worker](operations.md#worker-operation) checks interval eligibility and defaults off. No background timer, scheduled workflow or paid fallback is installed.

## Validation

Run `.venv/bin/python -m pytest -q` for offline tests with the existing local health check. After ingesting data, run `PYTHONPATH=. .venv/bin/python tests/replay_smoke.py` for a rollback-only replay and checkpoint failure check. Sequence counters can advance during this test.
