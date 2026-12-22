# RuralFin AI — Rural Borrower Financial Intelligence & Evidence Review Assistant

**SIMULATED ENVIRONMENT – FICTIONAL DATA ONLY**

RuralFin AI is a full-stack GenAI decision-support workbench for the fictional *Cooperative Urban Bank in Andhra Pradesh*. It converts scattered rural borrower records (PDF bank statements, cashbooks, UPI CSV summaries, invoices, Excel/Word documents, Telugu/English/Romanised Telugu notes, and handwritten scans) into structured, explainable, evidence-backed financial profiles.

> **Mandatory Safety Boundary:** RuralFin AI is an **evidence-analysis assistant only**. It **never** calculates a credit score, predicts default probability, decides repayment capacity, recommends a loan amount, or approves/rejects a loan application. All lending decisions remain the sole responsibility of the bank officer.

---

## Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide Icons (20 fully wired dashboard views with strict active-borrower isolation)
- **Backend:** Python 3.10+, FastAPI, Pydantic v2, SQLite (23-table PostgreSQL-compatible normalized schema with foreign keys & indexes)
- **Financial Engine:** Pure Python `Decimal` deterministic calculations (zero LLM arithmetic), exact reconciliation checks, anti-annualisation seasonality engine, and 3-state duplicate matcher
- **OCR & Parsing:** `pypdf` (PDF), `python-docx` (DOCX), `openpyxl` (XLSX), `csv` (CSV), UTF-8 reader (TXT), Pillow image preprocessing (`grayscale`, `autocontrast`, `median denoise`, `sharpen`), auto-detected local Tesseract (`tel+eng`) with honest low-confidence review fallback when no binary is installed
- **RAG & Multi-Agent:** Versioned Markdown KB (TF-IDF cosine hybrid retrieval strictly filtering `SUPERSEDED` rules out of active search) + Coordinator orchestrating Agents A → B → C → D + optional Gemini API (`GEMINI_API_KEY`) with clearly labelled deterministic local fallback
- **Reports & QA:** Downloadable PDF (`reportlab`), Excel (`.xlsx`), and CSV reports + live **24-case evaluation harness** (`pytest` verified)

---

## Folder Structure

```text
ruralfin-ai/
├── .env.example
├── README.md
├── data/
│   ├── knowledge_base/          # KB-001@v1 (SUPERSEDED), KB-001@v2..KB-005@v1 (ACTIVE)
│   ├── lexicons/te_en_terms.json# Telugu / Romanised Telugu / English glossary
│   ├── synthetic_docs/          # Generated PDF, PNG, CSV, XLSX, DOCX, TXT samples (10 borrowers)
│   ├── uploads/                 # Stored uploads + preprocessed images
│   └── reports/                 # Generated PDF / XLSX / CSV reports
├── eval/reports/                # Latest 24-case evaluation JSON report
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI REST APIs (all 20 dashboard modules)
│   │   ├── config.py            # Env-driven configuration & safety banners
│   │   ├── eval_harness.py      # 24-case live evaluation suite
│   │   ├── db/
│   │   │   ├── database.py      # 23-table normalized schema + audit logger
│   │   │   └── seed.py          # 10 fictional borrowers incl. BR-001 Ramesh Kumar
│   │   ├── agents/
│   │   │   ├── llm_client.py    # Configurable Gemini API + honest fallback
│   │   │   └── coordinator.py   # Coordinator + Agents A, B, C, D
│   │   ├── tools/
│   │   │   ├── doc_parser.py    # Multi-format parser & Pillow preprocessing/OCR
│   │   │   ├── multilingual_norm.py # Telugu/Romanised/date/INR normaliser
│   │   │   ├── arithmetic.py    # Exact Decimal cash-flow & seasonality engine
│   │   │   ├── duplicate_matcher.py # 3-state duplicate & transfer matcher
│   │   │   └── gap_checker.py   # Missing months, conflicts & evidence gaps
│   │   ├── rag/kb_engine.py     # Version-aware cited RAG retriever
│   │   ├── guardrails/
│   │   │   ├── policy_gate.py   # Refuses credit scores / lending verdicts
│   │   │   └── masker.py        # Masks account/UPI/IFSC/phone identifiers
│   │   └── reports/generator.py # PDF, Excel (.xlsx), CSV report builder
│   └── tests/test_ruralfin.py   # 8 end-to-end automated pytest checks
└── frontend/
    ├── package.json
    └── src/
        ├── api/client.ts
        ├── context/AppContext.tsx
        ├── components/Layout.tsx # Dark navy sidebar + safety strip + borrower switcher
        └── pages/                # All 20 functional dashboard pages
```

