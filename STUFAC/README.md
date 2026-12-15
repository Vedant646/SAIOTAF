# SAIOTAF — Project Documentation & Setup

A final-year IT engineering project built to connect students, faculty placement coordinators, and partner organizations using **React**, **Django REST Framework**, **PostgreSQL**, and **Sentence-BERT (`all-MiniLM-L6-v2`)**.

---

## Features Implemented

### Student Portal (`/`)
- Registration with `@raisoni.net` validation; login stays gated until a faculty coordinator approves the request.
- Student profile form synced with faculty verification records.
- PDF/DOCX resume upload (max 5 MB, ZIP-bomb check for `.docx`) using `pypdf` and `python-docx`.
- Word-boundary skill extraction + manual skill tagging.
- **Hybrid AI Recommendations:** ranks approved opportunities by blending `50%` exact case-insensitive skill coverage and `50%` semantic cosine similarity from `all-MiniLM-L6-v2` (quantized ONNX INT8 in production, with PyTorch, HF Inference API, and TF-IDF cosine fallbacks).
- **Readiness Score:** calculated from resume evidence (`40%`), distinct skills (`35%`), and application count (`25%`).
- Application status tracker, notifications, and read-only faculty-verified certificates.

### Faculty / T&P Portal (`/faculty/login`)
- JWT login (`SimpleJWT`) with optional TOTP MFA (`django-otp`).
- Student verification queue with single-use 15-minute password-setup tokens.
- Live application review table with department, session, and term filtering.
- Partner organization directory, opportunity CRUD + bulk CSV import, and certificate upload/verification.
- Live funnel & cohort skill-gap charts + downloadable PDF (`reportlab`) and Excel (`openpyxl`) reports.
- Audit log entries (`AuditLogEntry`) saved for verification and approval actions.

### Admin Portal (`/login/admin`)
- Protected by server-configured `ADMIN_SECRET_KEY` (constant-time check) and `is_staff=True`.
- System counts overview, student/faculty suspend/activate/delete actions (`STU-*` / `FAC-*`), and organization/opportunity overrides. Student verification approvals remain restricted to faculty.

---

## Local Setup

### 1. Backend
```bash
cd STUFAC/backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements-render.txt
```

Copy `STUFAC/.env.example` to `STUFAC/backend/.env` and set your local secrets (`DJANGO_SECRET_KEY`, `ADMIN_SECRET_KEY`, `USE_SQLITE=true`).

```bash
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver 8000
```

> **Model files:** Place `all-MiniLM-L6-v2` (`tokenizer.json` + `onnx/model_quint8_avx2.onnx` or `onnx/model_qint8_arm64.onnx`) under `STUFAC/backend/models/all-MiniLM-L6-v2` (or run `build.sh` which fetches them automatically).

### 2. Frontend
```bash
cd STUFAC/student-dashboard
npm install --legacy-peer-deps
npm run dev
```

Open `http://localhost:5173`. Set `VITE_BACKEND_ORIGIN` in `STUFAC/student-dashboard/.env` if your backend runs on a different host.

---

## Fictional Demo Accounts (`seed_demo_data`)

Demo accounts are synthetic and have **no administrative (`is_staff`) privileges** (`SEED_DEMO_ADMIN=false` by default):

| Portal | Route | Identifier | Password | State |
| :--- | :--- | :--- | :--- | :--- |
| **Student** | `/` | `student.demo@raisoni.net` | `DemoStudent!2026` | Approved (resume, skills, apps, cert) |
| **Student** | `/` | `meera.demo@raisoni.net` | `DemoStudent!2026` | Approved |
| **Student** | `/` | `rohan.demo@raisoni.net` | `DemoStudent!2026` | Pending faculty approval |
| **Faculty** | `/faculty/login` | `FAC-DEMO-01` | `DemoFaculty!2026` | `MODERATOR` (`is_staff=False`) |
| **Faculty** | `/faculty/login` | `FAC-DEMO-02` | `DemoFaculty!2026` | `MODERATOR` (`is_staff=False`) |

---

## Tests & Build Checks

```bash
cd STUFAC/backend
python manage.py check
python manage.py test api --verbosity=2

cd ../student-dashboard
npm run lint
npm run build
```

---

## Deployment Notes

See [DEPLOYMENT.md](DEPLOYMENT.md) for Vercel, Render (`render.yaml` + `requirements-render.txt`), Supabase PostgreSQL + private Storage (`saiotaf-files`), and Oracle Cloud ARM64 (`Dockerfile.oracle-arm64`) setup.
