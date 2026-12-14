#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
if [ "${RENDER:-false}" = "true" ] || [ "${SAIOTAF_LIGHTWEIGHT_BUILD:-false}" = "true" ]; then
  pip install -r requirements-render.txt
else
  pip install -r requirements.txt
fi
python manage.py collectstatic --noinput
python manage.py migrate --noinput
if [ "${AUTO_SEED_DEMO:-false}" = "true" ]; then
  python manage.py seed_demo_data
fi
