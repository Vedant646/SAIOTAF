# SAIOTAF — Semantic-Aware Intelligent Opportunity & Talent Alignment Framework

A full-stack academic placement and opportunity-matching platform with **Student**, **Faculty / T&P**, and **Super Admin** portals, powered by **Django REST Framework**, **React 19 + Vite**, and local **Sentence-BERT (`all-MiniLM-L6-v2`)** semantic ranking.

## Documentation

- **[Full Project README & Local Setup](STUFAC/README.md)** — architecture, features, API/test commands, and fictional demo accounts.
- **[Deployment & ₹0 Hosting Guide](STUFAC/DEPLOYMENT.md)** — Vercel, Supabase PostgreSQL + private Storage (`saiotaf-files`), Docker setup, and free-tier limits.
- **[Product Requirements (PRD)](STUFAC/PRD.md)** — functional and non-functional requirements.

## Tech Stack

- **Frontend:** React 19, Vite 8, React Router 7, Axios, Bootstrap 5, Recharts, Lucide React (`STUFAC/student-dashboard`)
- **Backend:** Django, Django REST Framework, SimpleJWT, `django-otp`, WhiteNoise (`STUFAC/backend`)
- **AI / NLP:** `sentence-transformers` (`all-MiniLM-L6-v2` CPU inference), `pypdf`, `python-docx`
- **Database & Storage:** Unified Django ORM supporting PostgreSQL (`DATABASE_URL`, e.g., Supabase), MySQL, or SQLite; Supabase private Storage REST API (with signed URLs) and local `MEDIA_ROOT` fallback.

## Quick Verification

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

## Fictional Demo Accounts (Non-Admin)

After running `python manage.py seed_demo_data`, the following synthetic accounts are available without administrative (`is_staff`) privileges:

| Portal | Route | Identifier | Password |
| :--- | :--- | :--- | :--- |
| **Student (Approved)** | `/` | `student.demo@raisoni.net` | `DemoStudent!2026` |
| **Student (Approved)** | `/` | `meera.demo@raisoni.net` | `DemoStudent!2026` |
| **Faculty (`MODERATOR`)** | `/faculty/login` | `FAC-DEMO-01` | `DemoFaculty!2026` |