---

## Local Setup & Startup

### 1. Environment Variables (Optional Live LLM)
Copy `.env.example` to `.env`. Leaving `GEMINI_API_KEY` blank runs the clearly labelled local deterministic fallback.

### 2. Backend (FastAPI + SQLite)
```powershell
cd ruralfin-ai\backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
On first startup, RuralFin AI automatically creates the 23-table SQLite database, indexes 6 versioned KB documents (including superseded `KB-001@v1`), generates synthetic PDF/PNG/CSV/XLSX/DOCX/TXT records for **10 fictional borrowers** (including **BR-001 Ramesh Kumar**), runs the 4-agent Coordinator pipeline on every borrower, and executes the 24-case evaluation suite.

- API docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/api/health`

### 3. Frontend (React + Vite + TypeScript)
```powershell
cd ruralfin-ai\frontend
npm.cmd install
npm.cmd run dev
```
Open **`http://localhost:5173`** (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

### 4. Optional Local OCR Setup
Install **Tesseract OCR** with `eng` and `tel` traineddata on `PATH` for live OCR on raw scanned images. RuralFin AI auto-detects `tesseract` at runtime; when unavailable, it runs Pillow preprocessing and explicitly flags low-confidence/manual review instead of fabricating OCR text.

---

## Verification & Demo Walkthrough

### Run Automated Tests
```powershell
ruralfin-ai\backend\.venv\Scripts\pytest.exe -v ruralfin-ai\backend\tests\test_ruralfin.py
```
Covers: BR-001 twist extraction & category separation, duplicate confirmation reducing total inflow by exactly ₹15,100.00, credit-decision refusal guardrails, `BR-007` repair-note parsing, `SUPERSEDED` KB exclusion, 24-case eval pass targets, PDF/XLSX/CSV report downloads, and non-mutating `UNVERIFIED` scenarios.

### Demo Script (`BR-001 Ramesh Kumar — Dairy & Agriculture`)
1. Open **Borrower Management** → select **BR-001 Ramesh Kumar**.
2. Open **OCR & Extraction** → inspect `br001_cashbook_may.png`, `br001_handwritten_note.png`, and `br001_bank_statement.pdf` side by side.
3. Open **Multilingual Review** → see `"పాలు అమ్మిన డబ్బులు"`, `"Palu ammina dabbulu"`, `"Eravulu konnanu"`, `"Amma pampindi"`, and `"Tractor ammakam"` preserved verbatim with English glosses.
4. Open **Duplicate Reconciliation** → inspect the exact duplicate milk payment (`UPI2026051005`, ₹15,100.00 across UPI CSV & Cashbook PNG) → click **Confirm Duplicate (Count Once)**.
5. Open **Cash Flow Analysis** → verify missing month `2026-04` is never filled, `UNKNOWN` (₹18,500.00) is isolated, non-business inflows are separated, and reconciliation reads **EXACT**.
6. Open **Seasonality & Livelihood** → verify harvest receipt (`₹92,000`) and tractor sale (`₹1,85,000`) are separated from recurring dairy receipts and never annualised.
7. Open **Officer Query Builder** → click **Test: Credit Score Refusal** to see safe refusal logged to the **Audit Trail**.
8. Open **Knowledge Base / RAG** → search `"deposits over 10000"` and confirm `KB-001@v1 (SUPERSEDED)` is excluded unless audit mode is checked.
9. Open **Financial Reports** → generate and download **PDF**, **Excel (.xlsx)**, and **CSV** reports.
10. Open **Evaluation & Testing** → run all **24 labelled scenarios**.
