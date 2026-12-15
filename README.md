# SAIOTAF — Student Opportunity & Talent Alignment Framework

A full-stack campus placement and internship matching web application built with **React**, **Django REST Framework**, **PostgreSQL (Supabase)**, and **Sentence-BERT (`all-MiniLM-L6-v2`)**.

Instead of matching students and internships only by keywords, SAIOTAF parses skills from uploaded PDF/DOCX resumes, computes semantic similarity between a student's profile and approved listings, and highlights missing skills to learn.

- **Live Website:** https://saiotaf.vercel.app
- **Live Backend API:** https://saiotaf-backend.onrender.com
- **Detailed Setup & API Docs:** [STUFAC/README.md](STUFAC/README.md)
- **Cloud Deployment Guide:** [STUFAC/DEPLOYMENT.md](STUFAC/DEPLOYMENT.md)

---

## What It Does

1. **Student Portal (`/`)**
   - College email signup (`@raisoni.net`), approved by faculty before first login.
   - Profile editor (academic details, CGPA, LinkedIn, GitHub, bio).
   - PDF/DOCX resume upload with regex word-boundary skill extraction (so `C` does not match `C++` and `Java` does not match `JavaScript`) plus manual skill tags.
   - Hybrid AI job recommendations (`50%` exact skill coverage + `50%` semantic similarity using Sentence-BERT `all-MiniLM-L6-v2`).
   - Readiness score breakdown, application tracker, notifications, and verified certificates.

2. **Faculty / T&P Portal (`/faculty/login`)**
   - Review and approve/reject/flag student registrations (with 15-minute single-use password setup tokens).
   - Manage partner companies/NGOs, post or approve opportunities (including CSV bulk import), and update student application statuses.
   - Issue and verify student certificates, view funnel & skill-gap charts, and export PDF (ReportLab) or Excel (OpenPyXL) reports.

3. **Admin Portal (`/login/admin`)**
   - Protected by a server-side `ADMIN_SECRET_KEY` environment variable and `is_staff` check for viewing system counts, suspending/activating accounts, and overriding pending organization/opportunity approvals.

---

## Tech Stack

- **Frontend:** React 19, Vite 8, React Router 7, Axios, Bootstrap 5, Recharts, Lucide React (`STUFAC/student-dashboard`)
- **Backend:** Python 3.11, Django, Django REST Framework, SimpleJWT, Gunicorn (`STUFAC/backend`)
- **AI / NLP:** `all-MiniLM-L6-v2` via quantized ONNX Runtime (`onnxruntime` + `tokenizers` + `numpy`, no PyTorch needed in production), with PyTorch `sentence-transformers`, Hugging Face Inference API, and TF-IDF cosine similarity fallbacks
- **Database & File Storage:** Unified Django ORM on PostgreSQL (Supabase in production, SQLite locally); private Supabase Storage (`saiotaf-files`) with 1-hour signed download links

---

## Run Locally

```bash
# 1. Backend
cd STUFAC/backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements-render.txt   # or requirements.txt for full PyTorch
cp ../.env.example .env                 # set DJANGO_SECRET_KEY and ADMIN_SECRET_KEY
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver 8000

# 2. Frontend (new terminal)
cd STUFAC/student-dashboard
npm install --legacy-peer-deps
npm run dev
```

## Demo Accounts (Fictional Test Data)

| Portal | Route | Login ID | Password |
| :--- | :--- | :--- | :--- |
| **Student (Approved)** | `/` | `student.demo@raisoni.net` | `DemoStudent!2026` |
| **Student (Approved)** | `/` | `meera.demo@raisoni.net` | `DemoStudent!2026` |
| **Faculty (Moderator)** | `/faculty/login` | `FAC-DEMO-01` | `DemoFaculty!2026` |

## Tests

```bash
cd STUFAC/backend
python manage.py check
python manage.py test api --verbosity=2

cd ../student-dashboard
npm run lint
npm run build
```
