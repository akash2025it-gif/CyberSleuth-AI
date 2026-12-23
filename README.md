# CyberSleuth AI

**A local desktop workstation for cybercrime investigation and digital evidence analysis.**

CyberSleuth AI helps authorized investigators organize case evidence, examine telecom and financial records, identify connections across datasets, query case records locally, and prepare evidence-backed investigation documents.

The application is built around a straightforward operational requirement: investigation data remains under the control of the investigating team. Evidence is assigned to individual cases, processed locally without cloud transmission, and kept traceable to its original source.

## What it does

- Manage investigation cases with separate **Investigating Officer** and **Administrator** permissions and strict case ownership isolation.
- Authenticate with bcrypt-hashed passwords, session tokens, account lockout after failed attempts, and automatic 30-minute inactivity lock.
- Assign one evidence folder per case manually and scan it read-only without modifying original files.
- Calculate and verify SHA-256 hashes of original evidence bytes before processing.
- Import CDR, IPDR, CAF, and bank statement records from CSV, TSV, TXT, XLSX, XLS, and text-based PDFs with row/sheet/page provenance.
- Report rejected records with explicit reasons instead of silently discarding them, and resume interrupted jobs without duplicating records.
- Run optional, investigator-triggered local OCR for scanned PDFs and images with per-page confidence scoring and manual low-confidence review.
- Examine contact profiles, activity windows, CDR/IPDR/bank correlations, cross-case common identifiers, a unified chronological evidence timeline, and an interactive relationship graph.
- Ask case-specific questions in English, Tamil, or mixed Tamil-English with persistent conversation history and rolling context compaction for long sessions.
- Request explicit statutory reference lookup (BNS, BNSS, BSA, IT Act) with transition notes and mandatory Legal Cell verification warnings.
- Preview and generate immutable, versioned PDF (`reportlab`) and DOCX (`python-docx`) reports, case summaries, request letters, and plain-text email drafts (never transmitted).
- Inspect append-only, SHA-256 hash-chained audit logs with filtering, tamper verification, and CSV/JSON export accompanied by SHA-256 file checksums.

The system is an investigation-support tool. Its findings are not determinations of guilt.

## Investigation workflow

1. **Create a case** — An Investigating Officer creates a case and records its FIR/crime metadata.
2. **Assign an evidence folder** — The officer manually selects the case's dedicated read-only evidence folder.
3. **Scan and review** — The application inventories supported and unsupported files and computes original-byte SHA-256 hashes. Scanning never triggers parsing or OCR automatically.
4. **Confirm processing** — The officer reviews file categories, selects files to import, and explicitly confirms parsing (or triggers optional OCR on scanned documents).
5. **Process and review** — Valid records are stored with source provenance; invalid rows are reported with reasons; low-confidence OCR pages are queued for investigator review.
6. **Analyze the case** — The officer inspects analytics, cross-case matches, the unified timeline, the relationship graph, and bilingual grounded chat.
7. **Draft documents** — The officer previews missing fields, confirms generation, and saves immutable versioned PDF, DOCX, or plain-text email drafts linked to source hashes and citations.

## Evidence processing and OCR

| Category | Data examined |
|---|---|
| CDR | Calling/called numbers, timestamps, duration, call type, IMEI/IMSI, and available cell tower fields |
| IPDR | Source/destination IP addresses, ports, session times, public/NAT fields, and data volumes |
| CAF | Subscriber and customer details from supported tabular exports and text-based PDFs |
| Bank statements | Transactions, debit/credit amounts, account identifiers, and available UPI narration fields |

- Every parsed record retains its source filename and row, sheet, or page reference (`raw_reference`).
- Original evidence files remain read-only; scanning, parsing, and OCR never intentionally modify, rename, move, or delete source files.
- A detected SHA-256 mismatch blocks processing on the affected file.
- **Optional OCR (FR-6)**: Runs only when explicitly confirmed by the investigator. Extracted text is stored separately by page with confidence scores (`0–100`). Pages below the configurable threshold (default `70%`) are flagged for investigator approval, manual transcription correction, or rejection, and chat responses disclose OCR confidence and review status.

