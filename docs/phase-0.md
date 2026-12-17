# Phase 0 proposal • Tech Discovery Agent

## Operating boundary

Use an existing machine only within its already covered compute, power, network and disk allowance. No cloud inference, payment methods, trials, metered services or automatic upgrades. Stop if a component requires extra spending. Local execution needs a powered, connected host. The development workspace has no demonstrated uptime or durability guarantee.

Linux x86-64, two CPU equivalents and 8 GiB RAM under cgroups, about 7.5 GiB free disk. Python 3.12, FastAPI, Node 24, npm 11, Docker Engine 29, Git and gh available. No Ollama or psql on PATH or visible NVIDIA device. No initialized working repository. Test resource use before retaining images or model weights.

## Proposed boundaries and workflow

Serve the React, TypeScript and Vite build from FastAPI on loopback. A separate single APScheduler worker uses a PostgreSQL advisory lock for manual and scheduled runs. Start with a proposed six-hour interval, coalesce missed runs on startup and display gaps. Docker Compose isolates PostgreSQL with pgvector and the local Ollama service. No database or inference port exposed externally. LangGraph coordinates bounded steps with persisted checkpoints. Prefer one local quantized model, initially Qwen3 1.7B subject to a quality and memory trial. Use text matching first and evaluate a separately licensed local embedding model before activating vector similarity.

1. Collect incrementally by source cursor, ETag and time overlap. Validate dates, IDs, links and content types. Persist cursor advancement with successful ingestion. Cap responses, use two retries with jitter and honor Retry-After and lower live limits. Pause on exhausted quotas or repeated failures.
2. Normalize identifiers, canonical URLs and hashes. Compare similar titles and vectors before merging. Link a new milestone to its parent. Retain separate release, announcement, publication, first observation and retrieval timestamps.
3. Verify original authorship, version, dates and claims. Trace syndication to one origin. Require primary evidence and independent support for material performance claims. Seek at most two follow-up lookups per candidate per run. Quarantine conflicts, missing event dates or unsupported claims. Record rejection reasons and revisit on new evidence.
4. Research mechanisms, creators, applications, development stage and barriers. Compare against a named baseline using comparable measurements. Label missing comparisons and speculative business uses. Cache by input hash, prompt and model version. Allow one structured analysis and one repair per shortlisted candidate, initially five candidates per run. Defer overflow.
5. Score each axis using four equally weighted indicators rated 0–4 with cited justification. Opportunity covers user need, reachable users, viable products and developer access. Impact covers measured gain, problem scale, replication and switching costs reversed. Future potential covers feasibility, scalability, adoption evidence and barrier readiness. Anchors range from 0 for evidence against to 4 for strong replicated support. Unknown is missing, never zero. Multiply each axis mean by 25. Overall is the unrounded mean of the axes. Proposed publication gate is 75 or higher, complete evidence, high verification confidence and meaningful novelty. Confidence measures evidence quality separately. Publish only passing reports. No publication quota.
6. Track research, prototype, beta, open-source release and commercial availability as dated events that may coexist. Reassess material changes or corrections. Preserve prior reports and visibly retract invalidated claims.

## Persistence and API

Sources and cursors feed scan runs, attempts and immutable evidence records with hashes, provenance and license flags. Technologies have aliases, milestones, claims linked many-to-many to evidence, comparisons, versioned assessments and publication history. Separate review queues from published views. Unique source IDs and milestone fingerprints protect replay. Store bookmarks, settings and run budgets separately. Back up locally and test restoration.

Proposed read endpoints include /api/discoveries, /api/discoveries/{id}, /api/status and /api/history. Authenticated writes enqueue scans and change bookmarks. Validate pagination, category, date, impact and search filters. Show today in the selected timezone, prior days, high impact, saved items, last success, partial failures and next run. Detail views include all dates, stage, creators, simple explanation, novelty, applications, risks, alternatives, citations and score reasons.

## Source and cost checks

Sample reads succeeded for arXiv cs.AI RSS, Crossref works, FastAPI GitHub latest release and Hacker News newstories. These checks establish reachability only. Recheck terms before activation.

- [arXiv](https://info.arxiv.org/help/api/tou.html) allows CC0 descriptive metadata. One connection, at least three seconds between legacy requests across machines. Respect paper-specific rights.
- [Crossref](https://www.crossref.org/documentation/retrieve-metadata/) supplies factual metadata. Exclude copyrighted abstracts without permission. Public sample headers reported one request per second and one concurrent request. Use at most one every two seconds and obey stricter headers.
- [GitHub](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) documents 60 anonymous requests per IP per hour. Limit to 30 and respect shared limits. Store factual milestones and links only.
- [Hacker News](https://github.com/HackerNews/API) states no current rate limit. Cap at 30 reads per scan. Leads only, no copied comments.
- [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE) uses MIT and [Qwen3 1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) declares Apache 2.0. Disable cloud features. Review all pinned licenses and image provenance before installation.
- [Supabase](https://supabase.com/pricing) Free lists two active projects, 500 MB database per project, 5 GB egress and inactivity pauses after a week. Avoid for now. [Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) standard public runners are free. Keep CI local until repository privacy, billing safeguards and approval are resolved. No hosted runtime selected.

## Security and acceptance

Treat retrieved text as data. No model access to commands, credentials or arbitrary URLs. Restrict outbound hosts, revalidate redirects and resolved addresses, block private targets, sanitize renderings, validate schemas and require citations to stored evidence. Use least privilege, redacted logs, secure cookies, origin and CSRF checks, and explicit authentication before network access.

Each phase requires separate approval, relevant tests, fixes, documentation, changed-file summary and a proposed commit. Commit and push only after approval and verify remote revision. No implicit approval for installations, migrations, accounts, credentials, schedules or deployment.

1. Foundation passes build, type checks, health and isolation tests.
2. Discovery replays fixtures without duplicates and recovers from throttling and partial outages with scheduling disabled.
3. Intelligence rejects unsupported reports and reproduces scores from cited evidence.
4. Dashboard passes mobile and desktop flows including filters, bookmarks, refresh and failure status.
5. Memory survives restart, restores backups and distinguishes milestones from duplicates.
6. Evaluate timestamp-frozen cases including breakthroughs, minor releases, misleading claims and duplicates. Exclude later evidence and audit model hindsight. Report confusion counts, false positives, missed cases, duplicate rate, verification accuracy, latency, memory and disk. Require zero fabricated citations or unsupported publications on the test set. Test injection, SSRF and access controls.
7. After approval verify zero-cost host, trusted HTTPS on target devices, authenticated access, scheduled run, recovery and rollback. Leave unresolved requirements open if unavailable.
