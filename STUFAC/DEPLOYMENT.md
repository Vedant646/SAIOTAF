# SAIOTAF — Deployment & Git Setup Guide (₹0 Budget)

Recommended zero-cost portfolio architecture:
- **Frontend (₹0):** [Vercel](https://vercel.com) Hobby (`STUFAC/student-dashboard`)
- **Database & File Storage (₹0, Persistent):** [Supabase](https://supabase.com) PostgreSQL (`DATABASE_URL`) + Private Storage Bucket (`saiotaf-files`) for resumes and certificates
- **Backend + ML Container:** [Hugging Face Spaces](https://huggingface.co/spaces) Docker SDK (`STUFAC/backend/Dockerfile`, non-root UID `1000`, CPU-only PyTorch + offline `all-MiniLM-L6-v2`) — *see the important ₹0 caveat below*

---

## Verified Free-Tier Limits & ₹0 Caveats

| Service | Free Tier Limits | Important Caveats |
| --- | --- | --- |
| **Supabase Free** | 500 MB PostgreSQL (shared CPU / ~500 MB RAM), **1 GB File Storage**, 2 active projects, 5 GB DB egress + 5 GB cached egress/mo, 50,000 MAUs | No automated backups; **auto-pauses after 7 days of inactivity** (free to resume in dashboard or keep active with periodic traffic). |
| **Vercel Hobby** | 100 GB Fast Data Transfer/mo, 10 GB Fast Origin Transfer/mo, 1M CDN requests/mo, 100 deploys/day, 1 concurrent build | **Personal, non-commercial use only.** Hard pause on cap (no overage billing). |
| **Hugging Face Spaces (`CPU basic`)** | 2 vCPU, **16 GB RAM**, 50 GB disk, $0/hr, sleeps after 48h inactivity, ephemeral container disk | **Policy caveat:** Creating *new* Docker or Gradio compute Spaces on personal free accounts generally requires a **PRO subscription ($9/mo)** (Static Spaces stay free). Check your account before relying on HF Docker at ₹0. |

### Strict ₹0 Backend Alternatives (If Needed)
1. **Render Free (512 MB RAM, no card):** Runs Django + **Quantized ONNX INT8 `all-MiniLM-L6-v2`** (`onnxruntime` + `tokenizers`, no PyTorch; ~135 MB RSS) via `render.yaml` + `requirements-render.txt` + `build.sh`.
2. **Oracle Cloud Always Free (ARM64 Ampere A1 / Micro):** Requires card verification ($0 charge) and regional availability. Build and run `STUFAC/backend/Dockerfile.oracle-arm64` on `linux/arm64` (automatically downloads `onnx/model_qint8_arm64.onnx` and uses ARM64-native wheels for `onnxruntime`, `tokenizers`, `numpy`, and `psycopg2-binary`).

---

## 1. Set Up Supabase PostgreSQL & Storage (Free)

1. Create a free Supabase project (no credit card required).
2. **Database URL:** Open *Connect* → copy the **Session/Transaction Pooler** PostgreSQL URI (`postgresql://...`) and append `?sslmode=require`.
3. **Private Storage Bucket:** Open *Storage* → *New Bucket*:
   - Name: `saiotaf-files`
   - **Public bucket:** **OFF (Private)** — the Django backend signs short-lived download URLs (1-hour TTL) on read.
4. **API Keys:** Open *Settings → API* and copy the **Project URL** (`SUPABASE_URL`) and **`service_role` key** (`SUPABASE_SERVICE_ROLE_KEY`).
   - Keep `SUPABASE_SERVICE_ROLE_KEY` strictly on the backend host. Never expose it in `VITE_*` frontend variables or commit it to Git.

---

## 2. Deploy Backend via Docker (`STUFAC/backend/Dockerfile`)

`STUFAC/backend/Dockerfile` configures non-root UID `1000` (required by Hugging Face Spaces), installs CPU-only PyTorch and `psycopg2-binary`, pre-downloads `all-MiniLM-L6-v2` for deterministic offline inference (`local_files_only=True`), runs `migrate --noinput`, optionally seeds **non-admin** demo accounts when `AUTO_SEED_DEMO=true`, and serves Gunicorn on `${PORT:-7860}`.

Set these environment variables / secrets on your backend host (never commit them):

| Variable | Value |
| --- | --- |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | Long random string (`python -c "import secrets; print(secrets.token_urlsafe(50))"`) |
| `ADMIN_SECRET_KEY` | Private admin portal key |
| `ALLOWED_HOSTS` | Your backend domain (e.g., `your-space.hf.space`, `.onrender.com`) |
| `CORS_ALLOWED_ORIGINS` | Your Vercel frontend URL (e.g., `https://saiotaf.vercel.app`) |
| `CSRF_TRUSTED_ORIGINS` | Same origin(s) as `CORS_ALLOWED_ORIGINS` |
| `USE_SQLITE` | `false` |
| `DATABASE_URL` | Supabase PostgreSQL pooler URI (`...?sslmode=require`) |
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase `service_role` key (backend secret only) |
| `SUPABASE_STORAGE_BUCKET` | `saiotaf-files` |
| `SUPABASE_STORAGE_PUBLIC` | `false` |
| `AUTO_SEED_DEMO` | `true` for first boot (creates fictional non-admin recruiter demo data), then set `false` |
| `SEED_DEMO_ADMIN` | `false` *(always keep `false` in public deployments so no admin credentials are seeded)* |

> **Render Blueprint reference:** `STUFAC/backend/render.yaml` is also included for non-ML / higher-RAM hosts.

---

## 3. Deploy Frontend on Vercel (Free)

1. Import your GitHub repository in Vercel (Hobby tier).
2. Set **Root Directory** to `STUFAC/student-dashboard` (`vercel.json` is preconfigured for Vite SPA routing).
3. Add environment variable:
   - `VITE_BACKEND_ORIGIN` = `https://<your-backend-url>` (no trailing slash)
4. Deploy and copy your Vercel URL, then add it to `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` on the backend.

---

## 4. Recruiter Demo Accounts (Non-Admin Only)

When `AUTO_SEED_DEMO=true` runs `python manage.py seed_demo_data` with `SEED_DEMO_ADMIN=false`, only fictional **non-admin** accounts are created:
- **Student (Approved):** `student.demo@raisoni.net` / `DemoStudent!2026`
- **Student (Approved):** `meera.demo@raisoni.net` / `DemoStudent!2026`
- **Student (Pending approval):** `rohan.demo@raisoni.net` / `DemoStudent!2026`
- **Faculty (`MODERATOR`, `is_staff=False`):** `FAC-DEMO-01` / `DemoFaculty!2026`
- **Faculty (`MODERATOR`, `is_staff=False`):** `FAC-DEMO-02` / `DemoFaculty!2026`

No admin/staff account is seeded unless `SEED_DEMO_ADMIN=true` is explicitly enabled locally.

---

## 5. Git First Commit & Push

Git is already initialized on branch `main` at the workspace root. Before committing, configure your identity and review staged files:

```powershell
git config user.name "Your Name"
git config user.email "your-github-email@example.com"
git add .
git status   # Confirm NO .env, *.sqlite3, *.db, media/, models/, *.zip, or _private_backup_DO_NOT_COMMIT/ appear!
git commit -m "feat: portfolio-ready SAIOTAF with Django ORM, Supabase storage, and Sentence-BERT matching"
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

> **Note:** Your old local `student-dashboard/.git` history, previous SQLite snapshots, real uploaded resumes, and zip archive were archived safely in `_private_backup_DO_NOT_COMMIT/` (git-ignored). Do not commit or delete it until you have reviewed what you want to keep.
