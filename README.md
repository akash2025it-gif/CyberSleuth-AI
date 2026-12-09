# CyberSleuth AI

**A local desktop workstation for cybercrime investigation and digital evidence analysis.**

CyberSleuth AI helps authorized investigators organize case evidence, examine telecom and financial records, identify connections across datasets, and prepare evidence-backed investigation summaries.

The application is built around a simple requirement: investigation data should remain under the control of the investigating team. Evidence is assigned to individual cases, processed locally, and kept traceable to its original source.

## What it does

- Manage investigation cases with separate Investigating Officer and Administrator access.
- Assign evidence folders manually and scan them without modifying their contents.
- Calculate and verify SHA-256 hashes for original evidence files.
- Import CDR, IPDR, CAF and bank statement data from supported file formats.
- Retain source file, row, sheet or page references for imported records.
- Report rejected records with reasons instead of silently discarding them.
- Resume interrupted evidence-processing jobs without duplicating imported records.
- Examine contact activity, communication patterns and relationships across datasets.
- Explore connections through an interactive relationship graph.
- Ask case-specific questions in English, Tamil or mixed Tamil-English.
- Produce investigation summaries that distinguish direct evidence, analytical indicators and data gaps.

The system is an investigation-support tool. Its findings are not determinations of guilt.

## Investigation workflow

1. **Create a case** — An authorized officer creates a case and supplies its details.
2. **Assign an evidence folder** — The officer manually selects the folder associated with that case.
3. **Scan and review** — The application inventories supported and unsupported files and calculates their SHA-256 hashes. Scanning does not start parsing.
4. **Confirm processing** — The officer reviews the inventory, chooses categories and selects which files to process.
5. **Process evidence** — Supported records are parsed and stored with references to their original sources. Invalid records are reported.
6. **Analyze the case** — The officer examines contacts, communication patterns, identifiers, financial activity and relationships.
7. **Review findings** — Chat answers, graph relationships and investigation summaries link back to the available evidence.

## Evidence processing

The processing engine supports these evidence categories:

| Category | Data examined |
|---|---|
| CDR | Calling and called numbers, timestamps, duration, call type, device and subscriber identifiers, and available cell information |
| IPDR | Source and destination IP addresses, ports, session times, public/NAT information and data volumes |
| CAF | Subscriber and customer information from supported tabular exports and text-based PDFs |
| Bank statements | Transactions, debit/credit information, account details and available UPI narration fields |

Supported input formats include CSV, TSV, TXT, XLSX, XLS and text-based PDFs, with image and scanned-document formats inventoried for the optional OCR workflow. Actual parsing support depends on the evidence category and file content.

The import process records source information such as the original filename, sheet, row or PDF page. Rejected records include a reason and available source details.

For each processing job, the application tracks records read, parsed and rejected. Processing can resume without importing the same records twice.

## Evidence integrity and handling

Original evidence files are treated as read-only inputs.

- SHA-256 hashes are calculated from the original file bytes.
- File integrity can be checked again before processing.
- A detected hash mismatch prevents the affected file from being processed.
- Scanning and parsing do not intentionally modify, rename, move or delete original evidence.
- Parsed records retain references to their source evidence.
- Unsupported files are identified rather than executed.

The application also applies path and access checks when working with assigned evidence folders.

## Investigation intelligence

The intelligence workspace analyzes records already imported into the selected case.

Current analysis includes:

- Contact profiles and communication frequency.
- Call activity by hour and day.
- Time-window filtering and activity spike detection.
- CDR/IPDR temporal correlation.
- Call-before-transaction analysis.
- Repeated credit/debit and transfer patterns.
- Repeated phone, IMEI, IMSI, IP address and bank account identifiers.
- Disclosure of missing or incomplete source data.

The relationship graph displays entities and supported connections, including phone numbers, people, device identifiers, IP addresses, bank accounts and transactions. Investigators can filter the graph and inspect the source records behind relationships.

Name-only matches are kept separate when identity is not corroborated. A relationship or repeated identifier is an investigative lead, not proof of criminal activity.

## Investigation chat and local AI

The chat workspace supports English, Tamil and mixed Tamil-English questions. Conversation history is kept separate by case, and responses can refer to source filenames, row/page references and evidence hashes.

The current implementation includes case-scoped evidence retrieval, deterministic analysis and explicit responses when the available records do not support an answer.

The local `llama.cpp` integration checks for a configured GGUF model and the required Python package. No hosted AI service is used as a fallback. When the local model is unavailable, the application reports that condition rather than pretending that neural inference was performed.

