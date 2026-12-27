# Phase 7 • Private access and scheduled discovery

**Local code tested. Deployment and recurring scans remain off.** No new account, dependency, database migration or hosted resource is required for these tests on the initialized project. The worker pauses below a 256 MiB reserve on the project disk. Check available space for PostgreSQL and its backups separately.

## Check the installation

Use a Linux environment, such as Linux under WSL, with the existing Python environment, built dashboard, local PostgreSQL database through migration 003 and one checkout shared by the worker and API. The worker uses Linux file locking. Run commands from the project root.

```sh
.venv/bin/python -m backend.worker
sh scripts/check-phase7.sh
```

The first command reports status without starting a worker. The second includes the Phase 6 checks, a simulated cycle, frontend tests, a build and an HTTPS browser check. The latter needs the existing system Python with Playwright, Chromium at `/usr/bin/chromium` and OpenSSL. It uses a fresh temporary key and certificate on a random loopback port. The Python client trusts just that test certificate and checks its IP address. Chromium accepts the test public key for this run only. No trust settings are installed on the device.

To exercise Qwen3, start the [local model](intelligence.md#local-trial) separately, use `sh scripts/check-phase7.sh --model` and stop the model after testing. The cycle exercises real ingestion, LangGraph and PostgreSQL with simulated time and source responses. It selects only the test candidate, reserves the batch, checks a restart and rolls back the records. Sequence counters may advance. It does not register a timer or scan the internet.

## Check the host before activation

With the existing local Compose database and model running, use the local Docker context from the project root.

```sh
.venv/bin/python -m backend.preflight
```

The command prints JSON and exits with code 1 if any check fails. It starts no services, runs no inference and makes no requests to discovery sources. A stopped model is expected to fail the health check. Use the list in `failed` to locate a problem.

| Check | What to verify |
| --- | --- |
| `project_space`, `postgres_space` | Allow at least 256 MiB free on each filesystem plus room for growth and backups. The two readings may refer to the same disk. An unknown reading fails the check. |
| `postgres_healthy_and_loopback` | Check Docker Compose access, the database health check and the single mapping from 127.0.0.1 port 55432 to PostgreSQL port 5432. |
| `database_access` | Confirm migrations 001 through 003 and the restricted application account. The API and worker also check required tables, selected columns, vector support, table permissions and sequence access. The worker stops before contacting sources on a failed check and retries in five minutes. |
| `dashboard_build` | Confirm the frontend build produced `frontend/dist/index.html`. |
| `local_model_health` | Confirm the local inference server answers its health endpoint on port 18081. The launch script checks the model file separately. |

The Docker checks run only in this command. The worker needs no Docker access. A passing result still requires separate verification of trusted HTTPS, device access, backup recovery, uptime and cost before deployment.

## Private HTTPS service

Use the separate `backend.private:create_app` factory for a single owner. The development server in the README has no sign-in. Keep it on loopback and stop it before network deployment. Never forward the development endpoint, model port or database port. Private access needs a single process with direct TLS. The example below is for an approved installation with a matching certificate, private key and DNS name already configured. The host name is illustrative. Bind only to the approved interface.

1. Set `TDA_ORIGIN` to the exact lowercase HTTPS origin. Omit the trailing slash and default port. Include a non-default port.
2. Supply a unique, randomly generated 32-byte key as 64 lowercase hexadecimal characters in `secrets/dashboard_token`. Use a regular file owned by the service user with mode 0600 inside the private secrets directory. Keep the key in a password manager. Never put it in a URL, frontend bundle, log, command argument or Git.
3. Set the certificate and key paths outside the repository. Keep the TLS key private. Use a certificate chain already trusted by the intended devices.

```sh
export TDA_ORIGIN=https://agent.example.org:8443
.venv/bin/uvicorn backend.private:create_app --factory --workers 1 \
  --host 127.0.0.1 --port 8443 --no-proxy-headers --no-access-log \
  --ssl-certfile "$CERT_CHAIN" --ssl-keyfile "$TLS_KEY"
```

A wrong host or plain HTTP request is refused. Sign-in and sign-out are same-origin form submissions. Other writes are refused. Only the login page and its styles are public. An opaque, host-only, Secure, HttpOnly, SameSite=Strict cookie identifies each session. A session lasts eight hours at most. The ninth session evicts the oldest. Signing out revokes the current session. Restarting the process revokes all sessions. To rotate a key, replace the file securely and restart. Ten failed attempts in a minute temporarily pause sign-in for the service. This single-owner design has no account recovery or multi-user separation. Browser bookmarks remain on the device after sign-out.

## Worker operation

Starting the web service never starts collection or inference. The worker needs separate activation. It has no public HTTP control endpoint. Before activation, approve the host, source traffic and recurring operation. Check storage, the database, local model health, backup recovery and the host's resource allowance. The worker uses the existing fixed source list and request budgets. Never use a paid model fallback.

After activation is approved, run the existing local model and this foreground command separately from the web service.

```sh
TDA_SCHEDULE_ENABLED=1 TDA_INTERVAL_HOURS=6 .venv/bin/python -m backend.worker --run
```

- Both the environment switch and the command flag are required. A file lock allows one local worker. A PostgreSQL advisory lock serializes each step with manual scans, assessments and backups. Run only one checkout against a database.
- A scan is due six hours after the most recent scan started by default. Missed intervals coalesce into one scan. A manual scan resets the interval. The worker only assesses after its own complete or partial scan. An intervening manual scan cancels the pending batch.
- The worker waits 15 minutes after collection, then checks local model readiness. Source-specific cooldowns still apply. By default the worker selects up to five candidates in one batch per cycle. Scheduled batches screen only [recent launches](dashboard.md#launch-watchlist). They keep preliminary estimates separate from verified reports. The manual research runner remains available.
- Optional `--run --backlog` permits up to 16 batches per cycle including that first batch. Subsequent batches wait at least 20 minutes after the previous batch ends and consider only leads awaiting their first launch check. They stop for an empty queue, an interrupted batch or the final 15 minutes before a scan. A restart preserves the count and timing. Older completed checkpoints use the previous worker update as a conservative estimate of the finish time. This mode can increase outbound requests and local inference load. Each batch still respects source budgets and cooldowns.
- The process normally checks every minute. Low disk space, unavailable inference or a database error cause a five-minute wait. A new due scan supersedes an older unstarted batch. The dashboard shows a snapshot of the process state and next planned scan under **Activity**. Refresh reads stored results.
- The worker records a private checkpoint in `secrets/worker.json` before inference. It deliberately skips retrying a batch interrupted after reservation. Previously stored assessments survive. Unfinished candidates may be selected in a later cycle. A crash between a completed scan and its checkpoint may skip that scan's batch. A stopped worker has no active schedule. A sleeping host does no work.

## Recovery and rollback

Stop the worker with Ctrl+C or SIGTERM and let the current operation finish. Remove the activation switch. Check the status command and confirm that scheduling is off. After a crash, check disk space and source cooldowns before restarting. Do not clear checkpoints to force retries. A damaged state file should be inspected locally with the worker stopped. Keep the original and use a trusted backup if available.

To roll back, stop the private server and worker, retain the database and private backups, and use the previous tested revision in an isolated checkout. Rebuild its frontend. Phase 7 makes no schema changes. The previous development service must stay on loopback. Use the [recovery drill](memory.md#local-backup-and-recovery-drill) before any database cutover.

## Acceptance record

Local tests covered expired and revoked sessions, cookie settings, login throttling, origin and host checks, disabled writes, duplicate worker exclusion, cooldowns, lost connections, storage limits and interrupted batches. Temporary HTTPS sign-in, activity access and sign-out passed at 320, 390 and 1280 pixels. The real local Qwen3 test used one inference call, kept the uncorroborated signal in review and left no test candidate in PostgreSQL.

Still open are a verified zero-cost always-on host with sufficient storage, trusted HTTPS on the intended devices, deployment credentials and a supervised live interval including restart and rollback on that host. No availability or recurring-cost guarantee has been established.
