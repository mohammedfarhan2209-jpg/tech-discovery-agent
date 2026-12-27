# Run Tech Discovery Agent on one computer

Use this option for a personal computer that can run the agent while awake. The dashboard and local model listen on loopback. Anyone with access to this computer can reach the dashboard without a login. Keep it off shared machines and never forward these ports. For access from another device, use the separate [private HTTPS installation](operations.md#private-https-service).

## Before setup

On Windows, open an Ubuntu 24.04 terminal in WSL 2. Work in the Linux home directory so private file permissions apply. Use an x86-64 machine, Python 3.12 with python3.12-venv, Linux Node.js 24 with npm, Git, curl, OpenSSL, sha256sum and a working local Docker engine with Compose v2. Use existing tools and an already covered internet and power allowance. The launcher does not install system tools or create accounts. Check licensing and costs for your Docker setup before proceeding.

Allow 4 GiB free in the Linux project filesystem for the initial setup, plus space for Docker images, PostgreSQL, backups and ongoing growth. The model alone is about 1.1 GB. The development test used 8 GiB RAM and two CPU equivalents. Performance depends on the computer.

For a new machine, clone the public code once and check the prerequisites. Existing users can run the last command inside their project directory.

```sh
cd ~
git clone https://github.com/mohammedfarhan2209-jpg/tech-discovery-agent.git
cd tech-discovery-agent
python3 scripts/laptop.py check
```

## Install once on a fresh machine

```sh
python3 scripts/laptop.py setup
```

Type `SETUP` only after approving downloads, local password generation and all three database migrations. The installer verifies the [llama.cpp and Qwen3 files](intelligence.md#local-trial) by SHA-256 before unpacking, installs the locked Python and frontend packages, builds the dashboard, initializes PostgreSQL and checks the application account. It leaves the database running. It never starts scans.

This is a **new empty database**. The public repository excludes all previous research, credentials, backups, model weights and bookmarks. For a transfer, use the [private recovery procedure](memory.md#local-backup-and-recovery-drill) on an isolated database instead of running fresh setup. Keep the original installation intact until the transfer is verified.

If setup finds an existing installation, volume or partial setup, it stops. Inspect the failed step before retrying. Keep any existing data and secrets. Do not rerun bootstrap or replay migrations on an initialized database.

## Open the dashboard

```sh
python3 scripts/laptop.py start
```

After startup, open [the local dashboard](http://127.0.0.1:8011) in a browser on that computer. On Windows this needs WSL localhost forwarding. If it fails, confirm the address works inside WSL and check Windows forwarding settings. Keep the server on loopback. This command starts an existing stopped database if necessary and displays stored results without starting the model or worker.

## Run the agent after approval

Stop the dashboard with Ctrl+C first. Confirm available storage, source terms, traffic limits and a tested [backup](memory.md#local-backup-and-recovery-drill). Only after approving recurring discovery, run the following command.

```sh
python3 scripts/laptop.py live
```

Type `SCAN` to confirm. This starts the local model, runs [readiness checks](operations.md#check-the-host-before-activation), opens the dashboard service and starts the worker. The first scan may start immediately. It contacts Hacker News and the public GitHub metadata API for recent product announcements and releases. After a successful or partial scan the agent waits 15 minutes, then assesses up to five leads. Use **Launches** for preliminary scores. A batch may produce no qualifying launches. Use **Activity** to check progress and refresh the dashboard to load new results. The next scan is due six hours after the previous one started.

### Optional faster processing

For a large queue, start the live agent with the additional flag and type `SCAN` at the prompt.

```sh
.venv/bin/python scripts/laptop.py live --backlog
```

The discovery interval stays at six hours. The worker can run up to 16 batches of five in that interval, including the normal batch. Each extra batch considers only recent leads that have not been screened for a launch. It waits at least 20 minutes after the preceding batch finishes. Source limits, unavailable evidence, time spent on inference and interrupted runs can all reduce throughput. Extra research uses more CPU, battery and public API requests. Check **Activity** for the next queue check and the method counts. To return to one batch per scan, stop with Ctrl+C and restart with `live` alone.

Leave the terminal open and computer awake. No task is installed at startup. Use Ctrl+C to stop the worker, model and dashboard. Allow active work to finish. Check scheduling with `.venv/bin/python -m backend.worker`. The local database stays available until you stop it separately with `docker compose stop database`. A later launch can restart it.

## Validation scope

The Linux development check exercised dashboard start, database reads, the disabled schedule and clean shutdown. Automated fixtures cover the download and installation steps, existing resource protection, startup checks and the worker confirmation. The model acceptance test uses simulated sources and rolls its database changes back. A fresh Windows installation, trusted access from another device and a live recurring interval require separate verification.
