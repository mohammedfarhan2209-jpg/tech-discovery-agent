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

Each batch takes one to five candidates. It shares a database lock with the discovery process. The host chooses a primary lookup using validated source identifiers. An arXiv record can supply a summary. A matching DOI alone only establishes bibliographic metadata. Hacker News links are never fetched directly. Research currently supports a narrow set of papers and release records. The search for independent replication uses a distinctive term or a normalized title with up to eight arXiv records per query and at most two queries. Matching terms and distinct author names cannot prove independence.

The model supplies structured findings, comparisons and hypotheses. A second model call is permitted only with a qualifying study. The host validates quoted passages and four indicators per axis, each rated 0–4. Multiplying the sum on each axis by 6.25 gives a score out of 100. The default gate is an unrounded mean of at least 75 with complete evidence. Missing evidence never becomes a zero or an automatic pass. Review cases are eligible for retry after 24 hours when a batch runs. Scores and confidence labels are experimental. Quote matching cannot prove that an interpretation is correct.

## Operating boundary

Scan and analysis are separate manual commands. No recurring task or external notification is enabled. The evidence lab is synthetic. The full dashboard, lifecycle tracking, historical quality evaluation and deployment remain future phases. GitHub contains source only. Docker volumes may disappear when a workspace is replaced. Durable private backups require a separate plan before relying on the agent across sessions.

## Trial outcome

After the development workspace changed, the published Phase 2 code was restored and Phase 3 reconstructed. A new database scan collected 363 leads. Two real papers produced structured Qwen3 findings and went to review. Follow-up searches yielded no qualifying independent replication. A separate synthetic scoring test returned all twelve indicators but failed the confirmation check. No real discovery passed the publication gate. The trial demonstrates execution only. The model and thresholds still need historical evaluation.

## Replication checks and historical trial

The first follow-up query combines up to three distinctive terms or title variants. A study must name the subject of replication in a direct claim. A nearby mention of a device used as a measurement tool does not qualify. The scoring gate requires a complete confirming sentence and a replication excerpt inside it. A later explicit contradiction in the same abstract takes priority. This conservative English matcher will miss paraphrases and cannot guarantee an accurate interpretation.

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

## Independent evidence search

When the first arXiv search returns eight entries, the agent runs one more search for the same subject with replication or reproduction verbs in the abstract. A full first page can hide a negative result, so the second search runs even after an apparent confirmation. Short pages need no further request. Both requests share the existing six-attempt batch budget with primary paper lookups and retries. A busy batch may defer later candidates.

The agent excludes the original paper across versions and screens each other version once. The internal assessment records search count, distinct versions screened and named claims, including conflicts. A cooldown or search error defers the assessment. A conflict at or before the cutoff prevents scoring. The agent first prefers a pair that includes a measured comparison, then one covering more of the required access and migration topics. A direct measurement in the independent study breaks remaining ties before search order. Only one study enters the model comparison, and publication still requires the existing evidence and score checks.

A live search using the BERT title screened 15 distinct versions across two queries. No direct claim passed the text matcher. This checks retrieval only. The search window, abstract excerpts and English wording rules can all miss relevant studies.

## Synthetic signal trial

With the local server running, use `PYTHONPATH=. python tests/signal_trial.py`. The trial passes six synthetic documents through the agent without independent evidence. It counts emerging signals against labels assigned before inference and fails if any case receives a score or verified status. It leaves the database untouched.

In the Qwen3 1.7B trial both simulated advances became emerging signals. Two routine updates, one proposal and one negative result stayed in ordinary review. None received scores. Six hand-written cases cannot estimate real-world precision or recall.

## Scoring safeguards

The comparison step checks the direction of a reported improvement against a named baseline. It accepts selected English forms such as “20% faster than OldChip” and “reduced latency by 5 ms compared to OldChip”. A slower result, a target, a different version or a model size increase cannot establish that gain. The measured gain quote must match a complete sentence in its cited source. This prevents a clipped quotation from hiding a negation. Unsupported wording leaves the assessment in review.

For the second model call, documents carry explicit source numbers. The model selects a matching independent passage for replication or marks it unknown. The host derives the confirmation text from that choice. The host still checks the returned confirmation, citations, replication strength and all twelve indicators before computing any score. These checks cannot establish whether every cited passage supports the model's interpretation.

A manual comparison check used the four saved first-version abstracts with manually selected baseline phrases. The matcher recognized BERT's reported improvement over human performance. It excluded the ResNet depth comparison against VGG nets and GPT-3's parameter count comparison. It missed the Transformer's BLEU comparison against “existing best results”. This is a test of comparison wording alone. None of these checks constitutes independent verification.

With the development environment and local model ready, run `PYTHONPATH=. python tests/score_trial.py`. The trial gives the model a synthetic primary report and one replication statement. Their combined evidence is insufficient to support all twelve indicators. The script reports citation errors and fails if a score is produced. It does not change candidate records.

In one local Qwen3 run before the source and prompt changes, the model used the original document for confirmation and 11 of 12 indicator excerpts failed the source check. On replay it selected the independent statement. Developer access and switching ease still had unsupported citations. The agent withheld scores in both runs. One synthetic pair cannot establish an accuracy rate.

## Evidence selection and missing information

