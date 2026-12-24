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
  C -->|Conflicting or insufficient| R
  C -->|Grounded advance awaiting replication| E[Unverified emerging signal]
  E --> H
  E -.->|Due in a later batch| G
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

## Replication checks and historical trial

The follow-up query combines up to three distinctive terms or title variants in one request. A study must name the subject of replication in a direct claim. A nearby mention of a device used as a measurement tool does not qualify. The scoring gate requires a complete confirming sentence and a replication excerpt inside it. A later explicit contradiction in the same abstract takes priority. This conservative English matcher will miss paraphrases and cannot guarantee an accurate interpretation.

For the local trial, the inputs were the version-one arXiv records [Attention Is All You Need](https://arxiv.org/abs/1706.03762v1) and [Language Models are Few-Shot Learners](https://arxiv.org/abs/2005.14165v1). The host used each record's timestamp as the cutoff. Only that paper's original metadata and abstract were provided. No independent evidence was included, so both cases should be held for review even when the model recognizes novelty.

With the local server running, use `PYTHONPATH=. .venv/bin/python tests/historical_smoke.py ../work` against the local versioned JSON records. These are private test inputs excluded from Git. To prepare them on another host, retrieve the two exact version IDs together via the arXiv Atom API subject to its rate limit, parse with `backend.intelligence.research.papers` and save each document's `model_dump_json()` as its ID plus .json. The smoke test checks title, date and version URL. Prior model training can include later events. This experiment checks source extraction and withholding, not predictive quality or recall.

In the initial two-paper trial one summary passed the quotation check. After constraining support to source sentences or an unknown response, both passed. Both went to review for missing independent evidence. No historical record was inserted into the live database.

## Emerging signals and reassessment

A signal is an **unverified** review item. It requires an eligible primary source, an exact supporting passage, a proposed advance or new development, and an explanation, mechanism and change. A missing qualifying independent study is the only review reason eligible for this label. Contradictions, metadata-only leads and failed checks stay out of both public-facing lists. The label is a research priority, not an endorsement or significance score.

The existing assessment JSON holds the label. No schema change is needed. Earlier unlabelled reviews remain internal until reassessed. Only the latest assessment per candidate is shown. A signal can later be verified, rejected or returned to ordinary review. Each manual batch interleaves due signals with other candidates, starting with the oldest due signal. A review becomes eligible after 24 hours or earlier if a new observation arrives in a completed scan. This eligibility does not start a background job. Unchanged primary documents can reuse their version-two finding with the same provider while the agent searches again. An unavailable source or model does not overwrite the last valid assessment.

Local read-only endpoints support pagination with an exclusive candidate ID cursor.

- GET /api/intelligence/emerging?after=0&limit=20 returns signal findings and evidence with verified false and null scores.
- GET /api/intelligence/verified?after=0&limit=20 returns only qualifying publications. Score explanations include each indicator's contribution, strongest and weakest indicators, threshold margin and whether reducing a single rating by one would cross the threshold.
- GET /api/discovery/status includes counts for pending, emerging, review, verified and rejected candidates. The unverified total combines the first three groups.

Run `PYTHONPATH=. .venv/bin/python tests/signals_smoke.py` on a development database containing unassessed observations to test cooldown, promotion and withdrawal inside a rollback-only transaction.

The expanded local trial also used [BERT](https://arxiv.org/abs/1810.04805v1) and [ResNet](https://arxiv.org/abs/1512.03385v1). Qwen3 classified all four first-version papers as advances. All four were emerging signals and none passed verification. The test deliberately withholds corroboration. It cannot measure precision, recall or how well the agent predicts adoption. The frozen paper dates constrain inputs but the model may have encountered later material during training.

## Software research and evidence quality

The manual runner accepts an optional source filter, for example `python -m backend.intelligence.runner --provider llama --source github --limit 1`. Without a filter, the queue interleaves sources, favors less recently assessed sources within each round and skips sources with active cooldowns. A due emerging signal still receives priority. These are batch selection rules, not timers.

For GitHub project leads the agent checks public metadata against the stored ID, name, owner, URL and creation timestamp. It excludes the owner's namespace and rejects redirects. Project creation alone cannot establish a product release. No repository files are retrieved or executed. Release research currently targets the approved Ollama release feed. It verifies the ID, tag, URL, publication date and stable status, screens maintenance notes and compares normalized lines with the closest earlier stable version found among up to 20 records. Repeated notes stay under review. A wording change is not technical corroboration. The earlier release is from the same publisher and does not count as an independent study.

Software signals require a quoted capability statement or quantified comparison. Short changelog fragments can still be genuine innovations, but stay under review without stronger evidence. Extraordinary claims and suspicious instructions are held before inference. The quantitative gate requires a named comparator, number, recognized unit and comparison wording before the second model call. Missing data leads to review. Each scoring axis needs at least two distinct excerpts. These conservative English heuristics may miss qualitative breakthroughs and do not establish causal validity or commercial demand.

### Validation limits

A live check matched project metadata and an official release. The previous-version comparison was tested with fixtures. A separate local model trial using the release snapshot omitted independent evidence. A sparse synthetic scoring exercise returned all twelve indicators but failed the replication check. Neither exercise changed live candidate decisions. Use `python -m pytest -q` for offline cases and `PYTHONPATH=. python tests/signals_smoke.py` to test source rotation and cooldowns inside a rolled-back database transaction.

### Release comparison validation

The agent normalizes both sides of a comparison, discards fenced commands, link destinations, attribution and contributor sections, and keeps one copy of each prose line. It compares against the closest older stable release in the sampled page. The same page is reused within a single batch. Line indices are zero-based positions in the normalized current release. If there is overlap, only unmatched lines are passed to the model. Entirely repeated notes stay in review. If all remaining changes match maintenance rules, the agent rejects the update without running inference.

A live sample of Ollama v0.40.25, v0.40.24 and v0.40.23 matched baselines v0.40.24, v0.40.23 and v0.40.22 respectively. Replaying the captured responses after normalization reduced the apparent repeated-line counts from 0, 2 and 6 to zero for all three. The remaining counts of 6, 9 and 10 describe distinct lines of prose. They do not measure the number of innovations. Wording changes can still disguise duplicates. The regression fixtures in tests/test_software.py cover these limits without requiring network access.

## Paper links and version checks

For Hacker News leads, the agent recognizes HTTPS arXiv abstract, PDF and HTML paths and the 10.48550/arXiv DOI form on doi.org. It sends only the extracted identifier to the arXiv API. It never follows the story link or downloads the PDF. A versioned request must return the specified version. An unversioned request can return the current version.

New observations retain the submitted link and share a duplicate key with the corresponding abstract URL for the same identifier. Existing records are unchanged. Separate title matching still applies. Another version of the same paper cannot count as independent replication.

For titles beginning with a recognizable versioned name such as Ollama v1.2.3, the search preserves the version. The matcher checks the subject of active and passive claims. It can miss paraphrases, multiword names and alternative version formats. When conflicting evidence stops an assessment, the internal report retains the source metadata and abstract hash for review.

In an offline trial, four simulated Hacker News PDF links pointed to the saved first versions of ResNet, the Transformer paper, BERT and GPT-3. The tool returned the saved metadata and abstracts in Atom format and an empty replication search. Local Qwen3 produced four emerging signals and zero verified decisions. This tests withholding scores when evidence is missing. It does not establish live search coverage or prediction accuracy.

Run `python -m pytest -q` for link and claim fixtures. With a populated development database, `PYTHONPATH=. python tests/replay_smoke.py` checks that a PDF link and its abstract share a candidate and rolls back the test records.
