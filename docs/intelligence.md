# How the Tech Discovery Agent works

The local agent turns public metadata into research leads and tries to verify them before any decision is eligible for a dashboard. Nothing is published to the internet by a decision.

```mermaid
flowchart TD
  M[Manual scan] --> S[arXiv, GitHub, Hacker News, Crossref]
  T[Future six-hour schedule] -.-> S
  S --> N[Validate and deduplicate]
  N --> DB[(PostgreSQL)]
  DB --> G[Manual LangGraph batch]
  G --> P[Retrieve primary evidence]
  P --> V{Source and date checks}
  V -->|Eligible| AI[Local Qwen3 analysis]
  V -->|Missing| R[Review]
  V -->|Stale or routine| X[Reject]
  AI --> C[Check quotes and search for replication]
  C -->|Missing or conflicting| R
  C -->|Independent study found| B[Compare alternatives and score evidence]
  B -->|Incomplete| R
  B -->|Below threshold| X
  B -->|Passes checks and threshold| A[Eligible for dashboard]
  A --> H[(Assessment history)]
  R --> H
  X --> H
  H -.-> F[Future FastAPI report endpoints]
  F -.-> D[Future React intelligence dashboard]
```

## Local trial

Use the project virtual environment and an initialized development database with schema versions 1 and 2. On a new installation, after approval, apply migration 003 once with the same psql command as migration 002 in discovery.md, substituting migrations/003.sql. Confirm schema_versions contains 3. The app can insert and read assessments but cannot rewrite them.

The tested Linux x86-64 runtime is [llama.cpp b13689](https://github.com/ggml-org/llama.cpp/releases/tag/b13689) with the Ubuntu CPU archive SHA-256 f84fd92b0566fde76df8951272fa713927506731fb66cfcd00d5c975467a668f. Extract the verified archive under TDA_RUNTIME_DIR. Place [Unsloth Qwen3 1.7B Q4_K_M](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF) there as model.gguf. The launch script verifies the weights. These artifacts stay outside Git.

From the repository root start `sh scripts/local-model.sh` on an isolated development computer. The default runtime directory is ../work/local. The trial server binds only to 127.0.0.1 and has no authentication. Keep it off when idle. Never forward its port. After its health check succeeds, run `.venv/bin/python -m backend.intelligence.runner --limit 1` in a second shell. A separate Ollama adapter is fixture-tested only. Neither adapter falls back to paid inference.

## What each run can establish

Each batch takes one to five candidates. It shares a database lock with the discovery process. The host chooses a primary lookup using validated source identifiers. An arXiv record can supply a summary. A matching DOI alone only establishes bibliographic metadata. Hacker News links are never fetched directly. Research currently supports a narrow set of papers and release records. The search for independent replication uses a distinctive term or a normalized title and up to eight matching arXiv records. Matching terms and distinct author names cannot prove independence.

The model supplies structured findings, comparisons and hypotheses. A second model call is permitted only with a qualifying study. The host validates quoted passages and four indicators per axis, each rated 0–4. Multiplying the sum on each axis by 6.25 gives a score out of 100. The default gate is an unrounded mean of at least 75 with complete evidence. Missing evidence never becomes a zero or an automatic pass. Review cases are eligible for retry after 24 hours when a batch runs. Scores and confidence labels are experimental. Quote matching cannot prove that an interpretation is correct.

## Operating boundary

Scan and analysis are separate manual commands. No recurring task or external notification is enabled. The evidence lab is synthetic. The full dashboard, lifecycle tracking, historical quality evaluation and deployment remain future phases. GitHub contains source only. Docker volumes may disappear when a workspace is replaced. Durable private backups require a separate plan before relying on the agent across sessions.

## Trial outcome

After the development workspace changed, the published Phase 2 code was restored and Phase 3 reconstructed. A new database scan collected 363 leads. Two real papers produced structured Qwen3 findings and went to review. Follow-up searches yielded no qualifying independent replication. A separate synthetic scoring test returned all twelve indicators but failed the confirmation check. No real discovery passed the publication gate. The trial demonstrates execution only. The model and thresholds still need historical evaluation.
