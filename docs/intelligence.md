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
  F -.-> D[Local React dashboard]
```

## Local trial

Use the project virtual environment and an initialized development database with schema versions 1 and 2. On a new installation, after approval, apply migration 003 once with the same psql command as migration 002 in discovery.md, substituting migrations/003.sql. Confirm schema_versions contains 3. The app can insert and read assessments but cannot rewrite them.

The tested Linux x86-64 runtime is [llama.cpp b13689](https://github.com/ggml-org/llama.cpp/releases/tag/b13689) with the Ubuntu CPU archive SHA-256 f84fd92b0566fde76df8951272fa713927506731fb66cfcd00d5c975467a668f. Extract the verified archive under TDA_RUNTIME_DIR. Place [Unsloth Qwen3 1.7B Q4_K_M](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF) there as model.gguf. The launch script verifies the weights. These artifacts stay outside Git.

From the repository root start `sh scripts/local-model.sh` on an isolated development computer. The default runtime directory is ../work/local. The trial server binds only to 127.0.0.1 and has no authentication. Keep it off when idle. Never forward its port. After its health check succeeds, run `.venv/bin/python -m backend.intelligence.runner --limit 1` in a second shell. A separate Ollama adapter is fixture-tested only. Neither adapter falls back to paid inference.

## What each run can establish

Each batch takes one to five candidates. It shares a database lock with the discovery process. The host chooses a primary lookup using validated source identifiers. An arXiv record can supply a summary. A matching DOI alone only establishes bibliographic metadata. Hacker News links are never fetched directly. Research currently supports a narrow set of papers and release records. The search for independent replication uses a distinctive term or a normalized title with up to eight arXiv records per query and at most two queries. Matching terms and distinct author names cannot prove independence.

For Crossref, the agent checks the DOI, canonical URL, normalized title and publication date. For eligible titles it looks up a short title phrase on arXiv and considers up to five records. It needs a unique usable versioned paper with matching DOI and normalized title, an abstract and authors. When Crossref supplies comparable author names, at least one must overlap. Future versions are excluded. The agent does not follow publisher links or use the Crossref abstract. The arXiv copy is primary evidence for the same work. It cannot establish independent replication. A matching paper can still fail the normal evidence checks.

Older metadata-only Crossref reviews without a lookup record are eligible for a fresh lookup in a regular batch after the upgrade. A missed match stays under review. If a previously matched paper disappears, the agent defers the update to preserve the earlier analysis.

The model supplies structured findings, comparisons and hypotheses. A second model call is permitted only with a qualifying study. The host validates quoted passages and four indicators per axis, each rated 0–4. Multiplying the sum on each axis by 6.25 gives a score out of 100. The default gate is an unrounded mean of at least 75 with complete evidence. Missing evidence never becomes a zero or an automatic pass. Review cases are eligible for retry after 24 hours when a batch runs. Scores and confidence labels are experimental. Quote matching cannot prove that an interpretation is correct.

## Operating boundary

Scan and analysis are separate manual commands. No recurring task or external notification is enabled. The evidence lab is synthetic. The [Phase 4 dashboard](dashboard.md) reads stored results. See [memory and history](memory.md) and the [Phase 6 evaluation](evaluation.md) for subsequent checks. Deployment remains future work. GitHub contains source only. Docker volumes may disappear when a workspace is replaced. Durable private backups require a separate plan before relying on the agent across sessions.

## Trial outcome

After the development workspace changed, the published Phase 2 code was restored and Phase 3 reconstructed. A new database scan collected 363 leads. Two real papers produced structured Qwen3 findings and went to review. Follow-up searches yielded no qualifying independent replication. A separate synthetic scoring test returned all twelve indicators but failed the confirmation check. No real discovery passed the publication gate. The trial demonstrates execution only. The model and thresholds still need historical evaluation.

## Replication checks and historical trial

The first follow-up query combines up to three distinctive terms or title variants. A study must name the subject of replication in a direct claim. A nearby mention of a device used as a measurement tool does not qualify. The scoring gate requires the complete confirming sentence as evidence for replication. A later explicit contradiction in the same abstract takes priority. This conservative English matcher will miss paraphrases and cannot guarantee an accurate interpretation.

For the local trial, the inputs were the version-one arXiv records [Attention Is All You Need](https://arxiv.org/abs/1706.03762v1) and [Language Models are Few-Shot Learners](https://arxiv.org/abs/2005.14165v1). The host used each record's timestamp as the cutoff. Only that paper's original metadata and abstract were provided. No independent evidence was included, so both cases should be held for review even when the model recognizes novelty.

With the local server running, use `PYTHONPATH=. .venv/bin/python tests/historical_smoke.py ../work` against the local versioned JSON records. These are private test inputs excluded from Git. To prepare them on another host, retrieve the two exact version IDs together via the arXiv Atom API subject to its rate limit, parse with `backend.intelligence.research.papers` and save each document's `model_dump_json()` as its ID plus .json. The smoke test checks title, date and version URL. Prior model training can include later events. This experiment checks source extraction and withholding, not predictive quality or recall.

In the initial two-paper trial one summary passed the quotation check. After constraining support to source sentences or an unknown response, both passed. Both went to review for missing independent evidence. No historical record was inserted into the live database.

## Emerging signals and reassessment

A signal is an **unverified** review item. It requires an eligible primary source, an exact supporting passage, a proposed advance or new development, and an explanation, mechanism and change. A missing qualifying independent study is the only review reason eligible for this label. Contradictions, metadata-only leads and failed checks stay out of both public-facing lists. The label is a research priority, not an endorsement or significance score.

The existing assessment JSON holds the label. No schema change is needed. Earlier unlabelled reviews remain internal until reassessed. Only the latest assessment per candidate is shown. A signal can later be verified, rejected or returned to ordinary review. Each manual batch interleaves due signals with other candidates, starting with the oldest due signal. A review becomes eligible after 24 hours or earlier if a new observation arrives in a completed scan. An emerging signal from an earlier report version can be reassessed immediately. This eligibility does not start a background job. Unchanged primary documents can reuse a current-version finding with the same provider while the agent searches again. An unavailable source or model does not overwrite the last valid assessment.

Local read-only endpoints support pagination with an exclusive candidate ID cursor.

- GET /api/intelligence/emerging?after=0&limit=20 returns signal findings and evidence with verified false and null scores.
- GET /api/intelligence/verified?after=0&limit=20 returns only qualifying publications. Score explanations include each indicator's contribution, strongest and weakest indicators, threshold margin and whether reducing a single rating by one would cross the threshold.
- GET /api/discovery/status includes counts for pending, emerging, review, verified and rejected candidates. The unverified total combines the first three groups.

Run `PYTHONPATH=. .venv/bin/python tests/signals_smoke.py` on a development database containing unassessed observations to test cooldown, promotion and withdrawal inside a rollback-only transaction.

The expanded local trial also used [BERT](https://arxiv.org/abs/1810.04805v1) and [ResNet](https://arxiv.org/abs/1512.03385v1). Qwen3 classified all four first-version papers as advances. All four were emerging signals and none passed verification. The test deliberately withholds corroboration. It cannot measure precision, recall or how well the agent predicts adoption. The frozen paper dates constrain inputs but the model may have encountered later material during training.

## Software research and evidence quality

The manual runner accepts an optional source filter, for example `python -m backend.intelligence.runner --provider llama --source github --limit 1`. Without a filter, the queue interleaves sources and skips sources with active cooldowns. Within each round it favors research papers, direct paper links and releases, then less recently processed sources at equal priority. Selected financial and political title terms lower priority without rejecting the candidate. A due emerging signal still receives priority. These are batch selection rules, not timers.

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

The agent excludes the original paper across versions and screens each other version once. The internal assessment records search count, distinct versions screened and named claims, including conflicts. A cooldown or search error defers the assessment. A conflict at or before the cutoff prevents scoring. The agent first prefers a pair that includes a measured comparison, then one covering more of the ten required topics. A direct measurement in the independent study breaks remaining ties before search order. Only one study enters the model comparison, and publication still requires the existing evidence and score checks.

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

The agent checks whether the available passages cover the required topics before spending a second model call. For example, an SDK can indicate developer access, and a reported migration can inform switching ease. If either topic is missing from both documents, the agent records the gap and holds the candidate for review. If the model later selects an unrelated passage for either topic, the score is withheld. The internal report can include `evidence_gaps` with missing or off-topic indicator names.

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

## Scale and scalability

Scale describes the size of a deployment or test. Scalability describes what happened to a metric as resources or workload changed. A statement about processing a million orders at one site can establish volume. The agent needs a separate observation such as throughput doubling when the number of workers doubles to assess scalability.

The agent checks for scaling evidence when selecting an independent study, before calling the scoring model, when building the list of citation choices, and when validating the returned assessment. A missing observation leaves the case in review. A plateau can be relevant evidence of a limitation. The matcher identifies the topic and leaves the strength of the rating to the model. It cannot prove that a change caused the reported result.

A manual check of five public abstracts included three explicit relationships between performance and load or resources. The matcher found the statements about [replicas](https://arxiv.org/abs/1312.0742v1), [system load](https://arxiv.org/abs/2004.05046v1) and [cache nodes](https://arxiv.org/abs/0808.3546v1). It withheld [a throughput claim without an explicit changing input](https://arxiv.org/abs/2409.01749v1) and [a statement about communication overhead and sequence length](https://arxiv.org/abs/2511.09741v1). These examples informed the English patterns. Other metric names, units and statements split across sentences can still be missed. No paper received a score in this check.

With the scalability filter enabled, the full synthetic Qwen3 replay selected the assigned evidence for all twelve indicators. It scored opportunity at 50, impact at 56.25 and future potential at 50. The mean of 52.08 was below 75, so the agent rejected the fictional case. This checks citation selection and threshold handling on one example. It does not validate the numerical ratings on real technologies.

## Coverage and rechecks

Run `python -m backend.intelligence.status` to inspect the local database in a read-only transaction. Each candidate contributes to one latest state. Assessed includes ordinary reviews, emerging signals, rejected items and verified discoveries. An old review with no classification counts as an ordinary review. The reason counts combine both kinds of review. Research and comparison count entries into those graph steps, including rechecks that reuse an earlier finding. A comparison can stop before a score is calculated. Scored includes below-threshold results as well as approved results. No document text or credentials appear in the output.

To recheck eligible signals with the local model running, use `python -m backend.intelligence.runner --source arxiv --limit 2 --signals-only`. This excludes new candidates and ordinary reviews. The queue respects provider cooldowns. An earlier report version makes an emerging signal eligible without waiting the usual 24 hours. Reassessment appends a record. The previous result remains visible until a new decision succeeds. The API retry timestamp describes eligibility and cannot guarantee source availability.

For arXiv papers the agent prefers sentences describing an introduced method, a dataset or a measured outcome. A background-only quote or a placeholder change such as “new” is insufficient for the emerging list. English wording rules can miss valid contributions and cannot verify the model's interpretation. Other checks, including independent replication, still apply to scoring.

An arXiv assessment can need the primary record and two searches. The runner checks for three remaining paper requests before starting a candidate, or two when its primary feed is already available in the batch. If there are fewer, the candidate stays queued and no model call is spent on it. This can leave unused requests when a short search would have sufficed. Retries also consume the request budget and can still defer a partially completed assessment.

If the proposed baseline matches the subject at the start of the paper title, comparison stops before scoring. For emerging results the API shows that baseline as unknown and adds a comparison warning. The original extraction remains in the assessment history for auditing. This check only recognizes exact matches after normalizing case and whitespace.

## Paper identity and search history

The agent first looks for a distinctive title label, preserving model versions and suffixes. A label before a colon takes precedence over subtitle terms. Ordinary hyphenated title case such as “Natural-Language” does not qualify on its own.

When an arXiv title lacks a distinctive label, the agent also checks the primary abstract for one explicit mixed-case name in an introduction such as “We introduce ExampleBench, a benchmark”. Multiple different names, arbitrary mentions and model-generated suggestions cannot supply this search term. The search still uses the fixed arXiv endpoint and at most two queries.

For an abstract-only name, a later study must explicitly reference the original arXiv identifier or its full title of at least 32 characters. A conflicting version of the same identifier prevents the name from qualifying. The study must also make a direct statement about replication. An older paper sharing that name cannot corroborate or contradict the newer paper on this basis. The date check uses the returned version's update date. This conservative rule can miss valid citations in a bibliography outside the abstract.

The report API exposes the stored `replication_search` summary when available. It includes the search count, distinct versions screened after excluding the original, and named claims. `introduced_name` records an abstract-derived term. `predating_primary` counts older versions when present. A zero claim count describes only these queries. Earlier reports without a search summary return null.

The fifth report version separates the extraction version from the search rules. Fourth-version findings can be reused when the provider and primary document hash match. Rechecks still repeat the external searches. A changed document or incompatible extraction version requires a fresh model call.

In a manual recheck, [ReasonBench](https://arxiv.org/abs/2612.37882v1) yielded seven other versions, all older than the primary. [MathStack-DE](https://arxiv.org/abs/2612.37875v1) returned only the primary after the generic subtitle term was removed. Neither received a verified score.

## Grouped arXiv lookups

With the local model running, use `python -m backend.intelligence.runner --source arxiv --limit 5`. The limit is the maximum number of candidates to consider. The runner can retrieve up to five distinct arXiv records in one request. It keeps that response in memory until the batch ends. Each candidate gets only its matching abstract and its own independent evidence searches.

The agent matches by identifier and normalized title even if the service changes the order. Missing, duplicate or mismatched arXiv records defer the affected assessment. If the queue requests different versions of the same paper, the runner uses separate requests for that batch. It never combines searches, raises the six-attempt limit or bypasses a cooldown. A deferred candidate remains eligible for a later manual batch.

For five queued papers with one short search each and no retries, the offline test completes four assessments in five requests. It leaves the last request unused because a fifth assessment might need two searches. The same budget previously allowed two assessments with separate primary requests and the same reservation rule. Crowded searches can reduce the number completed.

## Direct citations in replication searches

Report version 6 includes the numeric arXiv identifier as an alternative abstract search term in the existing queries. This helps find papers that omit the product name. The number alone cannot establish a match. A statement such as “We replicated the main results of arXiv:2501.10001” can proceed to comparison. A passing citation or a claim about rebuilding code cannot. The same checks apply when selecting passages for the model and validating its answer.

The matcher accepts an unversioned citation or the requested version. An explicit different version of the same paper blocks confirmation even when a project name matches. A reported failure for the requested version still counts as conflicting evidence. The search covers abstracts only and can miss references that appear solely in the paper's bibliography.

## Research plans for emerging signals

Starting with report version 7, the agent records a `research_plan` when it cannot find an eligible independent study. The emerging API returns null for older reports without a plan. The plan does not schedule work or award points.

- `needed` lists independent replication and any unresolved requirements for a distinct baseline or a quantified gain. These are prerequisites for comparison. Meeting them alone does not guarantee a score.
- `baseline_issue` explains a missing, unspecified or self-referential comparator. The API displays an invalid baseline as `unknown` while retaining the original extraction internally. A result for a different release cannot supply the missing baseline.
- `missing_primary_topics` lists topics for which the agent cannot find a selectable sentence in the primary source. The study can supply these details. A keyword match does not prove the claim.

The agent prefers pairs that include a quantified comparison, then those covering more required topics, including customer need and reachable users. Conflict checks still run first. Ranking does not use a model's proposed rating.

### Offline score checks

Use `backend.intelligence.runner.replay_score(saved, docs, cutoff)` with a scored assessment, the exact primary and study in citation order, and the original assessment time. It checks metadata and abstract hashes before rerunning the current decision rules with the recorded judgments and threshold. It makes no network or model calls. A mismatch raises `ValueError`. This checks consistency under the current rules. It cannot recover missing abstracts or independently validate model judgments.

The batch now checks every scored result, including below-threshold rejections, before inserting it. It serializes the report, reuses the two in-memory documents, and replays the graph with the recorded model outputs. A mismatch defers the assessment, leaving earlier decisions unchanged. Successful scored reports include `score_cutoff` and `score_replayed`. The exact cutoff is excluded from the daily deduplication key.

To check against the original source files, run `python -m backend.intelligence.replay ASSESSMENT_ID PRIMARY.json STUDY.json` using the assessment row ID and exact normalized Document JSON files. For software comparisons the primary must contain the same release delta the model received. The command reads PostgreSQL in a read-only transaction. It requires a recorded cutoff and does not download missing material. The agent does not automatically archive full documents. This check reproduces the decision for the selected evidence pair. It cannot establish that the original search found every relevant study.

For the stored-citation check, use `python -m backend.intelligence.replay ASSESSMENT_ID` without source files. The local API exposes `assessment_id` separately from the candidate ID. This check recomputes the three axes, overall score, threshold decision and explanation from recorded judgments. It checks a checksum of the cited inputs against the one recorded after the full replay. It cannot recover a source document, validate a model interpretation or detect deliberate replacement of both data and checksum.

The verified list and status report check scored publication records before counting them as verified. Reports without a successful replay and matching checksum are withheld, including legacy reports. A later invalid decision cannot bring an older one back into view.

Run `PYTHONPATH=. python tests/score_replay_smoke.py` after ingestion to check both sides of the threshold with synthetic records inside a rolled-back transaction.


## Evidence checks in report version 8

Ten indicators have topic filters. The other two have separate checks for a quantified gain over the baseline and a direct replication claim. When choosing a study, the agent checks which primary evidence gaps the study can fill. If the selected pair still lacks a required topic, the agent holds the case for review before requesting a rating.

The model’s output schema limits each filtered indicator and replication to eligible sentence IDs or an unknown response. It can select an eligible sentence or mark the evidence unknown. The agent checks every citation again before scoring. Each excerpt must equal a full sentence available to the model. A substring that leaves out a qualification cannot pass. Evidence outside the 16 to 600 character range cannot fill a gap.

| Indicator | Example of relevant evidence | Insufficient by itself |
| --- | --- | --- |
| Products | A platform integrates the device | A proposed integration |
| Scale | A field trial processed 20 million orders | Potential market size |
| Feasibility | A prototype ran on standard hardware | A plan to build one |
| Adoption | Customers paid for subscriptions | Customers requested a demo |
| Readiness | The release includes an uptime guarantee | Regulatory approval is pending |

The filters look for English phrases and exclude some speculative or negative statements. They can miss valid evidence, including negative outcomes, or match a statement about the wrong subject. Missing information remains unknown. A matching sentence does not establish that the model assigned an appropriate rating.

In the version 8 synthetic ParcelFlow trial, an expanded prompt missed scalability and selected a resource demand passage for customer need. After tightening that filter, adding a duplicate passage map to the model input led to five missing citations. Both runs went to review without a score. Retaining the shorter prompt and enforcing the new filters in the output schema produced twelve matching citations and a reproducible 52.08 overall score, below 75. This is a single development example used in tuning, so it cannot measure general accuracy.
