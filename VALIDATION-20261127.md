# FAQ bot: TickTick tasks checked against the code (Nov 27, 2026)

Source: TickTick project **FAQ chat widget** (steps 1–10), plus two related tasks in other projects.
What I checked: read the code, ran the tests (`55 passed`), ran the tuner on 12 new rephrasings, started the
API on a test port and called every endpoint. Docker was tested later the same day (see step 7 results).

## Summary

| # | TickTick task | Status | What's missing |
|---|---|---|---|
| 1 | Write the FAQ: 15–20 Q&A pairs as JSON | ✅ Done (ticked) | Nothing. 25 entries now |
| 2 | Repo + FastAPI skeleton; /ask stub | ⚠️ Code done, no repo | `C:\temp\faq-bot` is not a git repo and has no GitHub remote |
| 3 | Embed FAQ with all-MiniLM; /ask returns best match + score | ✅ Done | Score is only returned on answered questions (unanswered ones log it to misses.db) |
| 4 | Similarity threshold + fallback; test 10 rephrasings | ✅ Done (fixed Nov 27) | Fallback now gives the email. Only 4 real-model rephrasings are in the automated tests |
| 5 | Widget: vanilla JS chat bubble calling /ask locally | ✅ Done | Check it in a browser (scenario 5) |
| 6 | Add widget to perdhevi.com landing page (local preview) | ❌ Not started | No `widget.js` anywhere in `C:\temp\Lander` |
| 7 | Dockerfile; container runs locally with model baked in | ✅ Done (verified Nov 27) | Nothing. Built, ran offline with semantic on, compose checks passed |
| 8 | Deploy to VPS behind Caddy (HTTPS, CORS for perdhevi.com) | ❌ Not done | Caddyfile still says `faq.example.com` (compose `name: faq-bot` added Nov 27) |
| 9 | Rate limit + log unanswered questions | ✅ Done | Behind the proxy, check that the real visitor IP is used (scenario 9b, after step 8) |
| 10 | Ship widget live on homepage; README with demo GIF | ❌ Not started | No GIF (README domain and health example fixed Nov 27) |

Related tasks in other projects:
- **Docker/K8s showcase, step 1** "Reuse FAQ bot image; add Postgres/pgvector": not started. Needs step 7 first.
  `docker-compose.yml` has no Postgres service.
- **incremental-rag-indexer, P2·30** "Abstain: score threshold or reranker": belongs to the RAG indexer, not this
  code. The FAQ bot already refuses to answer below its thresholds, but there's no false-answer vs recall chart.

---

## Setup for scenarios 3–5 and 9

Terminal A: start the API with a low rate limit and a throwaway misses database.

```powershell
cd C:\temp\faq-bot
$env:ADMIN_TOKEN = .venv\Scripts\python.exe -c "import secrets;print(secrets.token_urlsafe(32))"
$env:ASK_RATE_LIMIT = "5"
$env:DB_PATH = "$env:TEMP\faq-validate.db"
$env:ADMIN_TOKEN    # copy this value for Terminal B
.venv\Scripts\python.exe -m uvicorn app.api:app --port 8000
```

Expected: no errors in the log. The first start may take a few seconds while MiniLM loads.

Terminal B: helper commands.

```powershell
$env:ADMIN_TOKEN = "<paste the token from Terminal A>"
function Send-Question($q) { Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask -ContentType 'application/json' -Body (@{question=$q} | ConvertTo-Json) }
function Get-Misses { Invoke-RestMethod -Uri http://localhost:8000/admin/misses -Headers @{'X-Admin-Token'=$env:ADMIN_TOKEN} }
```

When you're done, stop Terminal A with Ctrl+C and delete `$env:TEMP\faq-validate.db`.

---

## Step 1: FAQ JSON

1. `.venv\Scripts\python.exe -c "import json;d=json.load(open('data/faq.json',encoding='utf-8'));print(len(d['faqs']))"`
   **Expected:** `25`.
