# Tech Discovery Agent

Find recently announced technology before broad adoption. The [Launches dashboard](docs/dashboard.md#launch-watchlist) shows the name, plain-language explanation, dated evidence, preliminary scores for opportunity, impact and future potential, and the biggest uncertainty. It ranks by opportunity by default. These estimates cannot predict adoption.

The live worker screens Show HN and Launch HN posts plus recent public GitHub projects with a first observed release. The default window is 30 days. **Research** preserves earlier evidence reports and **Archive** contains the raw queue. Technology pairing and idea generation have been retired. No new database migration or dependency is needed.

**[Set up the agent on a Windows laptop with WSL 2 or on Linux](docs/laptop.md)**. Check the computer with `python3 scripts/laptop.py check`. The local dashboard and live discovery have separate startup commands. For a large queue, [optional backlog processing](docs/laptop.md#optional-faster-processing) can assess fresh candidates between scans. **Activity** distinguishes screening, local model calls and reused analysis.

Phase 1 provides an offline evidence-routing lab. The React client calls a local FastAPI service. Each simulation runs a fresh LangGraph state machine over synthetic records with tracing disabled. It requests the original source, seeks independent support and stops after two lookups. Conflicts trigger review. Ready for analysis means the example passed a provenance check only.

Phase 2 adds a [manual discovery engine](docs/discovery.md). The evidence lab still uses synthetic data. The API runs no model, scheduler or publication job. See [design and roadmap](docs/phase-0.md) and [foundation notes](docs/foundation.md).

Phase 3 adds a manually run local AI agent for evidence gathering, comparison and scoring. The [Phase 3 acceptance record](docs/phase-3.md) explains the checks, results and limitations. After setup and ingestion, run `sh scripts/check-phase3.sh` to repeat the automated and PostgreSQL checks.

Phase 4 adds the [local discovery dashboard](docs/dashboard.md). Browse signals, check sources and scores, filter by date or impact, and save items in this browser. The flask icon opens the original evidence lab.

Phase 5 adds [agent memory and recovery](docs/memory.md). The agent can reuse a matching extraction across retries and track separate revisions. Expand **Assessment history** in a report to review earlier decisions and related milestones. Local backups include a restore and restart check.

Phase 6 adds [offline evaluation results and instructions](docs/evaluation.md). Run `sh scripts/check-phase6.sh` against an initialized development database to check evidence dates, decisions, citations and duplicates. The local model trial uses separate private inputs.

Phase 7 provides a [private HTTPS entry point and opt-in discovery worker](docs/operations.md). Run `sh scripts/check-phase7.sh` for the local acceptance suite. Use `.venv/bin/python -m backend.preflight` to check the installed services before activation. Scheduling and deployment are off by default. The development server below has no sign-in.

## Local setup

Tested with Python 3.12, uv, Node 24 and npm 11. From the project root run the following commands.

```sh
python3 -m venv .venv
uv pip sync --require-hashes requirements.lock
(cd frontend && npm ci --ignore-scripts && npm run build)
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8011 --no-access-log
```

Visit http://127.0.0.1:8011 on the same computer. Keep this unauthenticated development service on loopback. Restart it after the first frontend build. The dashboard reads an initialized database. The simulation at `/#lab` works without database credentials.

## Validation

```sh
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend tests
(cd frontend && npm test && npm run build)
docker compose config -q
```

With the local service running, use a Python environment with Playwright and system Chromium at /usr/bin/chromium to run `python3 tests/browser_smoke.py` and `python3 tests/dashboard_smoke.py`. This optional browser check uses the existing development computer's tooling.

## Optional local database

For a new installation only, run `sh bootstrap.sh` from the project root with Docker Compose and OpenSSL available. This creates local secrets, initializes the database and applies migration 001. Never rerun on an existing installation. Start an initialized instance with `docker compose up -d --wait database`. Leave inference disabled.

For the full agent, follow the instructions for [migration 002](docs/discovery.md#manual-discovery) and [migration 003](docs/intelligence.md#local-trial) in order after approval. Run `PYTHONPATH=. .venv/bin/python tests/database_smoke.py` to check the restricted account and vector distance in a rolled-back transaction. The API health check reports database readiness separately from simulation availability.

See [Phase 3 architecture and local model trial](docs/intelligence.md). The trial runs separately from the synthetic evidence lab.

The [intelligence notes](docs/intelligence.md#replication-checks-and-historical-trial) cover replication checks and the version-pinned historical model trial.

### Emerging signals

After a manual assessment batch, inspect unverified findings at `GET /api/intelligence/emerging` and qualified results separately at `GET /api/intelligence/verified`. A signal has no published score. Its `research_plan` lists missing comparison evidence and topics to investigate. Run another batch to reassess eligible cases. See [reassessment rules and API details](docs/intelligence.md#emerging-signals-and-reassessment).

Phase 3 also supports [source-specific analysis and release-note checks](docs/intelligence.md#software-research-and-evidence-quality).

See [release comparison validation](docs/intelligence.md#release-comparison-validation) for how repeated changelog entries and maintenance updates are filtered.

[Paper links and version checks](docs/intelligence.md#paper-links-and-version-checks) explains how the agent resolves arXiv links from Hacker News and checks which version a study reproduced.

Phase 3 now [refines crowded evidence searches](docs/intelligence.md#independent-evidence-search) and includes a [local model trial](docs/intelligence.md#synthetic-signal-trial) for advances, routine updates, proposals and negative results.

See [scoring safeguards](docs/intelligence.md#scoring-safeguards) for the supported comparisons, source checks and manual scoring trial.

The agent [checks evidence for all twelve indicators](docs/intelligence.md#evidence-checks-in-report-version-8) and [replays scored decisions](docs/intelligence.md#offline-score-checks) before saving them.

The [real abstract replay](docs/intelligence.md#real-abstract-replay) checks whether the agent distinguishes reproducing an implementation from reproducing a reported outcome.

Run the [second abstract sample](docs/intelligence.md#second-abstract-sample) and [full synthetic scoring trial](docs/intelligence.md#full-synthetic-scoring-trial) to check replication decisions and citation relevance.

The [scalability check](docs/intelligence.md#scale-and-scalability) distinguishes deployment size from observed changes in performance as load or resources change.

### Inspect local assessment progress

Run `python -m backend.intelligence.status` with the project environment active. It reads the latest decision for each candidate without running inference or calling public sources. See [coverage and rechecks](docs/intelligence.md#coverage-and-rechecks) for how to interpret the counts and reassess existing signals.

[Paper identity and search history](docs/intelligence.md#paper-identity-and-search-history) explains how the agent finds named benchmarks and avoids attributing older work to a new paper.

[Grouped arXiv lookups](docs/intelligence.md#grouped-arxiv-lookups) let the agent retrieve several abstracts together while checking each paper independently.
