# CyberSleuth AI — System Architecture

## 1. Architectural Principles

1. **100% Local & Offline Execution**: All application components (Electron UI, FastAPI backend, PostgreSQL database, evidence parsers, NetworkX analytics, ReportLab/python-docx generators, and `llama.cpp` inference) execute on the investigator's workstation. Zero external API calls or cloud services are permitted at runtime.
2. **Backend-Enforced Security & RBAC**: Every role boundary (`investigating_officer` vs `administrator`) is enforced at the FastAPI dependency/route layer. Administrators cannot access investigation chat, evidence parsing, OCR, or investigation document generation. Investigating Officers cannot access user provisioning, audit administration, global anonymisation, or model configuration.
3. **Evidence Preservation & Provenance**: Original evidence folders are manually assigned per case, scanned in read-only fashion, and hashed with SHA-256 before any parsing begins. Original files are never modified, renamed, moved, or re-encoded. Every parsed record retains `evidence_file_id`, `source_row_number` or `source_page_number`, and `raw_reference`.
4. **Strict Case Isolation**: Cases never share evidence folders, parsed tables, graph contexts, timelines, or AI memory. All queries scope strictly by `case_id` and assigned investigator ownership.
5. **Deterministic Calculation + Grounded AI**: Counts, totals, frequency rankings, time-window filters, and financial aggregations are computed deterministically by PostgreSQL/Python code. The local LLM synthesizes natural-language explanations (Tamil, English, or mixed) strictly from retrieved, cited records and explicitly refuses when evidence is missing.
6. **Tamper-Evident Append-Only Audit Trail**: `audit_logs` uses monotonically increasing sequence numbers, chained SHA-256 entry hashes (`prev_entry_hash` -> `entry_hash`), and PostgreSQL triggers preventing `UPDATE` and `DELETE`.

---

## 2. Three-Layer Desktop Architecture

```text
+-----------------------------------------------------------------------+
| Electron Desktop Shell (desktop/)                                     |
| - Main process: window lifecycle, offline CSP, native folder dialog   |
| - Preload bridge (contextIsolation=true, sandbox=true)                |
| - Backend process supervisor (binds 127.0.0.1 only)                   |
+-----------------------------------+-----------------------------------+
                                    | HTTPS/HTTP localhost (127.0.0.1)
                                    v
+-----------------------------------------------------------------------+
| React + TypeScript Workstation UI (frontend/)                         |
| - Design system tokens (Obsidian, Graphite, Warm Ivory, Champagne)    |
| - Role-scoped views (IO Command Centre vs Admin Workspace)            |
| - Evidence tables, interactive graph, timeline, bilingual chat        |
+-----------------------------------+-----------------------------------+
                                    | REST / JSON (Session Bearer/Cookie)
                                    v
+-----------------------------------------------------------------------+
| FastAPI Local Application Server (backend/)                           |
| - Auth & Session Manager (bcrypt, 30-min inactivity lock, RBAC)       |
| - Case Manager & Activity Ledger                                      |
| - Evidence Intake (SHA-256, read-only scanner, format detection)      |
| - Parsing Engines (CDR, IPDR, CAF, Bank via Pandas/OpenPyXL/PyMuPDF)  |
| - Optional OCR (Tesseract, explicit IO trigger only)                  |
| - Intelligence Engine (Contact/Financial/Correlation/Timeline/Graph)  |
| - Local AI Service (llama.cpp + local retrieval + prompt guardrails)  |
| - Document Engine (ReportLab PDF + python-docx DOCX + versioning)     |
| - Audit & Anonymisation Engine                                        |
+-----------------------------------+-----------------------------------+
                                    | SQLAlchemy 2.0 + psycopg2
                                    v
+-----------------------------------------------------------------------+
| Local PostgreSQL 16 Database (Windows Service, 127.0.0.1:5432)        |
| - Transactional case/evidence/parsed tables + append-only audit_logs  |
+-----------------------------------------------------------------------+
```

---

## 3. Complete Folder Structure