2. Open `data/faq.json`. Each entry has `question`, `answer`, `aliases`. Read every answer for facts that are wrong or out of date
   (rates must stay vague; nothing about LinkedIn URL).
3. Topics the task named: who you are, services, stack, availability, rates/contact. **Expected:** all present.

**Verdict:** correct.

## Step 2: Repo + FastAPI skeleton

1. `git -C C:\temp\faq-bot status` → **Currently:** "not a git repository". That's the gap.
2. The /ask part is past the stub stage; it's covered by scenario 3.

**To close it:** `git init`, first commit (`.gitignore` already excludes `.env`, `misses.db`, `models/`), push to a
new GitHub repo. Step 10 and the Docker/K8s showcase (GitHub Actions) both need this.

## Step 3: MiniLM embeddings, /ask returns best match + score

1. `Invoke-RestMethod http://localhost:8000/health`
   **Expected:** `ok: True, faqs: 25, semantic: True`. If `semantic` is `False`, MiniLM didn't load (check Terminal A's log).
2. `Send-Question "which city do you live in"`
   **Expected:** `answered: True`, `matched: Where are you based?`, `method: semantic`, `score` ≈ 78.
   This proves the embedding stage runs, because fuzzy only scores 75 here (below 80).
3. `Send-Question "wher are you basd"`
   **Expected:** `matched: Where are you based?`, `method: fuzzy`, `score` ≈ 94.
4. `Send-Question "What do you do?"` → **Expected:** `method: exact`, `score: 100`.

**Verdict:** correct. Note: semantic scores show as cosine × 100. Unanswered replies don't include `score`.

## Step 4: Threshold, fallback, 10 rephrasings

**4a. Rephrasings that are not aliases** (I ran these through the tuner today):

| Question | Expected result |
|---|---|
| what city are you from | Where are you based? (semantic) |
| how long have you worked in software | How many years of experience do you have? (semantic) |
| which languages do you code in | What programming languages do you use? (semantic) |
| what do you charge per hour | What are your rates? (semantic) |
| whats the best way to get in touch | How can I contact you? (semantic) |
| do you know bahasa indonesia | What languages do you speak? (fuzzy) |
| what did you study at university | What is your educational background? (semantic) |
| what is the pdf mcp thing | What does your pdf-mcp project do? (fuzzy) |
| can you fix my old legacy app | Can you maintain or modernize an existing system? (semantic) |
| do you write swift apps | Do you do mobile or iOS development? (semantic) |

Run each with `Send-Question "<question>"`. **Expected:** `answered: True` and the `matched` value above. Today: 10/10.

**4b. Must not answer:**

```powershell
"best pizza near me","do you know kubernetes","what is AI","what experience do you have with react","where is the location of the office" | ForEach-Object { Send-Question $_ }
```

**Expected:** all `answered: False`, with the fallback text, which now ends with "or email me at raditya.perdhevi@gmail.com? Your question has been noted for review." 

**4c. Ambiguous question:** `Send-Question "do you have experience"` or `"experience?"`.
With MiniLM on, `"experience?"` is answered with the years entry (semantic 0.66). With `SEMANTIC=off` it returns two
suggestions (years + ERP). This is known and the tests accept it.

**4d. Fixed on Nov 27 (re-check these):**
- `Send-Question "could you work on my project"` → **Expected:** `matched: Are you available for work?` (fuzzy).
  Also `"can you help me with a project"` and `"would you work on my startup project"`. Before, it suggested "What have you built with AI?".
- Fallback now offers the email (see 4b). Override with `FALLBACK_TEXT` in `.env`.
- Suggestion reply is now "I'm not sure I understood. Did you mean:", which reads fine with one chip or several.

**4e. Also fixed on Nov 27 (these were wrong before):** aliases added to "What have you built with AI?".
- `Send-Question "what are you working on"` → **Expected:** `matched: What have you built with AI?`. Before: working hours.
- `Send-Question "what are you working on right now"` → same entry (fuzzy).
- `Send-Question "what projects have you done"` / `"what projects have you worked on"` → same entry. Before: services.
- Neighbours that must not move: `"what are your working hours"` → working hours; `"what hours do you work"` → working hours;
  `"what kind of projects do you take"` → services; `"what are you learning these days"` → currently studying.

