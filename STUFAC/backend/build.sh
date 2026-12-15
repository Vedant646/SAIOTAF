#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
if [ "${RENDER:-false}" = "true" ] || [ "${SAIOTAF_LIGHTWEIGHT_BUILD:-false}" = "true" ]; then
  pip install -r requirements-render.txt
else
  pip install -r requirements.txt
fi

# Fetch quantized ONNX all-MiniLM-L6-v2 (~22 MB) + tokenizer.json (~700 KB) without PyTorch
python - <<'EOF'
import os, platform, urllib.request
from pathlib import Path

model_dir = Path(os.environ.get("SAIOTAF_MODEL_DIR", "models/all-MiniLM-L6-v2"))
arch = platform.machine().lower()
onnx_rel = "onnx/model_qint8_arm64.onnx" if arch in ("aarch64", "arm64") else "onnx/model_quint8_avx2.onnx"
base = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main"

for rel in ("tokenizer.json", onnx_rel):
    dest = model_dir / rel
    if not dest.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {base}/{rel} -> {dest}")
        urllib.request.urlretrieve(f"{base}/{rel}", dest)
EOF

python manage.py collectstatic --noinput
python manage.py migrate --noinput
if [ "${AUTO_SEED_DEMO:-false}" = "true" ]; then
  python manage.py seed_demo_data
fi
