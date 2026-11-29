import json
import os
import secrets
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.matcher import FAQ

FAQ_FILE = Path(__file__).parent.parent / "data" / "faq.json"
TOKEN = secrets.token_urlsafe(32)


def reload_api():
    import importlib
    import app.config, app.api
    importlib.reload(app.config)
    return importlib.reload(app.api)


@pytest.fixture
def faq():
    return FAQ(FAQ_FILE)


@pytest.mark.parametrize("q, expected", [
    ("What do you do?", "What do you do?"),                                  # exact
    ("what do you do", "What do you do?"),                                   # punctuation/case
    ("how many years experience do u have", "How many years of experience do you have?"),
    ("are you open to remote work?", "Are you available for work?"),         # alias
    ("whats your tech stack", "What programming languages do you use?"),
    ("does this bot use chatgpt?", "How does this chatbot work?"),
    ("wher are you basd", "Where are you based?"),                           # typos
    ("what's your job", "What do you do?"),
])
def test_answers(faq, q, expected):
    m = faq.ask(q)
    assert m.answered, (q, m)
    assert m.question == expected


@pytest.mark.parametrize("q", [
    "what's the weather in Jakarta",
    "recipe for nasi goreng",
    "asdfgh",
    "best pizza near me",
    "do you know kubernetes",
    "",
    # A shared keyword alone must not be enough (token_set_ratio scored these 100 via subset match):
    "what is AI",
    "do you use AI at work",
    "can AI replace programmers",
    "will AI take my job",
    "do you have experience with kubernetes",
    "what experience do you have with react",
    "where is the location of the office",
])
def test_never_guesses(faq, q):
    assert not faq.ask(q).answered


def test_partial_keyword_overlap_suggests_instead_of_answering(faq):
    # Fuzzy alone only shares "hire" with an alias: offer it, don't assert it (semantic answers this one).
    m = faq.ask("can i hire you for a project")
    assert not m.answered and "Are you available for work?" in m.suggestions


def test_ambiguous_question_offers_choices(faq):
    m = faq.ask("experience?")  # matches both the years-of-experience and ERP entries
    assert not m.answered
    assert "How many years of experience do you have?" in m.suggestions
    assert "Do you have ERP experience?" in m.suggestions


def test_bad_edit_keeps_old_list(tmp_path):
    f = tmp_path / "faq.json"
    f.write_text(json.dumps({"faqs": [{"question": "Hello there", "answer": "Hi"}]}))
    faq = FAQ(f)
    time.sleep(0.01)
    f.write_text("{ not json")
    os.utime(f, None)
    assert faq.ask("hello there").answer == "Hi"


def test_auto_reload(tmp_path):
    f = tmp_path / "faq.json"
    f.write_text(json.dumps([{"question": "Hello there", "answer": "Hi"}]))
    faq = FAQ(f)
    f.write_text(json.dumps([{"question": "Hello there", "answer": "Updated"}]))
    os.utime(f, (time.time() + 5, time.time() + 5))
    assert faq.ask("hello there").answer == "Updated"


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "m.db"))
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    monkeypatch.setenv("SEMANTIC", "off")
    c = TestClient(reload_api().app)

    assert c.post("/ask", json={"question": "where are you based"}).json()["answered"]
    miss = c.post("/ask", json={"question": "best pizza near me"}).json()
    assert not miss["answered"] and "rephrase" in miss["answer"]
    amb = c.post("/ask", json={"question": "experience?"}).json()
    assert amb["answer"].endswith("Did you mean:") and len(amb["suggestions"]) == 2
    assert c.get("/admin/misses").status_code == 401
    rows = c.get("/admin/misses", headers={"X-Admin-Token": TOKEN}).json()
    assert "best pizza near me" in [r["question"] for r in rows]
    assert c.get("/widget.js").status_code == 200


@pytest.mark.parametrize("bad", [
    {"faqs": [{"question": "Hello there", "answer": "Hi", "aliases": None}]},
    {"faqs": [{"question": "Hello there", "answer": 42}]},
    {"faqs": ["just a string"]},
    {"faqs": {"question": "not a list"}},
])
def test_wrong_types_keep_old_list_and_stay_up(tmp_path, bad):
    f = tmp_path / "faq.json"
    f.write_text(json.dumps({"faqs": [{"question": "Hello there", "answer": "Hi"}]}))
    faq = FAQ(f)
    f.write_text(json.dumps(bad))
    os.utime(f, (time.time() + 5, time.time() + 5))
    for _ in range(3):  # rejected once, then not re-parsed on every request
        assert faq.ask("hello there").answer == "Hi"
    with pytest.raises(ValueError):
        faq.reload()  # /admin/reload still reports the problem


@pytest.fixture
def api_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "m.db"))
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    monkeypatch.setenv("SEMANTIC", "off")
    return monkeypatch


@pytest.mark.parametrize("token", ["change-me-to-a-long-random-string", "short-token",
                                   "12345678901234567890123456789012", "a" * 40, "abcabcabcabcabcabcabcabcabcabcabc"])
def test_weak_admin_token_refuses_to_start(api_env, token):
    api_env.setenv("ADMIN_TOKEN", token)
    with pytest.raises(RuntimeError, match="ADMIN_TOKEN"):
        reload_api()


def test_api_docs_are_not_public(api_env):
    c = TestClient(reload_api().app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404, path


def test_cors_defaults_to_same_origin(api_env):
    api_env.delenv("CORS_ORIGINS", raising=False)
    c = TestClient(reload_api().app)
    r = c.post("/ask", json={"question": "hi"}, headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_ask_is_rate_limited(api_env):
    api_env.setenv("ASK_RATE_LIMIT", "3")
    c = TestClient(reload_api().app)
    codes = [c.post("/ask", json={"question": "best pizza"}).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_admin_is_rate_limited(api_env):
    api_env.setenv("ADMIN_RATE_LIMIT", "2")
    c = TestClient(reload_api().app)
    codes = [c.get("/admin/misses", headers={"X-Admin-Token": "guess"}).status_code for _ in range(3)]
    assert codes == [401, 401, 429]


def test_large_body_rejected(api_env):
    c = TestClient(reload_api().app)
    big = json.dumps({"question": "hi", "pad": "A" * 1_000_000})
    assert c.post("/ask", content=big, headers={"Content-Type": "application/json"}).status_code == 413

    def chunks():  # no Content-Length: counted while streaming
        yield b'{"question": "hi", "pad": "'
        for _ in range(100):
            yield b"A" * 10_000
        yield b'"}'
    assert c.post("/ask", content=chunks(), headers={"Content-Type": "application/json"}).status_code == 413


def test_misses_are_bounded(tmp_path):
    from app.misses import MissLog
    log = MissLog(tmp_path / "m.db", max_rows=50, retention_days=30)
    log._db.execute("INSERT INTO misses (ts, channel, question, best_score) VALUES "
                    "(datetime('now', '-31 days'), 'web', 'old question', 0)")
    for i in range(299):
        log.add("web", f"q{i}", 0)
    count = log._db.execute("SELECT COUNT(*) FROM misses").fetchone()[0]
    assert count <= 50 + 100  # pruned every 100 inserts
    assert "old question" not in [r["question"] for r in log.recent(1000)]