**4f. Suggestions only (same as before; acceptable, the right entry is offered first):**
- `"are you working full time"` → chips: working hours, availability, reviews.
- `"what projects do you take on"` → chips: availability, services.
- `"do you have a portfolio of projects"` → chips: built with AI, services, availability.
- `"are you in asia time"` → chip: Where are you based?

**Verdict:** threshold and fallback correct; no known wrong answers in these checks.

## Step 5: Widget

1. With Terminal A running, open http://localhost:8000 in a browser.
2. Click the round button bottom-right. **Expected:** panel opens, "Hi! Ask a question, or pick one below." and 4 chips.
3. Click a chip. **Expected:** your question bubble, then the answer.
4. Type `which city do you live in`, press Enter. **Expected:** Sidoarjo answer.
5. Type `best pizza near me`. **Expected:** fallback text, no chips.
6. Type `do you have a portfolio of projects`. **Expected:** "I'm not sure I understood. Did you mean:" + up to 3 chips; clicking one answers it.
7. Send 6 quick questions in a row (rate limit is 5/min in this setup). **Expected:** "You're sending questions too fast…".
8. Stop Terminal A, send a question. **Expected:** "Can't reach the server right now…".
9. Switch your OS to dark mode. **Expected:** widget turns dark. Narrow the window to phone width. **Expected:** panel fits.

**Verdict:** correct (checked in code; the browser steps above are for you to confirm).

## Step 6: Widget on the Lander page (local preview)

**Currently:** not started. To validate once done:
1. Copy `static/widget.js` to `C:\temp\Lander\public\js\widget.js`.
2. In `C:\temp\Lander\index.html`, before `</body>`:
   `<script src="/js/widget.js" data-api="http://localhost:8000" data-title="Ask me anything" defer></script>`
