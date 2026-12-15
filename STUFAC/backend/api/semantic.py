from collections import Counter
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import platform
import re
from urllib import error as urllib_error
from urllib import request as urllib_request

from django.conf import settings


def _resolve_model_dir() -> Path:
    return Path(os.environ.get("SAIOTAF_MODEL_DIR", Path(settings.BASE_DIR) / "models" / "all-MiniLM-L6-v2"))


def _resolve_onnx_path(model_dir: Path) -> Path | None:
    machine = platform.machine().lower()
    if machine in ("aarch64", "arm64"):
        candidates = [
            "onnx/model_qint8_arm64.onnx",
            "onnx/model_quint8_avx2.onnx",
            "onnx/model.onnx",
            "model.onnx",
        ]
    else:
        candidates = [
            "onnx/model_quint8_avx2.onnx",
            "onnx/model_qint8_avx512_vnni.onnx",
            "onnx/model_qint8_avx512.onnx",
            "onnx/model_qint8_arm64.onnx",
            "onnx/model.onnx",
            "model.onnx",
        ]
    for rel in candidates:
        candidate = model_dir / rel
        if candidate.is_file():
            return candidate
    return None


@lru_cache(maxsize=1)
def get_onnx_encoder():
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    model_dir = _resolve_model_dir()
    onnx_path = _resolve_onnx_path(model_dir)
    tokenizer_path = model_dir / "tokenizer.json"
    if onnx_path is None or not tokenizer_path.is_file():
        raise FileNotFoundError(f"ONNX SBERT files missing under {model_dir}")

    tokenizer = Tokenizer.from_file(str(tokenizer_path))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False

    session = ort.InferenceSession(str(onnx_path), sess_options=opts, providers=["CPUExecutionProvider"])
    input_names = {inp.name for inp in session.get_inputs()}
    is_quantized = "qint8" in onnx_path.name or "quint8" in onnx_path.name
    label = "Sentence-BERT · all-MiniLM-L6-v2 (ONNX INT8)" if is_quantized else "Sentence-BERT · all-MiniLM-L6-v2 (ONNX)"

    def encode(texts: list[str]):
        encs = tokenizer.encode_batch(texts)
        input_ids = np.array([e.ids for e in encs], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feed = {"input_ids": input_ids, "attention_mask": attention_mask}
        if "token_type_ids" in input_names:
            feed["token_type_ids"] = np.array([e.type_ids for e in encs], dtype=np.int64)
        token_emb = session.run(None, feed)[0]
        mask = attention_mask[:, :, None].astype(np.float32)
        pooled = (token_emb * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-9, None)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        return pooled / np.clip(norms, 1e-9, None)

    return encode, label


@lru_cache(maxsize=1)
def get_encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(str(_resolve_model_dir()), device="cpu", local_files_only=True)


def _hf_inference_similarities(profile_text: str, descriptions: list[str]) -> list[float] | None:
    token = (os.getenv("HF_API_TOKEN") or os.getenv("HUGGINGFACEHUB_API_TOKEN") or "").strip()
    if not token:
        return None
    endpoint = "https://router.huggingface.co/hf-inference/models/sentence-transformers/all-MiniLM-L6-v2/pipeline/sentence-similarity"
    payload = json.dumps({"inputs": {"source_sentence": profile_text, "sentences": descriptions}}).encode("utf-8")
    req = urllib_request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib_request.urlopen(req, timeout=15) as resp:
            scores = json.loads(resp.read().decode("utf-8"))
        if isinstance(scores, list) and len(scores) == len(descriptions):
            return [float(s) for s in scores]
    except (urllib_error.URLError, ValueError, TypeError, OSError):
        return None
    return None


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower())


def _tfidf_similarities(profile_text: str, descriptions: list[str]) -> list[float]:
    docs = [_tokenize(profile_text), *[_tokenize(d) for d in descriptions]]
    n_docs = len(docs)
    df: Counter[str] = Counter()
    for tokens in docs:
        df.update(set(tokens))

    vectors = []
    for tokens in docs:
        tf = Counter(tokens)
        vec = {
            tok: count * (math.log((n_docs + 1) / (df[tok] + 1)) + 1.0)
            for tok, count in tf.items()
        }
        vectors.append(vec)

    query_vec = vectors[0]
    query_norm = math.sqrt(sum(v * v for v in query_vec.values()))
    sims = []
    for doc_vec in vectors[1:]:
        doc_norm = math.sqrt(sum(v * v for v in doc_vec.values()))
        if not query_norm or not doc_norm:
            sims.append(0.0)
            continue
        dot = sum(val * doc_vec.get(tok, 0.0) for tok, val in query_vec.items())
        sims.append(dot / (query_norm * doc_norm))
    return sims


def rank_opportunities(profile_text, opportunities):
    if not profile_text.strip() or not opportunities:
        return
    descriptions = [
        " ".join([item["title"], ", ".join(map(str, item["required_skills"])), item["description"] or ""])
        for item in opportunities
    ]

    similarities = None
    model_source = "Sentence-BERT · all-MiniLM-L6-v2 (ONNX INT8)"
    try:
        encode_fn, model_source = get_onnx_encoder()
        embeddings = encode_fn([profile_text, *descriptions])
        similarities = [float(s) for s in (embeddings[1:] @ embeddings[0])]
    except (ImportError, OSError, FileNotFoundError):
        try:
            embeddings = get_encoder().encode([profile_text, *descriptions], normalize_embeddings=True)
            similarities = [float(s) for s in (embeddings[1:] @ embeddings[0])]
            model_source = "Sentence-BERT · all-MiniLM-L6-v2"
        except (ImportError, OSError):
            hf_sims = _hf_inference_similarities(profile_text, descriptions)
            if hf_sims is not None:
                similarities = hf_sims
                model_source = "Sentence-BERT · all-MiniLM-L6-v2 (HF API)"
            else:
                similarities = _tfidf_similarities(profile_text, descriptions)
                model_source = "TF-IDF Cosine Similarity (lightweight)"

    for item, similarity in zip(opportunities, similarities):
        semantic_score = round(100 * max(0.0, min(1.0, float(similarity))))
        coverage = item["match_score"]
        item["skill_coverage"] = coverage
        item["semantic_score"] = semantic_score
        item["match_score"] = round(0.5 * (coverage + semantic_score)) if item["required_skills"] else semantic_score
        item["model_source"] = model_source
        item["explanation"] += f" Semantic similarity: {semantic_score}%. " + (
            "Ranking weights similarity and skill coverage equally." if item["required_skills"] else "Ranking uses similarity alone."
        )
