FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    HOME=/home/appuser \
    HF_HOME=/tmp/huggingface \
    SEED_DEMO_ADMIN=false \
    SAIOTAF_MODEL_DIR=/app/models/all-MiniLM-L6-v2

# Hugging Face Spaces runs containers as non-root UID 1000.
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Install CPU-only PyTorch first to keep image size small for low-cost/free hosts
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir psycopg2-binary

# Pre-download the local Sentence-BERT model for deterministic offline inference
RUN python -c "from huggingface_hub import snapshot_download; snapshot_download('sentence-transformers/all-MiniLM-L6-v2', local_dir='/app/models/all-MiniLM-L6-v2')"

COPY --chown=appuser:appuser . .

RUN mkdir -p /app/media /app/staticfiles /tmp/huggingface \
    && chown -R appuser:appuser /app/media /app/staticfiles /app/models /tmp/huggingface

USER appuser

# Collect static files with a build-time placeholder secret (never used at runtime)
RUN DJANGO_SECRET_KEY=build-only-placeholder DJANGO_DEBUG=true python manage.py collectstatic --noinput

EXPOSE 7860

CMD ["sh", "-c", "python manage.py migrate --noinput && if [ \"$AUTO_SEED_DEMO\" = \"true\" ]; then python manage.py seed_demo_data; fi && exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-7860} --workers 1 --timeout 120"]
