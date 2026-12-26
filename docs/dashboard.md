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
