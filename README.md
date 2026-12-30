# VidyaSetu — Govt School Students Awareness & Connected E-Library Portal

A web application built with **HTML / CSS / Vanilla JavaScript**, **Python (FastAPI)**, and **Supabase (PostgreSQL)** combining:

1. **Government School Students Awareness Hub**: Searchable portal covering central & state scholarships (`NMMS`, `NSP Pre/Post-Matric`, `PM YASASVI`), free learning platforms (`DIKSHA`, `NCERT ePathshala`, `SWAYAM/NPTEL`, `NDLI`), STEM innovation grants (`INSPIRE-MANAK`, `Atal Tinkering Labs`), cyber safety, and post-SSLC career guidance.
2. **Connected Main Library & QR Circulation Desk**: Physical library catalog backed by a 9-table normalized SQL schema (`v_available_books`, `fn_sync_copy_stock()` trigger), Open Library catalog enrichment, on-demand Google Books live preview, client-side printable/PNG QR stickers, and webcam + local PNG file QR scanning (`html5-qrcode`).
3. **Cache-First Federated Open-Access E-Library**: Queries `digital_resources` first and fans out on cache misses to **OpenAlex**, **DOAB (OAPEN)**, and **Gutendex** (with an in-browser text reader proxy), alongside deep-links for **DIKSHA**, **NCERT**, **NDLI**, and **SWAYAM/NPTEL**.
4. **SQL & Library Management Dashboard**: Live KPIs, `v_branch_inventory`, `v_overdue_loans`, `GROUP BY / HAVING` frequent-borrower analytics, and record creation forms.

---

## Project Structure

```text
Mini project/
├── .env.example
├── requirements.txt
├── sql/
│   ├── schema_supabase.sql    # PostgreSQL DDL (9 tables, 4 views, stock trigger, RPCs)
│   ├── seed_supabase.sql      # Seed records (>= 6 rows per table)
│   └── schema_sqlite.sql      # Local SQLite fallback schema (used when .env has no Supabase keys)
│   └── seed_sqlite.sql        # Local SQLite seed data
├── backend/
│   ├── config.py              # Environment config & DB mode detection
│   ├── db.py                  # Unified repository (Postgres / Supabase REST / SQLite demo)
│   ├── main.py                # FastAPI entrypoint & /health endpoint
│   ├── models.py              # Pydantic request schemas
│   ├── routers/               # awareness, books, resources, lending, analytics
│   └── services/              # open_library, openalex, doab, gutendex, google_books
└── frontend/
    ├── index.html
    ├── css/styles.css
    └── js/                    # api.js, qr.js, app.js
```

---

## Setup Instructions

### 1. Install Python 3.11+ & Dependencies

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure `.env` (Supabase & External API Keys)

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

#### Database (Supabase)
- **Option A (Recommended): Direct PostgreSQL Connection String**
  1. In Supabase Dashboard -> **Project Settings -> Database -> Connection string (URI)**, copy the Postgres URI and set `DATABASE_URL` in `.env`.
  2. On first startup, FastAPI automatically checks if the tables exist and executes `sql/schema_supabase.sql` and `sql/seed_supabase.sql` if needed.
- **Option B: Supabase Project URL & API Key**
  1. In Supabase Dashboard -> **Project Settings -> API**, copy Project URL (`SUPABASE_URL`) and your secret key (`SUPABASE_KEY` — supports both `sb_secret_...` keys and legacy `service_role` JWTs) into `.env`.
  2. Open **Supabase SQL Editor**, paste and run `sql/schema_supabase.sql`, then run `sql/seed_supabase.sql`.

*(If neither `DATABASE_URL` nor `SUPABASE_URL`/`SUPABASE_KEY` is set and `ALLOW_SQLITE_DEMO_FALLBACK=true`, the app automatically uses a local SQLite demo database in `data/demo_library.db` so you can preview the UI immediately.)*

#### External E-Library API Keys (Optional / Recommended)
- **`OPENALEX_API_KEY`**: Free key from [OpenAlex Account Settings](https://openalex.org/settings/api) ($1/day at 30 req/s; keyless fallback gets $0.10/day at 10 req/s).
- **`GOOGLE_BOOKS_API_KEY`**: API key from Google Cloud Console restricted to **Books API** (required for live book descriptions/previews when viewing book details; keyless calls return HTTP 429).
- **Open Library, DOAB, Gutendex**: No API key required.

### 3. Run the Application

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in a desktop/laptop browser.
Health check endpoint: **http://127.0.0.1:8000/health**.

---

## Deploying to Render (Permanent Cloud Hosting)

1. Push this project to a GitHub repository (make sure `.env` is **not** committed — it is already in `.gitignore`).
2. In **Render Dashboard** -> **New** -> **Blueprint** (or **Web Service**), connect your GitHub repo. Render automatically reads `render.yaml`.
3. Set these environment variables in Render -> **Environment**:
   - `SUPABASE_URL`
   - `SUPABASE_KEY`
   - `GOOGLE_BOOKS_API_KEY` *(optional)*
   - `OPENALEX_API_KEY` *(optional)*
   - `AUTH_SECRET` *(any random secret string for signing login tokens)*
4. Deploy and open `/health` a minute before your presentation so the free instance is warm.

*(Alternative: the included `Dockerfile` and `Procfile` work directly on Railway, Fly.io, or any container host.)*
