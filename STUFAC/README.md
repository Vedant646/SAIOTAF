# SAIOTAF — Semantic-Aware Intelligent Opportunity & Talent Alignment Framework

A full-stack academic placement and opportunity-matching platform with **Student**, **Faculty / T&P**, and **Super Admin** portals, powered by **Django REST Framework**, **React 19 + Vite**, and local **Sentence-BERT (`all-MiniLM-L6-v2`)** semantic ranking.

> **Portfolio Note:** Screenshots, live demo URLs, and fictional demo accounts are intended to run against seeded synthetic data (`seed_demo_data`) — never commit `.env` secrets, uploaded resumes (`media/`), or local databases containing real student records.

---

## Key Features

### Student Portal (`/`)
- Institutional registration (`@raisoni.net`) gated by faculty approval before sign-in.
- Profile management (academic details, CGPA, LinkedIn, GitHub, bio) synced with faculty verification records.
- PDF/DOCX resume upload (size & ZIP-expansion validated) with boundary-aware skill extraction (avoids false matches like `Java` ↔ `JavaScript` or `C` ↔ `C++`).
- **AI Career Advisor & Recommendations:** blends local Sentence-BERT (`all-MiniLM-L6-v2`) semantic similarity with exact case-insensitive required-skill coverage, showing matched skills, missing-skill gaps, upskilling links, duration, and deadline.
- **Placement Readiness Score:** transparent weighted calculation — résumé evidence (40%), distinct skills (35%), and application activity (25%).
- End-to-end application tracker, persistent notifications, and read-only faculty-issued certificates.

### Faculty / T&P Portal (`/faculty/login`)
- Role-based JWT login (with optional TOTP MFA via `django-otp`) and admin-activated signup (`MODERATOR` default).
- Student verification queue (approve/reject/flag + single-use 15-minute password-setup tokens).
- Live application review stream with department, session, and term filtering.
- Partner organization directory (create/edit/verify/reject/suspend).
- Opportunity management (create, approve/reject, delete, **bulk CSV import**).
- Database-backed certificate issuance & verification (resolves student roll numbers/emails to UUIDs).
- Placement analytics dashboard (live funnel & real per-student cohort skill-gap chart) + downloadable **PDF (ReportLab)** and **Excel (OpenPyXL)** accreditation reports.
- Audit log entries (`AuditLogEntry`) written for mutating verification, organization, opportunity, certificate, and export actions.

### Super Admin Console (`/login/admin`)
- Protected by server-configured `ADMIN_SECRET_KEY` (constant-time check) and password-hash-bound JWTs (password resets immediately revoke existing admin sessions).
- Live system telemetry across students, faculty, opportunities, applications, and pending verifications.
- Universal user directory with prefixed IDs (`STU-` / `FAC-`) for safe suspend/activate/delete actions.
- Override controls for pending organizations and opportunities (student access approvals always remain faculty-reviewed).

---

## Tech Stack

- **Frontend:** React 19, Vite 8, React Router 7, Axios, Bootstrap 5, Recharts, Lucide React
- **Backend:** Python 3.10–3.13, Django 5/6, Django REST Framework, SimpleJWT, `django-otp`, `django-cors-headers`, WhiteNoise
- **AI / NLP:** `sentence-transformers` (`all-MiniLM-L6-v2`, CPU, `local_files_only=True`), `pypdf`, `python-docx`
- **Reports & Storage:** ReportLab (PDF), OpenPyXL (XLSX), unified Django ORM across SQLite (local default), PostgreSQL (`DATABASE_URL`, e.g. Supabase), or MySQL; Supabase private Storage REST API (with signed URLs) for resumes & certificates, falling back to local `MEDIA_ROOT` offline.

---

## Local Quick Start

### Prerequisites
- Python 3.10+ (add to `PATH`)
- Node.js 18+ (LTS)

