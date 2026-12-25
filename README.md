# Tech Discovery Agent

Phase 1 provides an offline evidence-routing lab. The React client calls a local FastAPI service. Each simulation runs a fresh LangGraph state machine over synthetic records with tracing disabled. It requests the original source, seeks independent support and stops after two lookups. Conflicts trigger review. Ready for analysis means the example passed a provenance check only.

Phase 2 adds a [manual discovery engine](docs/discovery.md). The evidence lab still uses synthetic data. Model inference, automatic scheduling and publication are disabled. See [design and roadmap](docs/phase-0.md) and [foundation notes](docs/foundation.md).

## Local setup

Tested with Python 3.12, uv, Node 24 and npm 11. From the project root run the following commands.

```sh
python3 -m venv .venv
uv pip sync --require-hashes requirements.lock
(cd frontend && npm ci --ignore-scripts && npm run build)
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8011 --no-access-log
```

Visit http://127.0.0.1:8011 on the same computer. Keep this unauthenticated development service on loopback. Restart it after the first frontend build. The simulation works without database credentials.

## Validation

```sh
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend tests
(cd frontend && npm test && npm run build)
docker compose config -q
```

With the local service running, use a Python environment with Playwright and system Chromium at /usr/bin/chromium to run `python3 tests/browser_smoke.py`. This optional browser check uses the existing development computer's tooling.

## Optional local database

For a new installation only, run `sh bootstrap.sh` from the project root with Docker Compose and OpenSSL available. This creates local secrets, initializes the database and applies migration 001. Never rerun on an existing installation. Start an initialized instance with `docker compose up -d --wait database`. Leave inference disabled.

Run `PYTHONPATH=. .venv/bin/python tests/database_smoke.py` to check the restricted account and vector distance in a rolled-back transaction. The API health check reports database readiness separately from simulation availability.

See [Phase 3 architecture and local model trial](docs/intelligence.md). The trial runs separately from the synthetic evidence lab.

The [intelligence notes](docs/intelligence.md#replication-checks-and-historical-trial) cover replication checks and the version-pinned historical model trial.

### Emerging signals

After a manual assessment batch, inspect unverified findings at `GET /api/intelligence/emerging` and qualified results separately at `GET /api/intelligence/verified`. A signal has no published score. Run another batch to reassess eligible cases. See [reassessment rules and API details](docs/intelligence.md#emerging-signals-and-reassessment).

Phase 3 also supports [source-specific analysis and release-note checks](docs/intelligence.md#software-research-and-evidence-quality).

See [release comparison validation](docs/intelligence.md#release-comparison-validation) for how repeated changelog entries and maintenance updates are filtered.

[Paper links and version checks](docs/intelligence.md#paper-links-and-version-checks) explains how the agent resolves arXiv links from Hacker News and checks which version a study reproduced.

Phase 3 now [refines crowded evidence searches](docs/intelligence.md#independent-evidence-search) and includes a [local model trial](docs/intelligence.md#synthetic-signal-trial) for advances, routine updates, proposals and negative results.

See [scoring safeguards](docs/intelligence.md#scoring-safeguards) for the supported comparisons, source checks and manual scoring trial.

The [evidence selection notes](docs/intelligence.md#evidence-selection-and-missing-information) explain how the agent links each rating to a source passage and flags missing developer access or migration evidence.

The [real abstract replay](docs/intelligence.md#real-abstract-replay) checks whether the agent distinguishes reproducing an implementation from reproducing a reported outcome.

Run the [second abstract sample](docs/intelligence.md#second-abstract-sample) and [full synthetic scoring trial](docs/intelligence.md#full-synthetic-scoring-trial) to check replication decisions and citation relevance.