## Investigation intelligence, cross-case matching, and timeline

The intelligence workspace operates strictly over processed records in the officer's authorized cases:

- **Analytics & Correlation**: Contact frequency, 24-hour and date-window call distribution, activity spikes, CDR/IPDR temporal overlap, call-before-transaction indicators, rapid credit/debit sequences, and repeated phone/IMEI/IMSI/IP/bank identifiers. Missing or incomplete source data is disclosed explicitly.
- **Relationship Graph**: NetworkX-backed entity graph covering phones, persons, IMEIs/IMSIs, IP addresses, bank accounts, and transactions with filters and a click-to-inspect source record drawer. Name-only associations are marked ambiguous.
- **Cross-Case Matching**: Identifies shared phone numbers, IMEIs, IMSIs, IP addresses, and bank accounts across cases belonging to the same Investigating Officer, while flagging non-public/CGNAT IPs, masked KYC suffixes, and name-only matches as ambiguous.
- **Unified Evidence Timeline**: Merges CDR calls, IPDR sessions, and bank transactions chronologically with evidence-type filters, case/file provenance, and separate transparent handling of undated records.

## Investigation chat, local AI, and legal assistance

- **Bilingual Grounded Chat & Long Context**: Supports English, Tamil, and mixed Tamil-English queries scoped to the active case. Long conversations exceeding the token budget compact older turns into a persistent summary retaining entities, dates, and `[filename:row/page]` citations while keeping recent turns verbatim and preserving all original messages append-only.
- **Local GGUF / `llama.cpp` Integration**: Administrators can discover, inspect, and select local `.gguf` models inside `LOCAL_MODELS_DIR` with header validation and optional SHA-256 pinning. When `llama-cpp-python` or a `.gguf` model is unavailable, the system reports the state honestly and relies on local deterministic retrieval without any cloud AI fallback. Evidence text is sanitized against prompt-injection attempts.
- **Legal Assistance (FR-10)**: Activates only on explicit legal queries—never during ordinary evidence analysis. Draws from a local integrity-checked statutory reference corpus covering BNS 2023, BNSS 2023, BSA 2023, and IT Act sections (with legacy IPC/CrPC/IEA transition caveats and `BNS 106(2)` marked not in force). Every legal response separates statutory text from case evidence, refuses unverified sections, never concludes guilt, and includes a mandatory Legal Cell verification warning.

## Document generation (FR-12)

Investigating Officers can preview and generate:

- **Investigation Reports** and **Case Summaries** (`PDF` via `reportlab`, `DOCX` via `python-docx`).
- **Telecom / Bank Request Letters** (`PDF` or `DOCX`, with optional supplied `.docx` template support outside restricted directories).
- **Plain-Text Email Drafts** (`TXT`, offline draft only—never transmitted and no SMTP client is present).

Previewing highlights missing required fields and requires explicit confirmation (`confirm_generation=true`) before writing. Outputs are saved under `REPORTS_OUTPUT_ROOT/<case_id>/` (strictly isolated from evidence folders) using immutable versioned filenames (`v1`, `v2`, ...) and SHA-256 output digests verified on download.

## Audit logging and administration (FR-13)

Administrators have dedicated access to user management, local model configuration, and the append-only audit ledger (without access to investigator-only case evidence or document generation):

- Security-relevant events (authentication, lockouts, case/folder actions, scanning, parsing, OCR reviews, queries, legal lookups, document generation/downloads, and audit exports) are recorded sequentially with SHA-256 hash chaining (`prev_entry_hash` → `entry_hash`).
- Administrators can filter audit entries by action, actor, outcome, case ID, and UTC date range with pagination, verify full SHA-256 hash-chain continuity (`GET /api/v1/admin/audit-logs/verify`), and export logs to CSV or JSON (`POST /api/v1/admin/audit-logs/export`) with a SHA-256 checksum of the exported file.

## Application architecture