### 1. Backend Setup
```bash
cd STUFAC/backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `STUFAC/.env.example` to `STUFAC/backend/.env` and replace the placeholder secrets:
```ini
DJANGO_DEBUG=true
DJANGO_SECRET_KEY=replace-with-a-long-random-secret-key
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
USE_SQLITE=true
SAIOTAF_SQLITE_DB=saiotaf.sqlite3
ADMIN_SECRET_KEY=replace-with-a-private-admin-access-key
```

Run migrations and seed **fictional demo data** (safe and idempotent — does not touch existing records):
```bash
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver 8000
```

> **Local AI model (`all-MiniLM-L6-v2`):** Place the model files under `STUFAC/backend/models/all-MiniLM-L6-v2` (or set `SAIOTAF_MODEL_DIR`). The backend loads the model with `local_files_only=True` for deterministic offline inference.

### 2. Frontend Setup
```bash
cd STUFAC/student-dashboard
npm install --legacy-peer-deps
npm run dev
```

Open `http://localhost:5173` (optionally set `VITE_BACKEND_ORIGIN` in `STUFAC/student-dashboard/.env`).

---

## Fictional Demo Accounts (After Running `seed_demo_data`)

These synthetic accounts are safe for recruiter walkthroughs and grant **no administrative or `is_staff` privileges** by default (`SEED_DEMO_ADMIN=false`). You can override defaults with `DEMO_STUDENT_PASSWORD` and `DEMO_FACULTY_PASSWORD`.

| Portal | Route | Identifier | Default Demo Password | Role / State |
| :--- | :--- | :--- | :--- | :--- |
| **Student** | `/` | `student.demo@raisoni.net` | `DemoStudent!2026` | Approved (resume, skills, apps, cert) |
| **Student** | `/` | `meera.demo@raisoni.net` | `DemoStudent!2026` | Approved (frontend profile) |
| **Student** | `/` | `rohan.demo@raisoni.net` | `DemoStudent!2026` | Pending faculty approval |
| **Faculty** | `/faculty/login` | `FAC-DEMO-01` | `DemoFaculty!2026` | `MODERATOR` (non-admin, `is_staff=False`) |
| **Faculty** | `/faculty/login` | `FAC-DEMO-02` | `DemoFaculty!2026` | `MODERATOR` (non-admin, `is_staff=False`) |

> Admin accounts are **not** seeded by default. For isolated local admin testing only, set `SEED_DEMO_ADMIN=true` and `DEMO_ADMIN_PASSWORD` before running `seed_demo_data`.

---

## Testing & Verification

```bash
# Backend checks & tests
cd STUFAC/backend
python manage.py check
python manage.py test api --verbosity=2

# Frontend lint & production build
cd STUFAC/student-dashboard
npm run lint
npm run build
```

---

## Public Deployment (₹0 Architecture & Setup)

See [DEPLOYMENT.md](DEPLOYMENT.md) for the complete guide, verified free-tier limits, and Supabase Storage setup.
- **Frontend:** Deploy `STUFAC/student-dashboard` on **Vercel** (`vercel.json` is preconfigured for Vite SPA routing) with `VITE_BACKEND_ORIGIN`.
- **Database & File Storage:** **Supabase** PostgreSQL (`DATABASE_URL` with `?sslmode=require`) + private Storage bucket (`saiotaf-files` via `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY`).
- **Backend + ML Container:** Deploy `STUFAC/backend/Dockerfile` (non-root UID `1000`, CPU-only PyTorch, offline `all-MiniLM-L6-v2`). Note that creating *new* Docker Spaces on Hugging Face personal free accounts generally requires PRO ($9/mo) — check [DEPLOYMENT.md](DEPLOYMENT.md) for strict ₹0 caveats and alternatives.

---

## Repository Hygiene & Security Notes

- `.gitignore` excludes `.env`, `*.sqlite3`, `*.db`, `media/`, `models/`, `staticfiles/`, and `*.zip` so secrets, real resumes, and large model weights are never pushed to GitHub.
- Student passwords use Django's hashers and session tokens bind to the password hash, so resets invalidate old sessions. Same for Admin JWTs.
- Student access requires active faculty review and cannot be bypassed via admin overrides.