For scoring, the host labels sentences from the primary document with P and those from the independent study with S. For example, P0 identifies the first sentence of the primary document. The model selects passage IDs and gives ratings and reasons. The host looks up the exact source and text from the current pair. It omits unknown selections and rejects invalid IDs. The stored evaluation still contains the original source number and excerpt. The IDs are local to one comparison.

The agent looks for explicit mentions of developer access and switching effort before spending a second model call. For example, an SDK can indicate developer access, and a reported migration can inform switching ease. If either topic is missing from both documents, the agent records the gap and holds the candidate for review. If the model later selects an unrelated passage for either topic, the score is withheld. The internal report can include `evidence_gaps` with missing or off-topic indicator names.

These English keyword checks can miss synonyms and cannot establish whether a claim is true, favorable or relevant to the candidate. Only sentences of 16 to 600 characters are available for selection. A correct source reference alone cannot validate a rating.

The manual scoring trial intentionally calls the model directly to test its citations on sparse evidence. The ordinary agent checks the same input before scoring and skips that call. The offline tests cover both the early stop and selection of a study that fills those gaps.

On the same synthetic pair, Qwen3 selected the independent replication passage and returned eight indicators with matching source text. Developer access, switching ease, feasibility and readiness were missing. The review decision was preserved. This result measures citation matching on a single example, not the accuracy of the eight judgments.

## Real abstract replay

The replication matcher now requires a named outcome such as results, findings, claims or performance in the same sentence as the replication action and subject. Rebuilding an implementation alone is insufficient. A leading model name ending in + or ++ retains the suffix in search and matching.

Run `PYTHONPATH=. python tests/replication_trial.py --live` with the project database available. The command requests four specific versions together through the ordinary arXiv client and updates its cooldown. It checks the abstract hashes and leaves assessment records untouched. For offline replay, pass `--folder ../work` instead with the parsed Document JSON for each version saved as `pair-<version>.json`.

| Abstract | Expected sentence match | Reason |
| --- | --- | --- |
| [TryOnGAN](https://arxiv.org/abs/2201.01703v1) | No | The authors describe reproducing an implementation. |
| [INP-Former](https://arxiv.org/abs/2611.01230v1) | Yes | The authors explicitly identify the central claims they reproduced. This does not establish that the results generalize. |
| [CheXNet](https://arxiv.org/abs/1912.03606v1) | Yes | The abstract names the reproduced results and also reports variability. |
| [PAG](https://arxiv.org/abs/2604.23396v1) | No | The model name and reported effectiveness results appear in separate sentences. This is a known limitation of the matcher. |

On this hand-selected development sample the previous rule matched one of four labels. The revised rule matched all four in both live and offline replay. The test supplies model names directly and checks sentence matching alone. It does not evaluate discovery recall, author independence, the evidence date window or the accuracy of final scores. These four examples informed the changes, so performance on unseen papers remains unknown.

## Second abstract sample

Run `PYTHONPATH=. python tests/replication_trial.py --live --additional` to report the four additional cases. For local replay, use `--folder ../work --additional` with files named `fresh-<version>.json`. A mismatch appears in the report. Missing or altered inputs stop the trial.

The sample uses manually supplied subject names and labels. The original matcher agreed with one of the four labels. After adding support for long, single-word names with an initial capital and explicit statements about incorrect claims, three labels matched. Both fixes used this sample, so the revised result is a development check.

| Paper | Expected | Observed |
| --- | --- | --- |
| [Chameleon](https://arxiv.org/abs/2409.18807v1) | Replication claim | Matched the named results |
| [UMBRELA](https://arxiv.org/abs/2507.09483v1) | Unconfirmed | Identified no direct result claim |
| [CriticalReview](https://arxiv.org/abs/1910.13058v1) | Conflict | Flagged incorrect claims |
| [LightGCN](https://arxiv.org/abs/2312.16183v1) | Replication claim | Missed the indirect reference to the original findings |

The matcher still requires a direct link between the named subject and the outcome. In the LightGCN abstract the name appears in a separate clause about robustness. Treating every nearby mention as confirmation would also admit unrelated comparisons.

## Full synthetic scoring trial

With the local model running, use `PYTHONPATH=. python tests/full_trial.py`. This exercises the graph from extraction through a simulated arXiv search, comparison and decision. Both documents and all business claims are fictional. The graph uses the same two-call budget and 75-point threshold as the normal assessment. No candidate records are written.

The trial assigns passages to all twelve indicators before inference and accepts either document's measured gain. It compares the choices to those assignments separately from checking quote accuracy. An unexpected score with a misplaced citation fails the trial. A deterministic test uses fixed ratings to confirm that a complete case at the threshold can pass.

In the first Qwen3 trial the agent calculated 54.17 and rejected the example. Ten of twelve citations matched their assigned indicators. The other two used the mechanism as evidence of customer need and a replication sample as evidence of distribution reach. The revised agent restricts those two selections to passages mentioning relevant topics and checks them again before scoring. The keyword rules can miss alternative wording and do not prove the size of a market.

On replay the model returned all twelve indicators, with eleven citations matching the assigned evidence. Both opportunity citations matched. Scalability still used a different passage. The model flagged conflict or uncertainty, so the graph held the case for review without a score. The separate citation audit identified the scalability mismatch. This trial does not validate the accuracy of real-world ratings.
