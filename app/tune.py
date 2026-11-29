"""See how each stage scores a question, to tune thresholds.

    python -m app.tune "do you take freelance gigs" "best pizza near me"
    python -m app.tune            # interactive
"""
import sys

from rapidfuzz import fuzz, process

from . import config
from .matcher import keyword_score, keywords, normalize


def show(faq, q: str) -> None:
    m = faq.ask(q)
    verdict = f"ANSWER via {m.method}: {m.question}" if m.answered else f"NO ANSWER  suggestions={m.suggestions}"
    print(f"\n{q!r}\n  -> {verdict}")

    best: dict[int, float] = {}
    for qtext, pool, scorer in ((keywords(q), faq._choices, keyword_score),
                                (normalize(q), faq._full, fuzz.ratio)):
        for _, s, k in process.extract(qtext, pool, scorer=scorer, limit=None):
            best[faq._owner[k]] = max(best.get(faq._owner[k], 0), s)
    top = sorted(best.items(), key=lambda kv: kv[1], reverse=True)[:3]
    print(f"  fuzzy    (answer >= {faq.threshold:g}): " +
          ", ".join(f"{s:.0f} {faq.entries[i]['question']}" for i, s in top))

    if faq.semantic and faq._sem_index is not None:
        sem = faq.semantic.rank(faq._sem_index, q)[:3]
        print(f"  semantic (answer >= {faq.semantic.threshold:g}): " +
              ", ".join(f"{s:.2f} {faq.entries[i]['question']}" for i, s in sem))
    else:
        print("  semantic: off")


def main():
    faq, _ = config.build()
    questions = sys.argv[1:]
    if questions:
        for q in questions:
            show(faq, q)
        return
    try:
        while q := input("\nquestion> ").strip():
            show(faq, q)
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