**Runtime limitation:** A live GGUF model and `llama-cpp-python` installation have not yet been verified on the development workstation. Deterministic evidence-retrieval and analysis workflows have been tested; live local model inference remains an environment setup and verification task.

## Application architecture

CyberSleuth AI is organized into three main application layers.

### Desktop — `desktop/`

Electron provides the Windows desktop shell, secure preload bridge and application lifecycle integration. The desktop configuration uses context isolation and disables Node integration in the renderer.

### Frontend — `frontend/`

React, TypeScript and Vite power the investigator workstation, case views, evidence workspace, intelligence analysis, chat and relationship graph.

### Backend — `backend/`

FastAPI provides the application API. SQLAlchemy and Alembic manage database models and schema migrations. Separate services handle case management, evidence scanning, parsing, integrity verification, intelligence analysis, retrieval and local AI integration.

The application also uses NetworkX for relationship analysis.

## Technology stack

| Area | Technologies |
|---|---|
| Desktop | Electron |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python, FastAPI |
| Database layer | SQLAlchemy, Alembic |
| Intended database | Local PostgreSQL |
| Evidence processing | pandas, openpyxl, xlrd, PyMuPDF, Pillow |
| Relationship analysis | NetworkX |
| Local AI integration | llama.cpp, GGUF model format |

## Repository layout

```text
CyberSleuth-AI/
├── backend/
│   ├── app/
│   │   ├── ai/
│   │   ├── api/
│   │   ├── intelligence/
│   │   ├── models/
│   │   └── services/
│   ├── alembic/
│   └── tests/
├── frontend/
│   └── src/
├── desktop/
├── data/
│   └── synthetic/
├── models/
├── docs/
├── scripts/
├── .env.example
└── README.md
```

## Development setup

The intended development environment is Windows with Python 3.12, Node.js, Electron and a local PostgreSQL installation.

### Prerequisites

- Windows 11
- Python 3.12
- Node.js and npm
- PostgreSQL 16
- Git

Optional OCR requires a local Tesseract installation and the appropriate language data. Live local AI inference requires a compatible `llama-cpp-python` installation and a configured GGUF model.

### Configure the environment

Start by creating a local environment file from the supplied template:

```powershell
copy .env.example .env
```

Configure the local database connection and required application secrets in `.env`. Do not commit credentials or private evidence.

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run database migrations using the project's Alembic configuration, then start the backend using the project's configured development entry point.

### Frontend

```powershell
cd frontend
npm.cmd install
npm.cmd test
npm.cmd run build
```

### Desktop

```powershell
cd desktop
npm.cmd install
npm.cmd run build
```

Use the repository's development scripts and environment documentation for the complete application startup sequence.

## Testing and verification

The M1–M5 implementation has been exercised through backend tests, frontend tests, desktop security tests and Electron workflow checks.

The latest independent M5 verification reported:

| Test area | Result |
|---|---:|
| Backend | 29 passed |
| Frontend | 12 passed |
| Desktop security | 2 passed |
| Electron M5 workflow | 4 screenshots captured |
| CDR/IPDR correlation probe | Verified |
| Cloud AI dependency/source scan | No cloud AI SDKs or external AI hosts found |

The verification environment used Python 3.15.0 and isolated SQLite. Python 3.12 execution and a live PostgreSQL 16 migration have not yet been verified.

A live Tesseract OCR run and live GGUF model inference also remain outstanding. These limitations should be considered when preparing a deployment or demonstration environment.

## Security and investigation limitations

- Access is separated by user role and case ownership.
- Investigation conversations are case-specific.
- Evidence content is treated as untrusted input.
- The application does not execute instructions embedded in imported evidence.
- There is no automatic cloud AI fallback.
- Findings distinguish direct evidence, analytical indicators and data gaps.
- Legal and investigative outputs must be reviewed by authorized personnel.

CyberSleuth AI does not claim access to official police or government databases. Its analysis is limited to the evidence made available to it.

## Project status

- **M1 — Foundation:** Completed
- **M2 — Authentication and workstation UI:** Completed
- **M3 — Case management, conversations and audit foundations:** Completed
- **M4 — Evidence scanning, integrity and structured processing:** Implemented and independently tested
- **M5 — Investigation intelligence, chat and relationship analysis:** Implemented and independently tested
- **M6 — Local AI runtime and deeper retrieval:** Further runtime and model verification required
- **M7 — Document generation and extended administration:** Planned
- **M8 — Final integration, packaging and release verification:** Planned

## License and data

No license grant should be assumed unless a license file is included in the repository. Model weights and private investigation evidence should not be committed to source control.

Use synthetic or lawfully obtained test data when developing and demonstrating the application.