3. Start the FAQ API with `$env:CORS_ORIGINS = "http://localhost:5173"` (Vite's port; check what `npm run dev` prints).
4. `cd C:\temp\Lander`, `npm run dev`, open the printed URL.
5. **Expected:** chat bubble shows on the landing page, answers work, and the browser console (F12) shows no CORS error.
6. **Negative check:** restart the API without `CORS_ORIGINS`. **Expected:** "Can't reach the server" and a CORS error in the console.
   This proves CORS is what lets the site in.
7. Check the 3D scene still runs and the bubble doesn't cover controls (nipplejs joystick on mobile).

## Step 7: Docker image with the model baked in

**Results, Nov 27 (Docker 29.9.3):**
- `docker build`: succeeded; build context 32 KB (`.dockerignore` works); model layer 91 MB; image 718 MB.
- Offline run (`--network none --read-only --cap-drop ALL`, 512 MB, 128 pids): `/health` →
  `{"ok":true,"faqs":25,"semantic":true}`. Internet lookups fail inside the container, so the model really is baked in.
  Semantic answer works ("which city do you live in" → Where are you based?, method semantic).
- Runs as uid 10001; writing to `/srv/app` fails (read-only); `misses.db` created in the mounted `data/`.
- Memory 244 MB of 512 MB, 60 pids.
- `docker compose up -d` (API only): project `faq-bot`, port `127.0.0.1:8000` only, mem 512 MB, 1 CPU, pids 128,
  read-only, caps dropped, no-new-privileges. CORS preflight from `https://perdhevi.com` → 200 with allow-origin;
  from another origin → 400. `/admin/misses` 401 without token, 200 with; `/admin/reload` → 25; `/docs` 404; 5 KB body → 413.
- Not tested: the Caddy (`--profile https`) service, because the Caddyfile still has the placeholder domain. Test it on the VPS in step 8.

To repeat the checks yourself:

1. Start Docker Desktop.
2. `docker build -t faq-bot:local C:\temp\faq-bot`. **Expected:** succeeds; the "Bake the ~90 MB ONNX MiniLM" step downloads the model.
3. Prove the model is baked in: run **with no network**, read-only, like production:

```powershell
docker run --rm -d --name faqtest --network none --read-only --tmpfs /tmp -v C:\temp\faq-bot\data:/srv/data faq-bot:local
```

```powershell
docker exec faqtest python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/health').read())"
```

   **Expected:** `{"ok":true,"faqs":25,"semantic":true}`. `semantic:false` means the model isn't in the image or
   can't be read as uid 10001.
4. `docker logs faqtest` → **Expected:** "Semantic matching on", no "unavailable" warning, no permission errors on `/srv/data`.
5. `docker image ls faq-bot:local` → **Expected:** roughly 500 MB.
6. `docker stop faqtest`.

Note: on Windows the data folder mount has no uid problem; on the VPS you must `chown -R 10001:10001 data` first.

## Step 8: VPS behind Caddy

**Currently:** not deployed. Config already meets the shared-VPS rules: port bound to `127.0.0.1:8000`,
`mem_limit: 512m`, `pids_limit: 128`, read-only, `cap_drop: ALL`. Still to do (`name: faq-bot` was added to `docker-compose.yml` on Nov 27):
- Replace `faq.example.com` in `Caddyfile` with your subdomain.
- `.env`: `CORS_ORIGINS=https://perdhevi.com` (now the `.env.example` default; add `https://www.perdhevi.com` if the site uses www), real `ADMIN_TOKEN`.
- If the VPS already has a proxy on 80/443 (JobHunt), don't use `--profile https`; add a site to that proxy instead.

Validation after deploy (from your PC):
1. `Invoke-RestMethod https://<subdomain>/health` → `ok: True, faqs: 25, semantic: True`.
2. On the VPS: `ss -tlnp | grep 8000` → **Expected:** `127.0.0.1:8000` only. From your PC, `http://<VPS-IP>:8000/health` must fail.
3. CORS from the real site: on https://perdhevi.com, open F12 console, run
   `fetch('https://<subdomain>/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"question":"where are you based"}'}).then(r=>r.json()).then(console.log)`
   **Expected:** the answer object.
4. Same command from another site's console (e.g. example.com). **Expected:** CORS error.
5. `https://<subdomain>/docs` → 404. `/admin/misses` without the header → 401.
6. On the VPS: `docker stats --no-stream` → faq-bot memory well under 512 MB. `docker compose ls` → shows project `faq-bot`.
7. Certificate: browser shows a valid HTTPS lock.

## Step 9: Rate limit + unanswered log

**9a. Locally** (Terminal A running, limit 5/min):
1. Ask `do you know kubernetes` and `recipe for nasi goreng`.
2. `Get-Misses` → **Expected:** both questions listed, newest first, with `best_score`.
3. Answered questions must **not** appear there: ask `where are you based`, run `Get-Misses` again. **Expected:** no new row.
4. Rate limit:
   ```powershell
   1..7 | ForEach-Object { try { Send-Question "hi" | Out-Null; "200" } catch { $_.Exception.Response.StatusCode.value__ } }
   ```
   **Expected:** a few `200`, then `429` (5 per minute total, counting earlier questions). Wait 60 s: works again.
5. `Invoke-RestMethod http://localhost:8000/admin/misses` without the header → **Expected:** 401 error.
6. Big body: `Send-Question ("x" * 5000)` → **Expected:** error 413 or 422.

**9b. On the VPS (after step 8):** send 21 questions within a minute from your phone (mobile data). **Expected:** the
21st is refused, while your PC on another network still gets answers. That proves the limit is per real visitor IP,
not per proxy IP.

**Verdict:** correct locally (I got `200 200 429` and the misses rows today).

## Step 10: Ship live + README GIF

**Currently:** not started. When done, check:
1. https://perdhevi.com shows the bubble; scenario 5 steps 2–6 pass on the live site, on desktop and phone.
2. README has the demo GIF. (Domain and health example were fixed on Nov 27.)
3. A week after launch: `Get-Misses` (against the live URL) shows real visitor questions; turn them into aliases.
