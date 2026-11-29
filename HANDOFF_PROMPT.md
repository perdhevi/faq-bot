You are working on **faq-bot**, a self-hosted FAQ chat widget for Raditya Perdhevi's personal site (perdhevi.com). The project is at `C:\temp\faq-bot` (Windows; Python venv at `.venv`, not a git repo). Your task: **add more Q&A entries to `data/faq.json`** so the bot answers more of what visitors (recruiters, clients) ask about Raditya, without breaking the matcher or the tests.

## How the bot works (read README.md for the full picture)

- It answers **only** from `data/faq.json`. No LLM generates answers; it picks an existing entry or says it isn't sure and logs the question to `data/misses.db`.
- Format: `{"faqs": [{"question": str, "aliases": [str, ...], "answer": str}, ...]}`. `question` and `answer` must be non-empty strings; `aliases` must be a list of non-empty strings. A broken edit is rejected and the previous list keeps serving.
- Matching pipeline (`app/matcher.py`, `app/semantic.py`):
  1. **Exact** match on the normalized question or any alias (lowercased, punctuation stripped).
  2. **Fuzzy** (rapidfuzz): best of a keyword score (stopwords like what/do/you/your/is/have removed, `token_set_ratio` discounted by word-set overlap) and a full-sentence `ratio` (typos). Answers if score ≥ 80 **and** beats the runner-up entry by ≥ 5; a near-tie returns "Did you mean…" suggestions instead.
  3. **Semantic** (only when fuzzy found nothing ≥ 80): all-MiniLM-L6-v2 embeddings via ONNX/fastembed. Answers if cosine ≥ 0.65 and beats runner-up by ≥ 0.05. MiniLM misses loose paraphrases, so **aliases are the main tool** for coverage.
- Ambiguity is a feature: a "please rephrase" is better than a wrong answer.

## Current entries (20)

What do you do? · How many years of experience do you have? · Are you available for work? · What programming languages do you use? · Do you have ERP experience? · What have you built with AI? · Where are you based? · How does this chatbot work? · What services do you offer? · Do you build MCP servers or RAG systems? · Can you maintain or modernize an existing system? · Do you use databases and cloud services? · Do you do mobile or iOS development? · What is your educational background? · Where have you worked before? · What languages do you speak? · What are your working hours? · What are your rates? · Do you have client reviews? · How can I contact you?

Read `data/faq.json` first: don't duplicate a topic that already exists; extend its aliases instead.

## Verified facts about Raditya (use only these; never invent)

- Software engineer and support architect; builds AI tools and agents: MCP servers, RAG pipelines, automation bots.
- 20+ years in IT; 15+ years as Level 2 Support Architect at Trilogy (2010–2026). Earlier: Junior Developer at Kreators Software Factory, IT Engineer at Tamandayu, EDP Supervisor at United Waru Biscuit Manufactory (no dates known for these).
- Supported Everest ERP (IgniteTech): inventory, accounting, logistics.
- Languages/tech: Python, JavaScript/Node.js, Java, C#, C++, Swift, Delphi, .NET, SQL/PostgreSQL, FastAPI, LangChain/LangGraph, Docker, AWS, CI/CD, REST APIs, iOS development, software testing, prompt engineering, Claude/ChatGPT, Model Context Protocol.
- Projects: pdf-mcp (MCP server answering questions about PDFs incl. scans/charts, per-customer separation, answers cite the exact page; Python, Qdrant, Ollama, OCR + vision, Docker); a permission-aware RAG system; this FAQ bot; a 3D browser game on perdhevi.com.
- Bachelor's in Computer Science, STTS (Surabaya), 1998–2004.
- Based in Sidoarjo, East Java, Indonesia (UTC+7); remote; full-time capacity (30+ hrs/week); overlaps APAC and European hours.
- Speaks English and Indonesian fluently.
- Upwork: 21 completed jobs (fixed-price and hourly), identity verified, profile https://www.upwork.com/freelancers/~017c61ba92b2c4bb37
- Open to remote roles and freelance work in AI/agent engineering. Contact: the email already in faq.json, LinkedIn, Upwork, perdhevi.com.

**Rules for content:**
- Do **not** publish a price or hourly rate; the rates answer stays vague on purpose.
- LinkedIn URL is unknown; don't make one up.
- If a good question needs a fact not listed above (e.g. notice period, NDA policy, visa/relocation, preferred contract length), **don't guess**: list it at the end as a question for Raditya, with a suggested draft answer marked as unconfirmed.
- Answers: first person, 1–3 short sentences, plain and friendly, no marketing fluff.

## Lessons from the last round (avoid these traps)

- **Alias collisions:** a short alias that looks like another entry's words causes near-ties. Example: alias "references" made "experience?" suggest the reviews entry (fuzzy ratio ~70); fixed by changing it to "client references". Avoid single generic words ("work", "experience", "ai", "available", "projects") as aliases or in new question titles.
- **Fake embedder in `tests/test_semantic.py`:** the `CONCEPTS` dict maps words to concept slots (e.g. "available", "hire", "freelance", "gig", "contract", "work", "roles" → slot 0; "experience", "years", "erp" → slot 3; "ai", "bot", "answer" → slot 4). New questions/aliases containing those words tie with existing entries in the fake semantic tests. That's why entries were renamed to "Can you maintain or modernize an existing system?" and "Do you use databases and cloud services?" (no "work"), and aliases "work history" / "when are you available" were dropped.
- Tests that must keep passing include: `test_never_guesses` (e.g. "do you know kubernetes", "what is AI", "what experience do you have with react", "where is the location of the office" must **not** be answered) and `test_ambiguous_question_offers_choices` ("experience?" must return exactly the years + ERP suggestions).
- Prefer fixing the data over changing tests. Only change a test if a new alias legitimately makes its phrase match earlier in the pipeline, and say so.

## Workflow

1. Read `README.md`, `data/faq.json`, `app/matcher.py`, `tests/test_matcher.py`, `tests/test_semantic.py`.
2. Back up `data/faq.json` before editing.
3. Add entries (and aliases to existing ones). Aim for realistic visitor questions: recruiter screening questions, client pre-sales questions, project details, ways of working.
4. Check wording with the tuner (shows fuzzy + semantic scores per entry):
   `.venv/Scripts/python.exe -m app.tune "question one" "question two"`
   Try several paraphrases per new entry plus a few unrelated questions that must stay unanswered.
5. Run the tests: `.venv/Scripts/python.exe -m pytest -q` (all must pass; currently 55). Semantic real-model tests download MiniLM into `models/` on first run.
6. Optionally add a couple of new cases to `test_answers` / `test_real_model_paraphrases` for the entries you add.
7. Report: entries added/changed, test result, and the list of open questions for Raditya.