- **Desktop (`desktop/`)**: Electron shell with TypeScript main/preload scripts, `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, navigation restrictions, and `webRequest.onBeforeRequest` offline network isolation (allowing only `file://`, `devtools://`, `data:`, `blob:`, and local `127.0.0.1` / `localhost` traffic). In packaged builds, Electron checks for a local backend runtime to start and shuts down spawned processes on exit.
- **Frontend (`frontend/`)**: React, TypeScript, Vite, and Tailwind CSS workstation UI with role-specific navigation for Investigating Officers and Administrators.
- **Backend (`backend/`)**: FastAPI REST API with startup recovery for interrupted `RUNNING` evidence-processing jobs, SQLAlchemy 2.0 ORM, Alembic migrations (`0001` through `0006`), and modular services for auth/RBAC, cases, evidence scanning/parsing/OCR, intelligence/graph/timeline, local AI/legal retrieval, document generation, and audit logging.
- **Database**: Designed for local PostgreSQL 16 (with SQLite compatibility for isolated automated testing).

## Technology stack

| Area | Technologies |
|---|---|
| Desktop | Electron, TypeScript |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Intended database | Local PostgreSQL 16 |
| Evidence & OCR | pandas, openpyxl, xlrd, PyMuPDF, Pillow, optional Tesseract (`pytesseract`) |
| Intelligence & Graph | NetworkX |
| Local AI | `llama.cpp` (`llama-cpp-python`), local GGUF models |
| Document generation | `reportlab` (PDF), `python-docx` (DOCX) |
| Security | bcrypt, SHA-256 integrity & audit hash chaining |

## Repository layout

```text
CyberSleuth-AI/
├── backend/
│   ├── alembic/versions/      # Migrations 0001–0006
│   ├── app/
│   │   ├── ai/                # Local GGUF runtime, retrieval, legal & chat services
│   │   ├── api/v1/            # FastAPI routers (auth, cases, evidence, intelligence, reports, admin)
│   │   ├── core/              # Settings, bcrypt/tokens, RBAC matrix
│   │   ├── data/              # Verified Indian law reference corpus + SHA-256 manifest
│   │   ├── intelligence/      # Analytics, cross-case matching, timeline, graph, guidance
│   │   ├── models/            # SQLAlchemy ORM models
│   │   ├── parsers/           # CDR, IPDR, CAF, bank, and OCR extractors
│   │   ├── reports/           # PDF/DOCX/TXT document generation service
│   │   ├── schemas/           # Pydantic request/response schemas
│   │   └── services/          # Auth, audit, case, evidence, conversation, compaction
│   └── tests/                 # Automated pytest suites
├── frontend/
│   ├── src/                   # React components, API client, TypeScript types
│   └── tests/                 # Vitest component & integration tests
├── desktop/
│   ├── src/                   # Electron main and preload scripts
│   └── tests/                 # Desktop security configuration tests
├── data/synthetic/            # Synthetic test datasets
├── models/                    # Local GGUF weights directory (not committed)
├── .env.example
└── README.md
```

## Installation, configuration, and running

### Prerequisites

- Windows 11
- Python 3.12 (target runtime)
- Node.js (v20+) and npm
- Local PostgreSQL 16
- Optional: local Tesseract OCR executable (for scanned PDF/image OCR)
- Optional: local `llama-cpp-python` wheel and `.gguf` model weights in `models/` (for neural local inference)

### 1. Environment configuration

```powershell
copy .env.example .env
```

Edit `.env` to set `DATABASE_URL` (pointing to your local PostgreSQL instance), `SESSION_SECRET_KEY`, and optional paths (`LOCAL_MODELS_DIR`, `TESSERACT_CMD_PATH`, `REPORTS_OUTPUT_ROOT`, `AUDIT_EXPORT_ROOT`). Never commit `.env`, credentials, model weights, or real investigation evidence.

