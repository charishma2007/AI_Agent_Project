# RK Fashion World – Autonomous AI Business Agent

**Tagline:** *You Command. AI Executes.*

An exclusive, owner-only autonomous AI business operations web application built for **RK Fashion World**, a retail and wholesale clothing business. Instead of navigating traditional manual CRUD forms, the business owner issues natural-language instructions (English, Telugu, or Tenglish) and uploads clothing photos/documents to a **Central Tool-Calling AI Agent** powered by the Groq API.

---

## Core Architecture

```
Business Owner UI (React + Vite + Tailwind)
        │  SSE Stream / REST (JWT Owner Auth)
        ▼
Central AI Agent API (FastAPI)
        │  Native Tool Calling + Multi-Step Loop
        ▼
Groq LLM (Tool Selection & Intent Understanding)
        │
        ▼
Validated Business Services (Python + Deterministic Pricing & Stock Rules)
        │  Awaiting Approval -> Owner Confirm/Cancel -> Atomic Transaction
        ▼
SQLite Relational Database + ReportLab PDFs + APScheduler Proactive Monitoring
```

### Strict Scope
- **Single Role:** Business Owner only (`role = owner`).
- **Zero Customer-Facing Pages:** No customer login, registration, shopping catalog, cart, or checkout.
- **Zero Manual Operation Forms:** All inventory updates, product creation, orders, quotations, invoices, payments, supplier POs, stock receipts, returns, exchanges, and rule changes execute via the Central AI Agent.

---

## Features & 7 Connected Modules

1. **AI Command Center** — Conversational workspace, image & document attachments, live backend execution stage progress, interactive confirmation cards, downloadable PDFs/CSVs, quick-action triggers, live KPIs, 7-day Retail vs Wholesale chart, and proactive AI insights.
2. **Inventory & Stock** — Size-wise and colour-wise variant tracking, low-stock & out-of-stock indicators, transaction ledger, and unsold aging.
3. **Products & Collections** — Grid & table catalog with local fashion visuals, multi-variant creation via AI, collection grouping, and bulk price updates.
4. **Orders & Internal Customers** — Retail and wholesale orders, internal customer directory, purchase history, and one-approval order + invoice automation.
5. **Pricing, Quotations & Billing** — Deterministic Retail/Wholesale pricing, configurable bulk discount tiers (`5%` for ≥25 units, `10%` for ≥75 units), MOQ checks, PDF quotations & invoices, payment recording, and outstanding balance tracking.
6. **Suppliers & Restocking** — Supplier comparison, automated restock planning, purchase order PDFs, and verified physical stock receipts.
7. **Returns & Exchanges** — Policy-window validation, resellable vs damaged condition handling, price difference computation, and receipt PDFs.
8. **Reports & Automatic Alerts** — Daily/Weekly/Monthly analytics, 90-day unsold inventory analysis, PDF/CSV business reports, and APScheduler background monitoring.
9. **AI Activity History** — Complete audit trail with category/status/automatic filters and before/after state inspection.

---

## Technology Stack

- **Frontend:** React 18, Vite, Tailwind CSS, React Router, Lucide Icons, Recharts
- **Backend:** Python 3.13, FastAPI, Pydantic, SQLAlchemy 2, APScheduler, ReportLab, PyJWT, bcrypt
- **AI Agent:** Groq API native function calling (`llama-3.3-70b-versatile` + optional vision model `meta-llama/llama-4-scout-17b-16e-instruct`)
- **Database & Storage:** SQLite (`backend/rk_fashion.db`), local persistent uploads (`backend/uploads/`) & PDFs (`backend/generated_pdfs/`)

---

## Environment Configuration

1. Copy `.env.example` to `.env` in the project root:
   ```bash
   cp .env.example .env
   ```
2. Set your Groq API key in `.env`:
   ```env
   GROQ_API_KEY=gsk_your_real_groq_api_key
   GROQ_MODEL=openai/gpt-oss-120b
   GROQ_VISION_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
   ```
   > **Note:** If `GROQ_API_KEY` is missing or invalid, the AI Agent returns an explicit error and never simulates fake success or mutates the database.

---

## Setup & Running Locally

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
On startup, FastAPI automatically creates the SQLite schema, seeds ~25 realistic demonstration products, variants, customers, suppliers, orders, quotations, purchase orders, and starts APScheduler monitoring.

### 2. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Demo Owner Login Credentials

- **Email / Username:** `owner@rkfashionworld.com` (or `rkowner`)
- **Password:** `RKFashion@2026`

*(All seeded catalog/order/supplier records are labelled as demonstration data.)*

---

## Example AI Commands Across All 7 Modules

1. **Inventory:** `"Add 20 XL blue cotton shirts to inventory."` / `"20 XL blue cotton shirts stock add cheyyi"` (Tenglish)
2. **Products:** *(Attach an image)* `"Add this blue cotton shirt in M, L and XL sizes with 20 pieces each. Retail price ₹799, wholesale price ₹450, purchase cost ₹300."`
3. **Orders:** `"Create an order for Ramesh for 10 XL blue cotton shirts and generate the invoice."`
4. **Pricing & Billing:** `"Generate a wholesale quotation for Sri Garments for 50 Embroidered Anarkali Sets."` → `"Change the quantity to 40."` → `"Confirm it."` → `"Convert this into an order."`
5. **Suppliers & Restocking:** `"Check all low-stock shirts, compare suppliers, and prepare a purchase order for the required quantities."` / `"Received all 50 shirts from purchase order PO-1001."`
6. **Returns & Exchanges:** `"Ramesh purchased an L-size blue cotton shirt on ORD-1025. Exchange it with XL size."`
7. **Reports & Rules:** `"Generate today's complete business report."` / `"Change the default low-stock threshold to 5 units."`

---

## Functional Testing

Run the automated backend functional test suite (covers Tests 1–15):
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_agent_and_modules.py -v
```
Build verification for the frontend:
```powershell
npm run build --prefix frontend
```
