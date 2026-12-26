# Phase 4 dashboard

The dashboard runs on the existing local FastAPI service. Build the frontend and start the service using the [local setup](../README.md#local-setup). It reads the existing PostgreSQL schema through version 003. No additional migration, model download or scheduled job is needed.

## Using the dashboard

- **Discover** shows the latest available emerging and verified reports. The overview counts include the entire assessment queue. Emerging signals have no score. Open a card to see the agent's analysis, a quotation, authors, evidence dates and links, plus either remaining verification needs or the score breakdown.
- **Assessment history** in a report shows prior decisions, stages and related releases. [Agent memory](memory.md) explains recall and the limits of version matching.
- **Filters** combine text search, category, local discovery date, and an optional minimum impact of 75. The impact filter applies to verified reports only. The initial order is newest discovery first. The date picker uses the browser's timezone. Source publication, first discovery and assessment dates can differ.
- **Saved** uses the browser's local storage for candidate IDs. Saved items are specific to this browser and origin. Clearing site data removes bookmarks. The list displays only currently visible reports and follows the latest assessment. It does not preserve withdrawn findings. A warning appears if browser storage cannot save changes.
- **Activity** shows source results for the most recent scan, the most recent successful scan and the assessment queue. Scans run manually by default. When the [worker](operations.md) is active, this page shows its latest state, planned scan and batch counts. Refresh reads stored data. It never starts a scan, calls a model or publishes a report.
- **Evidence lab** is the flask icon or the `#lab` route. It uses synthetic scenarios and works without a populated database.

The UI follows API cursors in batches of 100 and renders 12 cards at a time. It checks the status counts against both lists before replacing the feed. If a refresh fails, the previous results stay visible with an explicit warning. Retry to check for changes. The separate API requests can observe different points in time during an active assessment.

## Checks

Run `npm test` and `npm run build` in `frontend`. With the built service at `http://127.0.0.1:8011`, use the existing Playwright environment and system Chromium from the repository root.

```sh
python3 tests/dashboard_smoke.py
python3 tests/browser_smoke.py
```

The dashboard test uses intercepted synthetic responses, including a verified case, a failed source, and a failed refresh followed by recovery. It covers bookmarks across reloads, filters, opening and closing details, scores and source navigation at 390 and 1280 pixels. The lab test checks all three simulation paths at the same widths.

A separate local check showed five emerging signals and zero verified discoveries from PostgreSQL. The live feed fit nine viewport widths between 320 and 1280 pixels. The verified score display was tested with synthetic data only.

Proposed commit — `feat: add responsive discovery feed, evidence details, bookmarks and scan status`

## Browse the full queue

Open **Technologies** or click a count in the header. The catalog includes unassessed leads, ordinary reviews, rejections, emerging signals and verified reports. **Processed** includes all four completed decision categories. Click an entry to see source links, event dates, decision reason, model call count when recorded and assessment history. A zero call count can mean an early metadata check or reuse of a previous finding. The Activity page links directly to the pending, review and rejection lists. A candidate can appear in several source filters without counting twice in the overall total.

Use **All methods** to filter the latest decisions. **Screening only** means the agent made a decision without model inference. **Local AI called** counts at least one model call, even if the evidence was insufficient. **Reused analysis** means a saved finding was used without a fresh call. Some older records have an unknown method. **Activity** shows totals for each method.

An ordinary review can display a linked **Preliminary evidence** quote when the agent found a primary source but no independent replication. This is an unverified source excerpt. It carries no score and does not qualify for the discovery feed.

Search covers titles, categories, source names and stored reasons. The browser requests summaries in pages of 100 from `GET /api/candidates` when Technologies or Ideas opens. It shows the newest candidate IDs first in groups of 20. Each entry uses the latest assessment. An invalid publication audit goes to review. The API omits raw model output, prompts, source bodies and unpublished scores. Hacker News links open the discussion. Updates during loading can change counts across separate requests. Use Refresh after a batch finishes.

## Explore ideas with the local model

1. In **Technologies**, expand a candidate and click **Add to pair**. In **Ideas**, choose a second candidate. Suggestions use shared title words only. You can also select both entries directly in Ideas. Rejected entries and failed score audits are excluded.
2. With the local model running, use **Copy command** and paste into a second Ubuntu terminal. The command assumes the default checkout at `~/tech-discovery-agent`. If your installation is elsewhere, run the Python part from the project root. It takes two numeric candidate IDs. An active scan, assessment or backup can delay this step. If busy, retry after it finishes.
3. Click **Refresh** in Ideas. **Combinations** shows the proposed fit, uncertainty and a practical test. **Startup ideas** shows business hypotheses. **Future outlook** shows conditional scenarios, recorded adoption barriers and available verified future potential scores. A score is an assessment of the supplied evidence, not a probability.

Running the command sends two titles, categories, statuses and available emerging or verified summaries to the existing loopback model for one structured response. A title alone may be misleading. Treat proposals as speculation, especially when either candidate lacks a report. The model may find no clear fit. The agent never uses ideas as verification evidence. Loading or refreshing a page does not start inference or source collection.

The latest 25 pairs are saved in `secrets/ideas.json` outside Git and the PostgreSQL backup. Regenerating a pair replaces its previous idea. A new assessment of either candidate hides the old proposal until you regenerate it. The command keeps the database read-only. No schema changes or new dependencies are needed.

Run `python3 tests/catalog_smoke.py` against the built local service to exercise a synthetic queue, filtering, pair selection, idea display and error recovery at three screen widths.