### 2. Backend setup and migrations

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8741
```

On first launch when no users exist, open the application to complete initial Administrator account provisioning (`POST /api/v1/auth/setup`).

### 3. Frontend build and tests

```powershell
cd frontend
npm.cmd install
npm.cmd test
npm.cmd run build
```

### 4. Desktop (Electron) build, packaging, and launch

```powershell
cd desktop
npm.cmd install
npm.cmd run build
node --test tests/security.test.mjs
npm.cmd run package:unpacked
npm.cmd start
```

`npm.cmd run package:unpacked` stages an unpacked Electron + compiled frontend bundle in `desktop/release/CyberSleuthAI-win32-unpacked/` (requiring a provisioned local backend and PostgreSQL 16 instance on the workstation).

## Testing and verification

Latest verified automated suite results:

| Suite | Command | Result |
|---|---|---|
| Backend (`pytest`) | `cd backend; .\.venv\Scripts\python.exe -m pytest -v --tb=short` | **79 passed, 2 skipped, 0 failed** (`97.80s`; live PostgreSQL & R2 integration tests skipped when cloud/PG env vars are unset) |
| Frontend (`vitest` + `tsc` + `vite build`) | `cd frontend; npm.cmd test; npm.cmd run build` | **Build exited 0; 9 test files / 21 tests passed** |
| Desktop (`tsc` + `node --test`) | `cd desktop; npm.cmd run build; node --test tests/security.test.mjs` | **Build exited 0; 2 passed, 0 failed** |
| Local Prototype E2E (Prompt 2D Browser QA) | `http://127.0.0.1:4173/` + FastAPI (`8741`) + `llama-server.exe` (`8742`) | **Verified**: Judge Demo login, multi-tool orchestration (21 tools), English/Tamil/Tanglish routing, clickable source citations, Investigation Leads review, and `0` console/HTTP errors |

**Measured 100,000-row CDR & recovery benchmarks:**
- **100,000-row CDR CSV ingestion**: `4.19s` (`0` rejected rows, duplicate-free job resumption to `100,001` rows).
- **100,000-row CDR ingestion with `tracemalloc` profiling**: `17.78s`, **`19.58 MiB` peak Python heap**, plus crash-restart `RUNNING` → `INTERRUPTED` job recovery and duplicate-free resume.
- **Offline & DDL checks**: Zero cloud AI SDKs or external AI endpoints in `backend/app` and `frontend/src`; Alembic `0001`→`0006` offline PostgreSQL DDL generates cleanly including `trg_audit_logs_append_only` and `generated_documents`.

## Known limitations and environment compatibility

- **Unpacked Electron Bundle Scope**: `desktop/release/CyberSleuthAI-win32-unpacked/` is an Electron + compiled frontend bundle only and is **not** a self-contained clean-machine installer. It does not embed a Python 3.12 runtime, backend dependencies, or PostgreSQL 16, and no NSIS `.exe` installer (`electron-builder`) is included yet.
- **Test vs. Target Runtime**: Automated backend tests and Alembic offline PostgreSQL DDL checks were executed on **Python 3.15.0** with **in-memory/temporary SQLite**. Live **PostgreSQL 16** migration execution (including database `UPDATE`/`DELETE` triggers on `audit_logs`) and **Python 3.12** runtime execution have not yet been verified on this host.
- **Local AI & OCR Components**: Local neural inference uses `llama-server` (`llama.cpp`) on loopback (`127.0.0.1:8742`) with `qwen2.5-3b-instruct-q4_k_m.gguf` (**Qwen Research License** — non-Apache-2.0) or `Qwen2.5-7B-Instruct-Q4_K_M.gguf` (Apache 2.0). Model weights and optional Tesseract OCR binaries are not bundled in Git; when unavailable, the system operates in **Deterministic Retrieval Only** mode.
- **Hosted Judge Demo vs. Local Workstation**: The public demo (`https://cybersleuth-ai.vercel.app/`) uses **synthetic demonstration data only** (`judge@cybersleuth.ai` / `CyberSleuth@Demo2026`, restricted Investigating Officer demo role with no Admin privileges) and runs in **Deterministic Retrieval Only** mode (no hosted LLM). Only the local workstation setup satisfies the full offline/local-LLM requirement.
- **Checksums vs. Digital Signatures**: File and audit integrity controls use SHA-256 digests and sequential SHA-256 hash chaining to detect tampering, not asymmetric PKI digital signatures.
- **No External Access**: CyberSleuth AI never connects to cloud AI APIs, external legal services, SMTP mail servers, or government/police databases.