```text
CyberSleuth-AI/
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   └── 0001_initial_foundation.py
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                  # FastAPI app factory, CORS/CSP, lifespan
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic BaseSettings from .env
│   │   │   ├── security.py          # bcrypt hashing, session tokens, SHA-256 helpers
│   │   │   └── rbac.py              # Role enums & backend dependency guards
│   │   ├── db/
│   │   │   ├── base.py              # SQLAlchemy DeclarativeBase + custom portable types
│   │   │   └── session.py           # Engine, SessionLocal, get_db dependency
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── user.py              # User & UserSession
│   │   │   ├── case.py              # Case & CaseActivity
│   │   │   ├── evidence.py          # EvidenceFile
│   │   │   ├── audit.py             # Append-only AuditLog
│   │   │   └── system.py            # SystemSetting
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── health.py            # Health & system status schemas
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py        # API v1 router registration
│   │   │       └── health.py        # /api/v1/health endpoint
│   │   ├── services/                # Milestone 2+ (Auth, Case, Audit, Anonymisation)
│   │   ├── parsers/                 # Milestone 4 (CDR, IPDR, CAF, Bank, Scanner, OCR)
│   │   ├── intelligence/            # Milestone 5 (Contact, Financial, Correlation, Graph)
│   │   ├── ai/                      # Milestone 6 (llama.cpp runtime, RAG, Tamil/English)
│   │   └── reports/                 # Milestone 7 (PDF/DOCX templates & generator)
│   ├── tests/
│   │   ├── conftest.py
│   │   └── test_foundation.py
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── layout/
│   │   │   │   └── BrandMark.tsx    # Original CyberSleuth AI geometric emblem
│   │   │   └── ui/
│   │   │       ├── AlertBanner.tsx
│   │   │       ├── Badge.tsx
│   │   │       ├── Button.tsx
│   │   │       ├── DataTable.tsx
│   │   │       ├── EmptyState.tsx
│   │   │       ├── Input.tsx
│   │   │       ├── Panel.tsx
│   │   │       └── StatusPill.tsx
│   │   ├── design-system/
│   │   │   └── tokens.ts            # Typed design tokens & palette contract
│   │   ├── lib/
│   │   │   ├── api.ts               # Local backend typed client
│   │   │   └── cn.ts                # Class merging helper
│   │   ├── styles/
│   │   │   └── index.css            # Tailwind + CSS custom properties
│   │   ├── types/
│   │   │   └── system.ts
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── tests/
│   │   ├── setup.ts
│   │   └── DesignSystem.test.tsx
│   ├── index.html
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   └── vite.config.ts
├── desktop/
│   ├── src/
│   │   ├── main.ts                  # Electron main process (security-hardened)
│   │   └── preload.ts               # Context-isolated IPC bridge
│   ├── package.json
│   └── tsconfig.json
├── data/
│   └── synthetic/
│       └── README.md
├── models/
│   └── README.md
├── docs/
│   ├── architecture.md
│   ├── environment-setup.md
│   └── milestone-plan.md
├── scripts/
│   └── init_db.sql.example
├── .env.example
├── .gitignore
└── README.md
```

---

## 4. Dependency Choices & Compatibility

| Layer | Package | Target Version / Constraint | Purpose |
|---|---|---|---|
| **Backend Core** | `fastapi` | `>=0.115,<1.0` | Local REST API & OpenAPI schema |
| **ASGI Server** | `uvicorn[standard]` | `>=0.32,<1.0` | Localhost ASGI runner |
| **Config/Validation** | `pydantic` / `pydantic-settings` | `>=2.9,<3.0` | Typed settings & schema validation |
| **Database ORM** | `sqlalchemy` | `>=2.0.35,<2.1` | Typed ORM & PostgreSQL core |
| **Migrations** | `alembic` | `>=1.14,<2.0` | Versioned DB schema migrations |
| **PostgreSQL Driver** | `psycopg2-binary` | `>=2.9.9,<3.0` | Native PostgreSQL 16 driver (`postgresql+psycopg2://`) |
| **Password Hashing** | `bcrypt` | `>=4.2,<5.0` | Constant-time password hashing |
| **Testing** | `pytest`, `httpx` | `>=8.3`, `>=0.27` | Backend unit & API integration tests |
| **Data/Docs (M4-M7)** | `pandas`, `openpyxl`, `pymupdf`, `networkx`, `python-docx`, `reportlab` | Planned per milestone | Evidence parsing, graph, PDF/DOCX |
| **Local AI (M6)** | `llama-cpp-python` | Planned in M6 | Offline GGUF inference |
| **Frontend** | `react`, `react-dom`, `typescript`, `vite`, `tailwindcss` | `React 18.3`, `TS 5.7`, `Vite 6`, `Tailwind 3.4` | Workstation UI & design system |
| **Icons** | `lucide-react` | `^0.468.0` | Crisp forensic iconography |
| **Frontend Tests** | `vitest`, `@testing-library/react`, `jsdom` | `Vitest 2.1` | Component & accessibility verification |
| **Desktop** | `electron` | `^33.3.1` (Node 26 compatible check) | Windows desktop container |
