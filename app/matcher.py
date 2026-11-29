"""FAQ matching core used by the web API.

Answers only come from faq.json. If no entry scores above the threshold,
the caller gets suggestions (or nothing) instead of a guess.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from rapidfuzz import fuzz, process

if TYPE_CHECKING:
    from .semantic import SemanticIndex

log = logging.getLogger("faqbot")

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")


# Filler words carry no meaning for matching; without removing them, "what's the weather"
# scores high against "what do you do" just because both start with "what".
STOPWORDS = set(
    "a an the is are am was were be been do does did you your yours u ur i me my we our "
    "what whats s how who where when why which can could would should will to of in on at "
    "for with about this that it its and or but please tell know have has had any some".split()
)


def _validate(entries: object) -> list[dict]:
    """Reject anything that isn't a list of {question: str, answer: str, aliases?: [str]}."""
    if not isinstance(entries, list):
        raise ValueError("faq.json must be a list of entries, or {\"faqs\": [...]}")
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            raise ValueError(f"FAQ entry {i} must be an object")
        for key in ("question", "answer"):
            if not isinstance(e.get(key), str) or not e[key].strip():
                raise ValueError(f"FAQ entry {i} needs a non-empty string '{key}'")
        aliases = e.get("aliases", [])
        if not isinstance(aliases, list) or not all(isinstance(a, str) and a.strip() for a in aliases):
            raise ValueError(f"FAQ entry {i}: 'aliases' must be a list of non-empty strings")
    return entries


def normalize(text: str) -> str:
    text = _PUNCT.sub(" ", text.lower())
    return _SPACES.sub(" ", text).strip()


def keyword_score(a: str, b: str, *, processor=None, score_cutoff=None) -> float:
    """token_set_ratio on keywords, discounted when the two keyword sets only partly overlap.

    Plain token_set_ratio scores 100 whenever one side's words are a subset of the other's,
    so the keyword "ai" (from an alias like "is this ai") matched every question mentioning AI,
    and "experience with kubernetes" matched "erp experience". Scaling by the share of words the
    two sides have in common (Jaccard) keeps rephrasings with the same words high and drops those.
    Signature matches rapidfuzz scorers so it can be passed to process.extract.
    """
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    jaccard = len(sa & sb) / len(sa | sb)
    return fuzz.token_set_ratio(a, b) * (0.5 + 0.5 * jaccard)


def keywords(text: str) -> str:
    """Normalized text without filler words (falls back to full text if nothing is left)."""
    n = normalize(text)
    kept = " ".join(w for w in n.split() if w not in STOPWORDS)
    return kept or n


@dataclass
class Match:
    answered: bool
    answer: str | None = None
    question: str | None = None
    score: float = 0.0
    suggestions: list[str] = field(default_factory=list)
    method: str = ""  # "exact", "fuzzy" or "semantic"


class FAQ:
    """Loads faq.json and matches questions against it. Thread-safe reload."""

    def __init__(self, path: str | Path, threshold: float = 80, suggest_min: float = 70, margin: float = 5,
                 semantic: SemanticIndex | None = None):
        self.path = Path(path)
        self.semantic = semantic
        self.threshold = threshold
        self.margin = margin
        self.suggest_min = suggest_min
        self._lock = threading.Lock()
        self._bad_mtime: float | None = None
        self.reload()

    def _refresh_if_changed(self) -> None:
        """Pick up edits to faq.json automatically; a broken edit keeps the old list.

        Any failure (bad JSON, wrong types, model error) keeps the previous list serving,
        and that broken version is not re-parsed on every request.
        """
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            return
        if mtime in (self._mtime, self._bad_mtime):
            return
        try:
            self.reload()
        except Exception as e:  # never let a bad edit take the bot down
            self._bad_mtime = mtime
            log.warning("faq.json edit rejected, still serving the previous version: %s", e)

    def reload(self) -> int:
        mtime = self.path.stat().st_mtime
        data = json.loads(self.path.read_text(encoding="utf-8"))
        entries = _validate(data["faqs"] if isinstance(data, dict) else data)
        choices: dict[int, str] = {}   # choice index -> keywords (filler words removed)
        full: dict[int, str] = {}      # choice index -> full normalized text
        owner: dict[int, int] = {}     # choice index -> entry index
        exact: dict[str, int] = {}
        variants: list[tuple[str, int]] = []
        for i, e in enumerate(entries):
            for variant in [e["question"], *e.get("aliases", [])]:
                k = len(choices)
                choices[k], full[k], owner[k] = keywords(variant), normalize(variant), i
                exact.setdefault(normalize(variant), i)
                variants.append((variant, i))
        # Embed before swapping, so a failure keeps the previous index serving.
        sem_index = self.semantic.encode(variants) if self.semantic else None
        with self._lock:
            self.entries, self._choices, self._full = entries, choices, full
            self._owner, self._exact, self._sem_index = owner, exact, sem_index
            self._mtime = mtime
        return len(entries)

    def ask(self, text: str) -> Match:
        self._refresh_if_changed()
        q = normalize(text)
        if not q:
            return Match(answered=False)
        with self._lock:
            entries, choices, full, owner, exact, sem_index = (
                self.entries, self._choices, self._full, self._owner, self._exact, self._sem_index)

        if q in exact:
            e = entries[exact[q]]
            return Match(True, e["answer"], e["question"], 100.0, method="exact")

        # Two scorers, keep the higher per FAQ entry (across its question and aliases):
        #  - keyword_score on keywords: word order and rephrasing, discounted for partial overlap
        #  - plain ratio on the full sentence: typos ("wher are you basd")
        best: dict[int, float] = {}
        for qtext, pool, scorer in ((keywords(text), choices, keyword_score), (q, full, fuzz.ratio)):
            for _, score, k in process.extract(qtext, pool, scorer=scorer, limit=None):
                i = owner[k]
                best[i] = max(best.get(i, 0), score)
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        if not ranked:
            return Match(answered=False)

        top_i, top_score = ranked[0]
        runner_up = ranked[1][1] if len(ranked) > 1 else 0
        if top_score >= self.threshold:
            # Ambiguity guard: two different answers scoring almost the same -> ask, don't pick.
            if top_score - runner_up >= self.margin:
                e = entries[top_i]
                return Match(True, e["answer"], e["question"], round(top_score, 1), method="fuzzy")
            ambiguous = [entries[i]["question"] for i, s in ranked[:3] if top_score - s < self.margin]
            return Match(False, score=round(top_score, 1), suggestions=ambiguous)

        suggestions = [entries[i]["question"] for i, s in ranked[:3] if s >= self.suggest_min]

        # Stage 2: semantic match for paraphrases fuzzy matching can't see.
        if self.semantic and sem_index is not None:
            sem = self.semantic.rank(sem_index, text)
            if sem:
                s_i, s_top = sem[0]
                s_next = sem[1][1] if len(sem) > 1 else -1.0
                if s_top >= self.semantic.threshold and s_top - s_next >= self.semantic.margin:
                    e = entries[s_i]
                    return Match(True, e["answer"], e["question"], round(s_top * 100, 1), method="semantic")
                for i, s in sem[:3]:
                    q_text = entries[i]["question"]
                    if s >= self.semantic.suggest_min and q_text not in suggestions:
                        suggestions.append(q_text)
                top_score = max(top_score, s_top * 100)

        return Match(False, score=round(top_score, 1), suggestions=suggestions[:3])
