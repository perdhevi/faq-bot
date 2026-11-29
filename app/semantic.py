"""Optional semantic fallback using local sentence embeddings (no API, no PyTorch).

Catches paraphrases fuzzy matching misses, e.g. "do you take freelance gigs"
-> "Are you available for work?". Still only returns answers from faq.json.
"""
from __future__ import annotations

import logging
from typing import Callable, Sequence

import numpy as np

log = logging.getLogger("faqbot.semantic")

EmbedFn = Callable[[Sequence[str]], np.ndarray]
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def fastembed_fn(model_name: str = DEFAULT_MODEL, cache_dir: str | None = None) -> EmbedFn:
    """ONNX MiniLM via fastembed: ~90 MB model, ~100-150 MB RAM, CPU only."""
    from fastembed import TextEmbedding

    model = TextEmbedding(model_name, cache_dir=cache_dir)

    def embed(texts: Sequence[str]) -> np.ndarray:
        return np.asarray(list(model.embed(list(texts))), dtype=np.float32)

    return embed


def _unit(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(n == 0, 1, n)


class SemanticIndex:
    def __init__(self, embed: EmbedFn, threshold: float = 0.65, margin: float = 0.05, suggest_min: float = 0.5):
        self.embed = embed
        self.threshold = threshold
        self.margin = margin
        self.suggest_min = suggest_min

    def encode(self, variants: list[tuple[str, int]]) -> tuple[np.ndarray, np.ndarray]:
        """Embed every question and alias once. variants: (text, entry_index)."""
        if not variants:
            return np.zeros((0, 1), dtype=np.float32), np.zeros(0, dtype=int)
        vecs = _unit(self.embed([t for t, _ in variants]))
        return vecs, np.array([i for _, i in variants], dtype=int)

    def rank(self, index: tuple[np.ndarray, np.ndarray], text: str) -> list[tuple[int, float]]:
        """Best cosine similarity per FAQ entry, highest first."""
        vecs, owner = index
        if not len(owner):
            return []
        sims = vecs @ _unit(self.embed([text]))[0]
        best: dict[int, float] = {}
        for i, s in zip(owner.tolist(), sims.tolist()):
            best[i] = max(best.get(i, -1.0), s)
        return sorted(best.items(), key=lambda kv: kv[1], reverse=True)
