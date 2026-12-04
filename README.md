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
- **Database & Storage:** SQLite (`rk_fashion.db`, selected by `DATABASE_URL`), local persistent uploads (`backend/uploads/`) & PDFs (`backend/generated_pdfs/`)

---

## Environment Configuration

SQLite URLs such as `sqlite:///./rk_fashion.db` resolve relative to the repository root, independent of whether FastAPI is launched from the root or `backend/` directory.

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
On startup, FastAPI automatically creates the SQLite schema, adds any missing invoice WhatsApp metadata columns without replacing existing rows, seeds ~25 realistic demonstration products, variants, customers, suppliers, orders, quotations, purchase orders, and starts APScheduler monitoring.

The demo seeder tops up missing sample records on an existing catalog without replacing real records, and repeated starts do not duplicate samples. Product photos are stored locally under `backend/uploads/products/`; see `IMAGE_SOURCES.txt` in that folder for the source and license details.

### Owner accounts and email delivery

Owners can register at `/register` without administrator approval. Registration creates a separate business workspace and requires email verification before sign-in. Each new, empty owner workspace receives an isolated starter dataset with 25 clothing products, variant-level stock and pricing, product-specific photos, connected sales and billing, supplier offers and purchase orders, returns and exchanges, and a sample report with alerts. Existing owner accounts and records are not modified or reseeded. Business records, AI conversations, uploads, generated reports, and documents are scoped to the authenticated owner; legacy records are retained under the original seeded owner during startup migration.

The AI Agent continues to answer from live owner-scoped tools. Its generated Markdown and structured tool results are rendered as readable tables, product cards, metric cards, and status badges rather than exposing raw JSON or Markdown syntax.

Configure the following SMTP settings in `.env` to deliver verification and password-reset links. Registration will return an explicit service error until email delivery is configured.

```env
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=your_smtp_username
SMTP_PASSWORD=your_smtp_password
SMTP_FROM_EMAIL=accounts@example.com
SMTP_USE_TLS=true
FRONTEND_BASE_URL=http://localhost:5173
AUTH_TOKEN_EXPIRE_MINUTES=30
```

For Gmail, use `smtp.gmail.com`, port `587`, and TLS. Set `SMTP_USERNAME` and `SMTP_FROM_EMAIL` to the sending Gmail address, and use a Google App Password in `SMTP_PASSWORD` (enter its 16 characters without display spaces). The backend reads `.env` from the repository root; `.env.example` is only a template. Restart the backend after updating `.env`.

Local development keeps `FRONTEND_BASE_URL=http://localhost:5173`. No frontend deployment URL is configured in this repository. Do not use the local value for email links sent to users on other devices: set `FRONTEND_BASE_URL` in the production backend environment to the actual HTTPS origin assigned to the deployed frontend, with no trailing slash. Set `CORS_ORIGINS` to include that same frontend origin. For a separately hosted backend, set `VITE_API_BASE_URL` in the frontend build environment to the actual backend origin; alternatively, configure the frontend host to proxy `/api` to the backend. These settings are environment-specific, so local values remain unchanged.

The frontend already handles `/verify-email` with React Router and posts the query-string token to `/api/auth/verify-email`. Vite serves the app for direct nested routes in development. In production, configure the selected static host to serve `index.html` for `/verify-email` (an SPA fallback/rewrite) and to route `/api` to the backend. The hosting provider is not specified here, so no provider-specific rewrite file or deployment URL has been assumed.

To test from another device after deployment:
1. Configure the production backend’s `FRONTEND_BASE_URL` and `CORS_ORIGINS` with the actual frontend origin; configure the frontend’s `VITE_API_BASE_URL` if the backend is on a different origin.
2. Verify the frontend host’s `/verify-email` SPA fallback and backend `/api/auth/verify-email` routing.
3. Register with an email account you can access, open the email on the other device, and follow its link. The page should report success; then sign in from that device.
4. Confirm the owner’s `business_owners.is_email_verified` value is true in the configured SQLite database. The backend verifies the token hash and commits the owner update.

In production, use a unique high-entropy `JWT_SECRET_KEY`, serve the application over HTTPS, and configure the SMTP sender with your email provider. Keep real credentials only in deployment secrets or the ignored local `.env`; credential fields in `.env.example` are placeholders.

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
