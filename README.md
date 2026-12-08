# CyberSleuth AI

**AI-Powered Cybercrime Investigation & Intelligence System**

CyberSleuth AI is a local, offline-capable desktop investigation workstation designed for Investigating Officers (IOs) and Police Administrators. It enables authorized investigators to manage cybercrime cases, verify digital evidence integrity via SHA-256, parse structured telecom and banking records (CDR, IPDR, CAF, bank statements), inspect chronological timelines and entity relationship graphs, query a local bilingual (Tamil/English) evidence-grounded AI assistant, and generate court-ready or investigative draft documents — all without external network or cloud AI dependencies.

> **Important Scope & Legal Notice**: CyberSleuth AI is an **investigation-support system**. It never automatically declares any individual guilty, never presents analytical inferences as proven criminal activity, and does not connect to or claim access to official government/police databases. Legal guidance features (implemented in later milestones) are advisory only and require Legal Cell verification.

---

## Project Status (Milestone 1 — Foundation)

| Milestone | Scope | Status |
|---|---|---|
| **M1: Foundation** | Repository, architecture, folder structure, DB models & Alembic migrations, design system, Electron shell, base tests | **Completed (Verified)** |
| **M2: Auth & UI** | Secure login, RBAC enforcement, IO Command Centre, Admin Dashboard, navigation, 30-min inactivity lock | **Completed (Verified)** |
| **M3: Case Management** | Case CRUD, manual evidence folder assignment, case activity & memory isolation | **Completed (Verified)** |
| **M4: Evidence Processing** | File scanner, SHA-256 verification, CDR/IPDR/CAF/Bank parsers, rejection reporting | Pending |
| **M5: Intelligence** | Contact/financial analysis, cross-record correlation, timeline, NetworkX intelligence graph | Pending |
| **M6: Local AI** | Local `llama.cpp` runtime, evidence retrieval, Tamil/English chat, citations, guidance | Pending |
| **M7: Documents & Admin** | PDF/DOCX templates, append-only audit UI/export, anonymisation, model management | Pending |
| **M8: Finalization** | Full integration & security testing, 100k-row benchmark, offline verification, Windows packaging | Pending |

---

## Architecture Overview

CyberSleuth AI uses a three-layer local desktop architecture:

1. **Desktop Shell (`desktop/`)**: Electron application (`contextIsolation: true`, `nodeIntegration: false`, strict offline CSP) providing native OS integration (manual folder picker, window lifecycle, local backend supervision).
2. **Frontend Workstation (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS built on an Obsidian/Graphite/Warm Ivory/Champagne design system tailored for digital forensics.
3. **Local Backend (`backend/`)**: Python FastAPI service connected to a local Windows PostgreSQL database (via SQLAlchemy 2.0 + Alembic), local evidence parsers, NetworkX graph engine, ReportLab/python-docx generators, and local `llama.cpp` inference.

See [docs/architecture.md](docs/architecture.md) for the complete architecture specification and [docs/environment-setup.md](docs/environment-setup.md) for Windows 11 installation instructions (Python 3.12, PostgreSQL, Node/Electron, and local GGUF model setup).

---

## Quick Start (Development — Milestone 1)

### 1. Prerequisites
- **Windows 11**
- **Python 3.12** (target runtime; see [docs/environment-setup.md](docs/environment-setup.md))
- **PostgreSQL 16** (local Windows installation)
- **Node.js** (tested on Node 26 / LTS; use `npm.cmd` in PowerShell if script execution policy restricts `npm.ps1`)

### 2. Configure Environment
```powershell
copy .env.example .env
# Edit .env with your local PostgreSQL credentials and generated SESSION_SECRET_KEY
```

### 3. Backend Setup & Tests
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

### 4. Frontend Setup & Tests
```powershell
cd frontend
npm.cmd install
npm.cmd test
npm.cmd run build
```

### 5. Desktop Shell Setup
```powershell
cd desktop
npm.cmd install
npm.cmd run build
```

---

## Repository Structure

```text
CyberSleuth-AI/
├── backend/                 # FastAPI API, SQLAlchemy models, Alembic, parsers, intelligence, AI
├── frontend/                # React + TypeScript + Tailwind forensics workstation UI
├── desktop/                 # Electron desktop wrapper & secure preload bridge
├── data/synthetic/          # Synthetic demonstration datasets (no real personal data)
├── models/                  # Local GGUF model weights directory (weights gitignored)
├── docs/                    # Architecture, environment setup, milestone plan, security docs
├── scripts/                 # Local development & database bootstrap helpers
├── .env.example             # Safe environment template
├── .gitignore               # Excludes secrets, evidence, outputs, model weights
└── README.md
```
