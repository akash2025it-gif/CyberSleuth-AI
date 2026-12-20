# CyberSleuth AI — Production Hosting, Storage & Cost Guide

## 1. Worker Architecture & Scaling Tradeoffs

- **Current Production Mode (`--workers 1`)**: `EvidenceJobWorker` runs an in-process `ThreadPoolExecutor` backed by PostgreSQL `evidence_processing_jobs` checkpoints, and `SlidingWindowRateLimiter` tracks login attempts in memory. Running FastAPI with `--workers 1` behind Nginx/Caddy guarantees consistent rate-limiting and prevents duplicate job dispatch while preserving crash recovery (`recover_interrupted_jobs_on_startup()`).
- **Multi-Replica Scaling (Future Upgrade)**: Scaling beyond 1 backend container requires moving `EvidenceJobWorker` to an external durable queue (e.g., Celery or Dramatiq with Redis/PostgreSQL) and moving `SlidingWindowRateLimiter` to Redis.

## 2. Persistent Private Evidence Storage

- **Never use ephemeral container storage**: Configure named persistent block volumes (`case_workspaces`, `generated_reports`, `audit_exports`, `pgdata`) as shown in `deploy/docker-compose.prod.yml`, or mount encrypted cloud block storage (EBS / Persistent Disk) at `/var/lib/cybersleuth/*`.
- **Object Storage Path**: `STORAGE_BACKEND_TYPE=s3_compatible` is reserved in `backend/app/core/config.py` and `backend/app/storage/evidence_storage.py` for future KMS-encrypted private S3/MinIO storage without changing API contracts.

## 3. Hosting Options & Estimated Recurring Costs (USD / Month)

| Deployment Option | Components | Est. Monthly Cost | Notes |
|---|---|---:|---|
| **A. Evaluation / Small Agency VPS** | Single Cloud VM (2 vCPU, 4 GB RAM, 80 GB encrypted SSD) + Docker Compose (PostgreSQL 16 + FastAPI + Nginx TLS) | **\$20–\$35 / mo** | Runs Python 3.12, Tesseract OCR, and PostgreSQL 16 on private persistent block storage; suitable for synthetic demos or single-unit workloads. |
| **B. Managed PaaS + Managed PostgreSQL** | Render/Fly.io/Railway Backend (2 GB RAM + persistent disk) + Managed PostgreSQL 16 (automated PITR) + Static Frontend/CDN | **\$30–\$65 / mo** | Managed DB snapshots & TLS; ensure persistent disk is attached for `CASE_WORKSPACES_ROOT` and `--workers 1`. |
| **C. Dedicated Agency VM + Managed Postgres** | App VM (4 vCPU, 8 GB RAM, private VPC) + Managed PostgreSQL 16 (automated daily backups + PITR) + Encrypted S3/Block Volume | **\$75–\$130 / mo** | Best isolation, encrypted backups, and headroom for 100k-row CDR batches + multi-page OCR. (GPU instance extra if live 7B GGUF LLM is enabled.) |

## 4. Verified Deployment & Verification File Paths

- `deploy/Dockerfile.backend` — Python 3.12-slim + Tesseract (`eng`, `tam`) + `--workers 1` Uvicorn container.
- `deploy/Dockerfile.frontend` & `deploy/nginx.conf` — Static Vite bundle + Nginx reverse proxy (`/api/`, SPA fallback, `110M` upload cap).
- `deploy/docker-compose.prod.yml` — PostgreSQL 16 + single-replica backend + Nginx proxy with persistent named volumes.
- `deploy/backup_postgres.sh` & `deploy/restore_postgres.sh` — `pg_dump`/`pg_restore` scripts with SHA-256 verification.
- `scripts/verify_postgres16.ps1` — Live PostgreSQL 16 migration, trigger, auth, upload, and job test runner.

## 5. Verifying Against a Live PostgreSQL 16 Instance

On any workstation or server with PostgreSQL 16 running:

```powershell
.\scripts\verify_postgres16.ps1 -PostgresUrl "postgresql+psycopg://cybersleuth_app:STRONG_PASSWORD@127.0.0.1:5432/cybersleuth_test"
```
