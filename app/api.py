"""Web API + chat widget. Run: uvicorn app.api:app --port 8000"""
import secrets
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .guards import BodySizeLimit, RateLimiter

config.check_admin_token()
faq, misses = config.build()

# No /docs, /redoc or /openapi.json: they'd publish a map of the admin endpoints.
app = FastAPI(title="FAQ Bot API", docs_url=None, redoc_url=None, openapi_url=None)
if "*" in config.CORS_ORIGINS:
    config.log.warning("CORS_ORIGINS=* lets any website use this bot; set it to your site's origin")
# Only the widget's own calls need CORS: plain GET/POST with a JSON body. Admin calls never come from a browser.
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])
app.add_middleware(BodySizeLimit, max_bytes=config.MAX_BODY_BYTES)

ask_limiter = RateLimiter(config.ASK_RATE_LIMIT)
admin_limiter = RateLimiter(config.ADMIN_RATE_LIMIT)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def client_ip(request: Request) -> str:
    # Behind Caddy/Nginx this is the real visitor IP, because uvicorn runs with --proxy-headers
    # and trusts the proxy's X-Forwarded-For (see Dockerfile / README).
    return request.client.host if request.client else "unknown"


def rate_limit(limiter: RateLimiter, request: Request) -> None:
    if not limiter.allow(client_ip(request)):
        raise HTTPException(429, "too many requests, please slow down", headers={"Retry-After": "60"})


def require_admin(request: Request, token: str | None) -> None:
    rate_limit(admin_limiter, request)  # also slows down token guessing
    if not config.ADMIN_TOKEN or not token or not secrets.compare_digest(token, config.ADMIN_TOKEN):
        raise HTTPException(401, "admin token required")


@app.get("/health")
def health():
    return {"ok": True, "faqs": len(faq.entries), "semantic": faq.semantic is not None}


@app.post("/ask")
def ask(body: AskIn, request: Request):
    rate_limit(ask_limiter, request)
    m = faq.ask(body.question)
    if m.answered:
        return {"answered": True, "answer": m.answer, "matched": m.question, "score": m.score, "method": m.method}
    misses.add("web", body.question, m.score)
    text = config.SUGGEST if m.suggestions else config.FALLBACK
    return {"answered": False, "answer": text, "suggestions": m.suggestions}


@app.get("/questions")
def questions():
    """Starter chips for the widget."""
    return [e["question"] for e in faq.entries]


@app.post("/admin/reload")
def reload(request: Request, x_admin_token: str | None = Header(None)):
    require_admin(request, x_admin_token)
    try:
        return {"reloaded": faq.reload()}
    except Exception as e:  # bad JSON, wrong types, model failure: previous list keeps serving
        raise HTTPException(400, f"faq.json invalid, kept previous version: {e}")


@app.get("/admin/misses")
def recent_misses(request: Request, x_admin_token: str | None = Header(None)):
    require_admin(request, x_admin_token)
    return misses.recent()


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "static", html=True), name="static")
