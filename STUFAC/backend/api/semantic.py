from functools import lru_cache
from pathlib import Path
import os

from django.conf import settings


@lru_cache(maxsize=1)
def get_encoder():
    from sentence_transformers import SentenceTransformer
    path = os.environ.get("SAIOTAF_MODEL_DIR", Path(settings.BASE_DIR) / "models" / "all-MiniLM-L6-v2")
    return SentenceTransformer(str(path), device="cpu", local_files_only=True)


def rank_opportunities(profile_text, opportunities):
    if not profile_text.strip() or not opportunities:
        return
    descriptions = [
        " ".join([item["title"], ", ".join(map(str, item["required_skills"])), item["description"] or ""])
        for item in opportunities
    ]
    embeddings = get_encoder().encode([profile_text, *descriptions], normalize_embeddings=True)
    for item, similarity in zip(opportunities, embeddings[1:] @ embeddings[0]):
        semantic_score = round(100 * max(0.0, min(1.0, float(similarity))))
        coverage = item["match_score"]
        item["skill_coverage"] = coverage
        item["semantic_score"] = semantic_score
        item["match_score"] = round(0.5 * (coverage + semantic_score)) if item["required_skills"] else semantic_score
        item["model_source"] = "Sentence-BERT · all-MiniLM-L6-v2"
        item["explanation"] += f" Semantic similarity: {semantic_score}%. " + (
            "Ranking weights similarity and skill coverage equally." if item["required_skills"] else "Ranking uses similarity alone."
        )
