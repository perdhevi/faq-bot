"""Semantic stage tests.

The fake embedder maps words to "concept" dimensions, so the logic is tested
deterministically without downloading a model. test_real_model runs the actual
MiniLM and is skipped where it can't be downloaded.
"""
import json
from pathlib import Path

import numpy as np
import pytest

from app.matcher import FAQ, normalize
from app.semantic import SemanticIndex

FAQ_FILE = Path(__file__).parent.parent / "data" / "faq.json"

CONCEPTS = {
    "available": 0, "hire": 0, "freelance": 0, "gig": 0, "gigs": 0, "contract": 0, "work": 0, "roles": 0,
    "based": 1, "location": 1, "live": 1, "timezone": 1, "city": 1, "located": 1,
    "languages": 2, "stack": 2, "code": 2, "programming": 2, "python": 2,
    "experience": 3, "years": 3, "long": 3, "erp": 3,
    "bot": 4, "chatbot": 4, "chatgpt": 4, "ai": 4, "answer": 4,
}


def fake_embed(texts):
    out = np.zeros((len(texts), 6), dtype=np.float32)
    for r, t in enumerate(texts):
        for w in normalize(t).split():
            if w in CONCEPTS:
                out[r, CONCEPTS[w]] += 1
        out[r, 5] = 0.3  # small shared component, like real embeddings have
    return out


@pytest.fixture
def faq():
    return FAQ(FAQ_FILE, semantic=SemanticIndex(fake_embed, threshold=0.65))


def test_paraphrase_answered_semantically(faq):
    m = faq.ask("any contract gigs")  # "freelance gigs" is now an alias-level fuzzy match
    assert m.answered and m.method == "semantic"
    assert m.question == "Are you available for work?"


def test_fuzzy_still_wins_first(faq):
    m = faq.ask("wher are you basd")
    assert m.answered and m.method == "fuzzy"


def test_unrelated_still_refused(faq):
    for q in ["best pizza near me", "what's the weather in Jakarta", "asdfgh"]:
        assert not faq.ask(q).answered, q


def test_semantic_does_not_override_fuzzy_ambiguity(faq):
    m = faq.ask("experience?")
    assert not m.answered and len(m.suggestions) == 2


def test_embedding_failure_on_reload_keeps_old_index(tmp_path):
    f = tmp_path / "faq.json"
    f.write_text(json.dumps([{"question": "Are you available for work?", "answer": "Yes"}]))
    calls = {"fail": False}

    def flaky(texts):
        if calls["fail"]:
            raise RuntimeError("model crashed")
        return fake_embed(texts)

    faq = FAQ(f, semantic=SemanticIndex(flaky))
    calls["fail"] = True
    with pytest.raises(RuntimeError):
        faq.reload()
    calls["fail"] = False
    assert faq.ask("do you take freelance gigs").answer == "Yes"


def test_config_falls_back_to_fuzzy_when_model_missing(monkeypatch):
    import app.config as cfg
    import app.semantic as sem

    def boom(*a, **k):
        raise ValueError("Could not load model")

    monkeypatch.setattr(sem, "fastembed_fn", boom)
    monkeypatch.setattr(cfg, "SEMANTIC", True)
    assert cfg.load_semantic() is None


@pytest.fixture(scope="module")
def real_faq():
    try:
        from app.semantic import fastembed_fn
        embed = fastembed_fn(cache_dir="models")
    except Exception as e:
        pytest.skip(f"MiniLM not available here: {e}")
    return FAQ(FAQ_FILE, semantic=SemanticIndex(embed))


# Paraphrases all-MiniLM-L6-v2 really scores >= 0.65 against faq.json (checked against the reference
# sentence-transformers model). It does NOT catch "do you take freelance gigs" (0.38) or
# "what can you code in" (0.50): handle wording like that with aliases.
@pytest.mark.parametrize("q, expected", [
    ("which city do you live in", "Where are you based?"),
    ("is this answered by ChatGPT", "How does this chatbot work?"),
    ("what AI things have you made", "What have you built with AI?"),
    ("can i hire you for a project", "Are you available for work?"),
])
def test_real_model_paraphrases(real_faq, q, expected):
    m = real_faq.ask(q)
    assert m.answered and m.question == expected, (q, m)


@pytest.mark.parametrize("q", ["best pizza near me", "what's the weather in Jakarta", "who won the football match",
                               "are you married", "what is AI", "will AI take my job",
                               "do you have experience with kubernetes"])
def test_real_model_refuses_unrelated(real_faq, q):
    assert not real_faq.ask(q).answered, (q, real_faq.ask(q))
