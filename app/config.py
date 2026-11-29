import logging
import os
from pathlib import Path

from .matcher import FAQ
from .misses import MissLog

log = logging.getLogger("faqbot")

FAQ_PATH = Path(os.getenv("FAQ_PATH", "data/faq.json"))
DB_PATH = Path(os.getenv("DB_PATH", "data/misses.db"))
THRESHOLD = float(os.getenv("MATCH_THRESHOLD", "80"))

# Semantic stage (local MiniLM via fastembed). Set SEMANTIC=off for fuzzy-only.
SEMANTIC = os.getenv("SEMANTIC", "on").lower() not in ("off", "0", "false", "no")
SEMANTIC_MODEL = os.getenv("SEMANTIC_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
SEMANTIC_THRESHOLD = float(os.getenv("SEMANTIC_THRESHOLD", "0.65"))
MODEL_CACHE = os.getenv("MODEL_CACHE", "models")

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
ADMIN_TOKEN_MIN_LENGTH = 32
# A generated token (secrets.token_urlsafe(32)) has ~30 different characters; typed patterns like
# "1234567890..." or "aaaa..." have few. Rejects long-but-guessable tokens.
ADMIN_TOKEN_MIN_DISTINCT = 16
_PLACEHOLDER_TOKENS = {"change-me-to-a-long-random-string", "change-me", "changeme", "secret", "admin"}

# Sites allowed to call the API from a browser. Empty = same origin only (the demo page still works).
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]

# Abuse limits (per client IP, per minute). 0 disables a limit.
ASK_RATE_LIMIT = int(os.getenv("ASK_RATE_LIMIT", "20"))
ADMIN_RATE_LIMIT = int(os.getenv("ADMIN_RATE_LIMIT", "10"))
MAX_BODY_BYTES = int(os.getenv("MAX_BODY_BYTES", "4096"))

# Unanswered-question log may contain visitors' personal data: keep it bounded.
MISSES_RETENTION_DAYS = int(os.getenv("MISSES_RETENTION_DAYS", "90"))
MISSES_MAX_ROWS = int(os.getenv("MISSES_MAX_ROWS", "10000"))
FALLBACK = os.getenv(
    "FALLBACK_TEXT",
    "Sorry, I don't have an answer for that yet. Could you rephrase it, "
    "or email me at raditya.perdhevi@gmail.com? Your question has been noted for review.",
)
# Works for one suggestion or several.
SUGGEST = os.getenv("SUGGEST_TEXT", "I'm not sure I understood. Did you mean:")


def load_semantic():
    if not SEMANTIC:
        return None
    try:
        from .semantic import SemanticIndex, fastembed_fn

        index = SemanticIndex(fastembed_fn(SEMANTIC_MODEL, MODEL_CACHE), threshold=SEMANTIC_THRESHOLD)
        log.info("Semantic matching on (%s)", SEMANTIC_MODEL)
        return index
    except Exception as e:  # missing package, no network on first run, etc.
        log.warning("Semantic matching unavailable, using fuzzy only: %s", e)
        return None


def check_admin_token() -> None:
    """Refuse to start with a guessable admin token. An empty token just disables /admin/*."""
    if not ADMIN_TOKEN:
        log.warning("ADMIN_TOKEN is not set: /admin endpoints are disabled")
        return
    if (ADMIN_TOKEN.lower() in _PLACEHOLDER_TOKENS or len(ADMIN_TOKEN) < ADMIN_TOKEN_MIN_LENGTH
            or len(set(ADMIN_TOKEN)) < ADMIN_TOKEN_MIN_DISTINCT):
        raise RuntimeError(
            f"ADMIN_TOKEN is a placeholder, a simple pattern, or shorter than {ADMIN_TOKEN_MIN_LENGTH} characters. "
            "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(32))\" "
            "(or leave it empty to disable the admin endpoints)."
        )


def build() -> tuple[FAQ, MissLog]:
    return (FAQ(FAQ_PATH, threshold=THRESHOLD, semantic=load_semantic()),
            MissLog(DB_PATH, max_rows=MISSES_MAX_ROWS, retention_days=MISSES_RETENTION_DAYS))
