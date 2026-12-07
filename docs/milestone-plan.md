# CyberSleuth AI — 8-Milestone Development Plan

Each milestone is verified by automated tests and explicit acceptance checks before proceeding to the next.

| Milestone | Title | Core Deliverables | Exit Criteria |
|---|---|---|---|
| **1** | **Foundation** | Repo setup, architecture docs, folder structure, SQLAlchemy models & Alembic initial migration, design system tokens & UI primitives, Electron shell skeleton | Backend foundation tests pass, Frontend build & component tests pass, Electron TypeScript compiles cleanly |
| **2** | **Authentication & UI** | `bcrypt` auth, session management, 30-min inactivity lock, backend RBAC, Login / Lock / Unauthorized screens, IO Command Centre, Admin Dashboard, sidebar navigation | Auth & RBAC integration tests pass (Admin blocked from IO endpoints & vice versa); real DB states rendered |
| **3** | **Case Management** | Create/view/update/close/reopen cases, one manual evidence folder per case (native Electron folder picker), case activity log, strict case isolation | Cross-case isolation tests pass; activity history logged accurately |
| **4** | **Evidence Processing** | Read-only folder scanner, format classification + IO confirmation/override, subset selection, SHA-256 pre-parse hashing, CDR/IPDR/CAF/Bank parsers, optional OCR, import/rejection summary | Parser & SHA-256 tests pass on synthetic messy CSV/XLSX/PDF files; zero silent record drops |
| **5** | **Intelligence** | Contact pattern engine, financial anomaly engine, cross-record correlation with ambiguity warnings, unified timeline, NetworkX + interactive frontend graph | Analytical unit tests pass; every edge traces back to source record IDs |
| **6** | **Local AI** | `llama.cpp` offline runtime, case-scoped evidence retrieval, bilingual Tamil/English chat, deterministic numeric delegation, source citations, missing-data refusal, investigation & advisory legal guidance | AI guardrail tests pass (no hallucinated phone numbers/amounts, Tamil & English verified, offline mode verified) |
| **7** | **Documents & Admin** | PDF (ReportLab) & DOCX (`python-docx`) report/letter/email generators with version history & mandatory field checks, append-only audit viewer/export, reviewable data anonymisation, model SHA-256 management | Document generation & anonymisation tests pass; audit immutability verified |
| **8** | **Finalization** | Full integration & security test suite, 100k-row CDR benchmark on local hardware, network-disconnected offline verification, Windows desktop packaging, hackathon demo dataset & runbook | All tests green, measured benchmark documented, offline Electron package verified |
