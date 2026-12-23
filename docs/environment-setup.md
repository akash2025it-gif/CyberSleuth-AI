# Development Environment Requirements & Setup Guide (Windows 11)

This guide documents the authoritative target setup for **CyberSleuth AI** on Windows 11.

---

## 1. Python 3.12 Installation (Required Target Runtime)

CyberSleuth AI targets **Python 3.12** (64-bit) because key forensic, PDF, and local LLM packages (`pymupdf`, `llama-cpp-python`, `pandas`, `psycopg`/`psycopg2-binary`, `pydantic-core`) provide stable prebuilt Windows wheels for Python 3.12. Do **not** target Python 3.15 for production or packaging.

### Option A — Install via `winget`
```powershell
winget install --id Python.Python.3.12 -e --source winget
```

### Option B — Official Installer
Download the Windows 64-bit installer for Python 3.12.x from `https://www.python.org/downloads/windows/` and enable **"Add python.exe to PATH"**.

Verify:
```powershell
py -3.12 --version
```

### Create the Backend Virtual Environment
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> **Note on PowerShell Execution Policy**: If activating `.venv` or running `npm` raises a script execution error (`UnauthorizedAccess`), either use `npm.cmd` and `.\.venv\Scripts\activate.bat`, or run:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```

---

## 2. PostgreSQL 16 Installation & Database Creation (Windows 11)

CyberSleuth AI requires a **local PostgreSQL** instance bound to `127.0.0.1:5432`.

### Option A — Install via `winget`
```powershell
winget install --id PostgreSQL.PostgreSQL.16 -e --source winget
```

### Option B — EDB Windows Installer
Download PostgreSQL 16 for Windows x86-64 from `https://www.postgresql.org/download/windows/`, install the server + command-line tools (`psql`), and add `C:\Program Files\PostgreSQL\16\bin` to your system `PATH`.

Verify:
```powershell
psql --version
```

### Create the CyberSleuth AI Role and Database
1. Open `psql` as the `postgres` superuser:
   ```powershell
   psql -U postgres -h 127.0.0.1
   ```
2. Run the bootstrap SQL (replace `YOUR_STRONG_LOCAL_PASSWORD` — never commit real passwords):
   ```sql
   CREATE ROLE cybersleuth_app WITH LOGIN PASSWORD 'YOUR_STRONG_LOCAL_PASSWORD';
   CREATE DATABASE cybersleuth_ai OWNER cybersleuth_app ENCODING 'UTF8';
   GRANT ALL PRIVILEGES ON DATABASE cybersleuth_ai TO cybersleuth_app;
   \c cybersleuth_ai
   CREATE EXTENSION IF NOT EXISTS pgcrypto;
   ```
   A template script is provided at [scripts/init_db.sql.example](../scripts/init_db.sql.example).

3. Configure `.env` at the repository root:
   ```powershell
   copy .env.example .env
   ```
   Update `POSTGRES_PASSWORD`, `DATABASE_URL`, and `SESSION_SECRET_KEY` in `.env`.

4. Apply Alembic migrations:
   ```powershell
   cd backend
   .\.venv\Scripts\Activate.ps1
   alembic upgrade head
   ```

---

## 3. Node.js & Electron Compatibility

- **Current Workstation Node.js**: `v26.14.0` (`npm 11.21.3`).
- **Frontend (`frontend/`)**: Vite 6 + React 18.3 + TypeScript 5.7 + Tailwind CSS 3.4.
- **Desktop (`desktop/`)**: Electron 33+ (or latest compatible release verified under Node 26). If native Electron addons (`electron-builder` / native rebuilds) encounter ABI mismatches under Node 26, switch to **Node 22 LTS** via `nvm-windows` or `winget install OpenJS.NodeJS.LTS`.

---

## 4. Local AI Model Weights (Offline Setup — Milestone 6)

Model weights are **excluded from Git** via `.gitignore`.

- **Recommended Open-Licensed Model (16+ GB RAM / GPU)**: `Qwen2.5-7B-Instruct` (**Apache 2.0** license) quantized to `Q4_K_M` (`.gguf` format, ~4.7 GB).
- **Lightweight CPU Fallback (tested on this workstation)**: `qwen2.5-3b-instruct-q4_k_m.gguf` (~2.1 GB, **Qwen Research License** — non-Apache-2.0; review license terms before commercial redistribution). Both models support **English and Tamil** reasoning.
- Place downloaded `.gguf` files in `./models/` (never inside `frontend/` or case evidence folders).
- Set `ACTIVE_MODEL_FILENAME` in `.env` and verify the model SHA-256 in the Administrator **Local AI Model Management** console.
- **Hosted Judge Demo Note**: Cloud-hosted demo deployments (`https://cybersleuth-ai.vercel.app/`) run without local `.gguf` weights and operate in **Deterministic Retrieval Only** mode; live local LLM inference applies only to the local workstation runtime (`127.0.0.1:8742`).

---

## 5. Optional OCR Setup (Tesseract — Milestone 4)

OCR is **optional** and executes only upon explicit Investigating Officer instruction:
```powershell
winget install --id UB-Mannheim.TesseractOCR -e --source winget
```
Include Tamil (`tam`) and English (`eng`) traineddata during installation if scanning Tamil documents. Set `TESSERACT_CMD_PATH` in `.env`.
