# FAQ Bot — self-hosted chat widget for your website

Answers questions **only** from `data/faq.json`. No generative LLM, no paid API.
If it isn't confident, it says so, offers close matches, and logs the question for review.

```
 your website ── widget.js ── HTTPS ──► Caddy ──► API (FastAPI) ─► 1. fuzzy (rapidfuzz)   ─► data/faq.json
                                        (VPS)                     2. semantic (MiniLM)
                                                                  └─► data/misses.db (unanswered questions)
```

Everything runs on your VPS: no third-party services, no API keys, no per-request cost.

## TLDR

Run these commands in **Bash over SSH on your Linux VPS**, from `~/faq-bot` (or your actual
deployment directory). Replace `faq.example.com` with your bot's domain. For a new server,
complete [Deploy on a VPS](#deploy-on-a-vps) first to configure Docker, `.env`, permissions, DNS, and HTTPS.
That setup reserves host UID/GID `10001` with a non-login `faqbot` account, so mounted data
has a named owner on the VPS. See [Reserve the host service account](#reserve-the-host-service-account)
for the one-time setup, including if you already deployed using numeric ownership.

### Start the service

```bash
cd ~/faq-bot
# Choose ONE, matching your proxy setup:
docker compose --profile https up -d --build   # bundled Caddy handles HTTPS
# OR:
docker compose up -d --build api               # existing Nginx/Caddy handles HTTPS
```

Check that it is running:

```bash
docker compose ps
docker compose logs --tail=100 api
curl --fail --show-error http://127.0.0.1:8000/health
curl --fail --show-error https://faq.example.com/health
```

Health should report `ok: true` and, when enabled, `semantic: true`. Containers use
`restart: unless-stopped`; Docker must also start at VPS boot. To restart an unchanged API,
use `docker compose restart api`. To apply `.env` edits, use
`docker compose up -d --force-recreate api` instead.

### Update during maintenance

1. [Back up the working release](#1-back-up-the-working-release), including `.env`, `data/`,
   and the rollback image. That procedure briefly stops the API for a consistent database backup.
2. Fetch or upload the updated source using [Transfer or fetch the new release](#2-transfer-or-fetch-the-new-release).
   For a Git deployment, review `git status --short`, preserve production edits, record
   `git rev-parse HEAD`, then run `git pull --ff-only`. For uploads, omit the initial FAQ copy
   and merge configuration changes. Preserve the production `.env` and `data/`.
3. Run each command below separately; continue only if the previous command succeeds:

```bash
docker compose config --quiet
docker compose build api
docker compose up -d --no-deps api
docker compose logs --tail=100 api
curl --fail --show-error http://127.0.0.1:8000/health
curl --fail --show-error https://faq.example.com/health
```

The build runs while the old API serves; replacing its container causes a short interruption.
Test a known question and the website widget afterward. If you host a separate copy of
`static/widget.js` on your website, copy the updated file there and redeploy the website too.
FAQ-only edits to `data/faq.json` load on the next question without a restart.
For proxy/Compose changes, a custom semantic model, or rollback, follow
[Update an existing deployment](#update-an-existing-deployment). Do not run `docker compose down -v`;
it deletes the bundled Caddy certificate volume.

### Review unanswered questions

The FAQ answers live in `data/faq.json`. Unanswered questions (including responses offering
suggestions) live in **`~/faq-bot/data/misses.db`** with the default configuration. Successful
answers are not logged. There is no admin dashboard; review the JSON in your terminal.

To view the **latest 50**, enter the `ADMIN_TOKEN` from your VPS `.env` when prompted:

```bash
read -r -s -p 'Admin token: ' ADMIN_TOKEN; printf '\n'
curl --fail --show-error -H "X-Admin-Token: $ADMIN_TOKEN" https://faq.example.com/admin/misses
unset ADMIN_TOKEN
```

The result includes `ts` (UTC), `channel`, `question`, and `best_score`, newest first.
An empty array means no retained unanswered questions. A 401 means the token is missing,
incorrect, or admin access is disabled (`ADMIN_TOKEN=`); after changing `.env`, recreate the API.

To review **all retained rows**, or when admin access is disabled, query SQLite read-only
inside the running API container (no extra database tools needed):

```bash
docker compose exec -T api python - <<'PY'
import json, os, sqlite3
from pathlib import Path
path = Path(os.getenv("DB_PATH", "data/misses.db")).resolve()
with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
    db.row_factory = sqlite3.Row
    rows = db.execute("SELECT ts, channel, question, best_score FROM misses ORDER BY id DESC")
    print(json.dumps([dict(row) for row in rows], ensure_ascii=False, indent=2))
PY
```

Use repeated questions to add aliases or new answers in `data/faq.json`. Adding an FAQ does
not mark or remove old misses. By default, cleanup runs at startup and every 100 logged misses,
removing rows older than 90 days and keeping up to 10,000 rows. These limits are configured by
`MISSES_RETENTION_DAYS` and `MISSES_MAX_ROWS`. Keep the database and any exports private;
visitor questions can contain personal information.

## How matching works

1. **Exact match** on the normalized question or any alias → answer.
2. **Fuzzy** — two scores per entry, keeping the higher:
   - `token_set_ratio` on keywords (filler words like "what/do/you" removed) — handles rephrasing and word order.
     It is discounted when the two sides only share some of their words, so one common word ("ai", "experience")
     isn't enough: "do you have experience with kubernetes" is not answered with the ERP entry.
   - `ratio` on the full sentence — handles typos ("wher are you basd")

   Answer if the best score ≥ `MATCH_THRESHOLD` (default 80) **and** beats the runner-up by 5+ points.
   A near-tie ("experience?" → years of experience vs ERP experience) returns "Did you mean…" choices instead of guessing.
3. **Semantic** (only if fuzzy found nothing) — cosine similarity between sentence embeddings from
   all-MiniLM-L6-v2, run locally through ONNX. Catches different wording with the same meaning
   ("can I hire you for a project" → "Are you available for work?", "which city do you live in" → "Where are you based?"). Answers if similarity ≥ `SEMANTIC_THRESHOLD`
   (default 0.65) and beats the runner-up by 0.05. It only ever *picks* an existing answer; it never writes one.
   MiniLM is small, so it misses looser paraphrases: "do you take freelance gigs" scores only 0.38 against
   "Are you available for work?", lower than some unrelated questions. Lowering the threshold to catch those
   lets wrong answers through; add the wording as an alias instead.
4. Nothing confident → fallback message, close suggestions, and a row in `misses.db`.

## Resource use

| Mode | RAM, API process (approx.) | Docker image (approx.) |
|---|---|---|
| `SEMANTIC=off` (fuzzy only) | ~60 MB | ~200 MB |
| `SEMANTIC=on` (MiniLM via fastembed/ONNX, no PyTorch) | ~150–250 MB (measured 244 MB) | ~700 MB (measured 718 MB) |

The model (~90 MB) is downloaded **at build time** and baked into the image, so the server never fetches it at runtime.
A 1 GB VPS is enough; check spare RAM with `free -h`.

## Tune thresholds before going live

```bash
python -m app.tune "do you take freelance gigs" "best pizza near me"
python -m app.tune      # interactive: type questions, see fuzzy + semantic scores
```

Ask 15–20 real questions and 5–10 unrelated ones. Set `SEMANTIC_THRESHOLD` between the lowest correct
match and the highest unrelated one, leaning high: a "please rephrase" is cheaper than a wrong answer.
`tests/test_semantic.py` has real-model tests that run whenever MiniLM can be downloaded; add your own cases there.

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env            # set ADMIN_TOKEN (32+ random chars) or leave it empty
set -a; . ./.env; set +a
uvicorn app.api:app --reload    # open http://localhost:8000 and click the chat bubble
pytest -q
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # set ADMIN_TOKEN (32+ random chars) or leave it empty
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"   # generates a token
.venv\Scripts\python.exe -m uvicorn app.api:app --reload --env-file .env         # open http://localhost:8000
.venv\Scripts\python.exe -m pytest -q
```

`--env-file` makes uvicorn read `.env` itself (python-dotenv comes with `uvicorn[standard]`), so nothing is set in
your PowerShell session and the tests run with their own defaults. If you'd rather load `.env` into the current
window (it stays set until you close it), this does what `set -a; . ./.env; set +a` does in bash:

```powershell
Get-Content .env | Where-Object { $_ -match '^\s*[^#\s][^=]*=' } | ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$($name.Trim())" $value.Trim() }
```

The first start downloads MiniLM (~90 MB) into `models/`. No internet on first start → it logs a warning and
runs fuzzy-only.

## Edit the FAQ

Answers support line breaks (`\n` in JSON, or `\n\n` for a paragraph break)
and labeled links: `[explainer video](https://example.com/video)` displays
only the clickable label. Plain HTTP/HTTPS URLs also become links. HTML is
displayed as text, and only HTTP/HTTPS link destinations are clickable.
The typing animation shows labels; links become clickable when the reply finishes.

Edit `data/faq.json` (on the VPS it's the mounted `./data` folder). The API notices the change on the next question, so no restart is needed.
A broken edit (bad JSON, missing answer, `aliases` that isn't a list of strings) is ignored with a warning
in the log, and the previous list keeps serving.

```json
{ "question": "Where are you based?",
  "aliases": ["location", "what timezone are you in"],
  "answer": "Sidoarjo, Indonesia (UTC+7)." }
```

Add aliases using the wording from unanswered questions:

```bash
curl -H "X-Admin-Token: $ADMIN_TOKEN" https://faq.example.com/admin/misses
```

To validate an edit right away (returns an error if the JSON is broken):

```bash
curl -X POST -H "X-Admin-Token: $ADMIN_TOKEN" https://faq.example.com/admin/reload
```

## Add to your website

**Recommended:** copy `static/widget.js` into your website's own files and point it at the bot with `data-api`:

```html
<script src="/js/widget.js" data-api="https://faq.example.com" data-title="Ask me anything" defer></script>
```

Why: a `<script>` loaded from the bot's server runs with full access to your website. If that VPS were ever
compromised, an attacker could change `widget.js` and run their own code on your site. With a local copy, the
worst they can do is change the bot's answers. (Re-copy the file when you update the widget.)

Loading it straight from the bot also works, if you accept that trade-off:

```html
<script src="https://faq.example.com/widget.js" data-title="Ask me anything" defer></script>
```

The widget uses Shadow DOM so your site's CSS won't break it, follows light/dark mode, and works on phones.
Once the page fully loads, it opens with a short introduction and closes after eight seconds.
Interacting with the chat cancels the automatic close; visitors can reopen it anytime by clicking the avatar.
Set `CORS_ORIGINS` to your site's origin (e.g. `https://perdhevi.com`); the default allows no other sites.

## Security and privacy

- **Admin token:** the app refuses to start if `ADMIN_TOKEN` is a placeholder, a simple pattern
  (like `1234567890...`), or under 32 characters.
  Leave it empty to turn `/admin/*` off. Optionally restrict `/admin/*` to your IP (commented example in `Caddyfile`).
- **Abuse limits:** `/ask` allows `ASK_RATE_LIMIT` questions per visitor IP per minute (default 20), admin
  calls `ADMIN_RATE_LIMIT` (default 10). Requests over `MAX_BODY_BYTES` (4 KB) are rejected, both by Caddy and
  by the API. The container is capped at 1 CPU and 512 MB, so a flood can't starve other apps on the VPS.
- **Visitor data:** unanswered questions are stored in `misses.db` and may contain personal data people
  typed. Rows older than `MISSES_RETENTION_DAYS` (90) are deleted, and at most `MISSES_MAX_ROWS` are kept.
  Mention this logging in your site's privacy policy. If you ever build an HTML page for these questions,
  treat them as untrusted input (escape them), or they become stored XSS.
- **No public API docs:** `/docs` and `/openapi.json` are disabled.
- **Container:** runs as an unprivileged user (uid 10001) with a read-only filesystem, no Linux
  capabilities, and base images pinned by digest.

## Deploy on a VPS

These steps target a Linux VPS. Run the commands in **Bash on the VPS over SSH**, except the
file-upload commands explicitly marked PowerShell. Replace `faq.example.com`, `VPS_IP`, and `deploy`
with your domain, server IP, and SSH user. Run each step separately and fix errors before continuing.

### 1. Prepare the server and domain

- Have Docker Engine and the Docker Compose v2 plugin installed, plus `curl`, `openssl`, and `tar`.
  Git is needed only for the Git deployment path. Your SSH user must be able to run Docker commands.
- Check `docker version` and `docker compose version`; the Docker daemon must be running.
- Allow SSH and inbound TCP 80/443 in the VPS firewall and provider firewall. Keep port 8000 private.
- Point the subdomain's DNS A record to the VPS public IPv4 address. If you publish an AAAA record,
  it must point to working IPv6 on the same server.
- Check available memory with `free -h` and disk space with `df -h`. Allow space for image builds,
  the downloaded model, and backups in addition to the running container.
- Check listeners with `sudo ss -ltnp`. If a proxy already uses 80/443, use step 4B.
  If 8000 is occupied, choose another loopback host port in Compose, such as
  `127.0.0.1:8001:8000`, and adjust the existing proxy and local health-check URLs accordingly.

### 2. Put the project on the server

**From a Git repository**, once you have published one:

```bash
git clone <your-repository-url> ~/faq-bot
cd ~/faq-bot
```

Alternatively, deploy the project directly without using Git on the VPS.
On your Windows PC, run in PowerShell:

```powershell
Set-Location C:\temp\faq-bot
tar -czf "$env:TEMP\faq-bot-release.tar.gz" app static tests requirements.txt Dockerfile docker-compose.yml Caddyfile .env.example .dockerignore README.md
ssh deploy@VPS_IP 'mkdir -p ~/faq-bot/data'
scp "$env:TEMP\faq-bot-release.tar.gz" deploy@VPS_IP:~/faq-bot-release.tar.gz
# Initial deployment only: copy the starting FAQ, never an existing misses.db.
scp data/faq.json deploy@VPS_IP:~/faq-bot/data/faq.json
```

Then on the VPS:

```bash
cd ~/faq-bot
tar -xzf ~/faq-bot-release.tar.gz
```

### 3. Configure production settings

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 32
```

Edit `.env`: replace the example `ADMIN_TOKEN` with the generated token, or set `ADMIN_TOKEN=`
to disable admin access. **Do not use the numeric example token in production**; it is long enough
to pass the current startup check but is not secret. Set `CORS_ORIGINS` to the exact website origins,
for example `https://perdhevi.com,https://www.perdhevi.com` (no trailing slashes).
Keep `FAQ_PATH=data/faq.json` and `DB_PATH=data/misses.db` so both use the persistent mount.
Review the FAQ answers, contact details, and optional `FALLBACK_TEXT` before publishing.

#### Reserve the host service account

The Dockerfile creates the API user inside the image with UID `10001`. With normal Docker
configuration (without rootless Docker or user-namespace remapping), Linux checks that same
numeric UID when the API accesses the host's mounted `data/` directory. The API needs write
access there for its SQLite database and journal files. Creating the container user does
not create a host account or change the mounted directory's ownership.

Reserve UID/GID `10001` on the VPS with a dedicated `faqbot` account. This gives the files
a named host owner and prevents ordinary account creation from assigning that UID to
someone else. First check both the numeric IDs and the proposed name:

```bash
getent passwd 10001
getent group 10001
getent passwd faqbot
getent group faqbot
```

No output (exit status 2) means that entry was not found. **Only if all four entries are
absent**, create the group and account. Run each command separately and stop on errors:

```bash
sudo groupadd --gid 10001 faqbot
sudo useradd --uid 10001 --gid faqbot --no-create-home --shell /usr/sbin/nologin faqbot
```

These commands target Linux VPS distributions such as Debian/Ubuntu; verify that
`/usr/sbin/nologin` exists on your server. No password is set, no home directory is created,
and the account cannot use an interactive login shell.

If the account already exists, skip creation only after confirming `faqbot` has UID `10001`
and primary GID `10001`, and the `faqbot` group has GID `10001` (`id faqbot` shows the IDs).
If a name or ID belongs to an unrelated account/group, or the setup is only partially complete,
resolve that conflict before continuing; do not reuse or renumber an unrelated account.
Rootless Docker or user-namespace remapping requires permissions for the mapped host UID
instead, so do not apply this ownership recipe unchanged in those setups.

Once the account and group match, set permissions from the project directory:

```bash
cd ~/faq-bot
sudo chown -R faqbot:faqbot data
sudo chmod -R u+rwX data
docker compose config --quiet
```

If you previously ran `chown -R 10001:10001 data`, creating the matching account/group
simply gives those existing numeric owners a name; no data migration or container rebuild
is needed. Keep the host account while retaining the service's files or backups.
Use `sudo nano data/faq.json` when editing FAQ files if your SSH user lacks write permission.
The model downloads during the build, so the VPS needs outbound internet access for that step.

### 4A. Start with the bundled Caddy (ports 80/443 available)

Edit `Caddyfile` and replace `faq.example.com` with your real subdomain. Keep `reverse_proxy api:8000`.

```bash
docker compose --profile https up -d --build
docker compose --profile https ps
docker compose --profile https logs --tail=100 api caddy
```

Caddy obtains and renews the HTTPS certificate. Its state is kept in the `caddy_data` volume.
Wait for the API/model and certificate setup to finish, then continue to step 5.

### 4B. Start behind an existing proxy (ports 80/443 already used)

Start only the API:

```bash
docker compose up -d --build api
```

For an existing **host-installed Caddy**, add a site using your domain, copy the `request_body`
and `header` blocks from this project's `Caddyfile`, and use `reverse_proxy 127.0.0.1:8000`.
Validate the host configuration and reload its Caddy service.

For an existing **host-installed Nginx**, add the following to its configuration, replacing the domain.
Place `limit_req_zone` in the `http {}` context, outside the `server` block:

```nginx
limit_req_zone $binary_remote_addr zone=faqbot:10m rate=20r/m;

server {
    listen 80;
    server_name faq.example.com;
    client_max_body_size 4k;
    add_header X-Content-Type-Options nosniff always;
    location / {
        limit_req zone=faqbot burst=10 nodelay;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        # Overwrite visitor-supplied forwarding headers.
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Run `sudo nginx -t` before `sudo systemctl reload nginx`. With Certbot and its Nginx plugin
installed, run `sudo certbot --nginx -d faq.example.com` to configure HTTPS, then check
`sudo certbot renew --dry-run`. The example proxy limit applies to all requests, including widget assets.

If your existing proxy runs **inside Docker**, `127.0.0.1` refers to that proxy container, not the host.
Configure a shared Docker network and a reachable API service name for that deployment instead;
the host-proxy examples above cannot be copied unchanged. Keep the API off public interfaces.

### 5. Verify the deployment

```bash
curl --fail --show-error http://127.0.0.1:8000/health
curl --fail --show-error https://faq.example.com/health
curl --fail --show-error https://faq.example.com/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Where are you based?"}'
sudo ss -ltnp
```

Health should show `ok: true`, the current FAQ count, and `semantic: true` when `SEMANTIC=on`.
An HTTP 200 alone does not prove the model loaded; inspect `semantic` and the API logs.
The sample question should return the expected FAQ answer. Port 8000 must listen only on loopback;
from another computer, `http://VPS_IP:8000/health` must not be reachable.

Check that `/docs` returns 404 and `/admin/misses` without a token returns 401.
For enabled admin access, enter the token without saving it in shell history:

```bash
read -r -s -p 'Admin token: ' ADMIN_TOKEN; printf '\n'
curl --fail --show-error -H "X-Admin-Token: $ADMIN_TOKEN" https://faq.example.com/admin/misses
unset ADMIN_TOKEN
```

### 6. Publish the widget on your website

Follow [Add to your website](#add-to-your-website): copy `static/widget.js` to the website,
set `data-api` to your HTTPS bot URL, and deploy the website. On the actual website, test a known
question, an unrelated question, and suggestion buttons on desktop and mobile. Check the browser
console for CORS errors. A successful command-line `curl` request does not verify browser CORS.

## Update an existing deployment

Run these commands from `~/faq-bot` on the VPS. Keep the same directory and Compose project name
(`faq-bot`) so the deployment continues using the existing data and certificate volume.

| What changed | How to apply it |
|---|---|
| `data/faq.json` | Automatically loaded on the next question; no restart. Use `/admin/reload` to validate immediately. |
| `.env` | Recreate the API: `docker compose up -d --force-recreate api`. A restart alone does not load changed environment values. |
| `app/`, `static/`, `requirements.txt`, or `Dockerfile` | Back up, build, and recreate the API using the steps below. |
| Bundled `Caddyfile` | Validate and reload Caddy using the commands below. |
| `docker-compose.yml` | Review the changes, run `config --quiet`, then `up -d` with the deployment's original profile. |
| Semantic model | Set the same model in `.env` and the build argument, rebuild, then recreate the API. |
| Website's copy of `widget.js` | Re-copy it, deploy the website, and refresh or invalidate its asset cache. |

### 1. Back up the working release

This procedure briefly stops the API for a consistent SQLite backup. Caddy can stay up, but requests
may receive 502 until the API starts again. Backups contain the admin token and visitor questions;
keep them private and outside the website's public files.

```bash
cd ~/faq-bot
backup_dir="$HOME/faq-bot-backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup_dir"
chmod 700 "$HOME/faq-bot-backups" "$backup_dir"
# Keep the exact working image for rollback, even after a new build replaces its tag.
docker image tag "$(docker compose images -q api)" faq-bot-api:rollback
docker compose stop api
sudo tar -czf "$backup_dir/release.tar.gz" .env .env.example .dockerignore Caddyfile docker-compose.yml Dockerfile requirements.txt app static data
sudo chmod 600 "$backup_dir/release.tar.gz"
docker compose start api
```

Confirm the archive succeeded before changing anything. If backup fails, restart the old API with
`docker compose start api` and resolve the error. Keep a protected off-server copy as well.
The `rollback` image tag holds only the most recently saved image; do not prune it during the update.

### 2. Transfer or fetch the new release

For a Git checkout, run `git status --short`, review local changes, then `git pull --ff-only` only
when your production edits have been preserved. Do not discard server FAQ or Caddy changes to make
a pull succeed. Record the old commit with `git rev-parse HEAD` before pulling.

For file uploads, create and upload the release archive using the PowerShell commands in deployment
step 2, **omitting the initial FAQ copy**. Extract it into a separate staging directory on the VPS:

```bash
staging_dir=$(mktemp -d)
tar -xzf ~/faq-bot-release.tar.gz -C "$staging_dir"
```

Review the staged files, then copy the changed application files into `~/faq-bot`. Apply intentional
file removals too. Merge configuration changes instead of blindly replacing production `Caddyfile`
or `docker-compose.yml`. Preserve `.env` and `data/`, including `misses.db`. Compare `.env.example`
for new settings and add them to `.env` as needed; never copy the example over your production secrets.

### 3. Build and apply the update

```bash
docker compose config --quiet
docker compose build api
docker compose up -d --no-deps api
docker compose logs --tail=100 api
```

Build while the old API is still serving. If the build fails, fix it before running `up`.
Replacing the single API container causes a short interruption. These API-only commands work for
both proxy options and leave the proxy running. For Compose changes affecting bundled Caddy, use
`docker compose --profile https up -d` after reviewing and validating the new configuration.

For a **different semantic model**, replace the build command above with:

```bash
# First set this exact SEMANTIC_MODEL value in .env too.
docker compose build --build-arg SEMANTIC_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 api
docker compose up -d --no-deps --force-recreate api
```

Repeat that build argument on future rebuilds while using the custom model; Compose does not pass
`.env` values as Docker build arguments automatically. Recheck memory use and matching thresholds.

For a **bundled Caddy configuration change**:

```bash
docker compose --profile https exec caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker compose --profile https exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
```

If the file was replaced rather than edited in place and the container still sees the old bind-mounted
file, recreate Caddy with `docker compose --profile https up -d --force-recreate caddy`.
For an existing host proxy, validate and reload that proxy instead.

### 4. Check the release and update the website copy

Repeat deployment steps 5–6. Verify both local and public health, an actual answer, semantic status,
admin access if enabled, and the widget on your real website. If `static/widget.js` changed, re-copy
it to your website and deploy that site too. Keep the backup until the new release is confirmed working.

### 5. Roll back if verification fails

For an application-only update with compatible configuration/data, use the saved image immediately.
Create a temporary Compose override outside the project:

```bash
rollback_file="$HOME/faq-bot-backups/rollback.compose.yml"
printf 'services:\n  api:\n    image: faq-bot-api:rollback\n' > "$rollback_file"
docker compose -f docker-compose.yml -f "$rollback_file" up -d --no-deps --no-build --force-recreate api
```

This reuses the current `.env` and `data/`. If configuration also changed, restore the required
configuration files from the backup before recreating the API. For a full release restore, stop the
API, extract the archive into a separate recovery directory, and restore the previous source and
configuration. Restore `data/` only if necessary: doing so loses FAQ edits and logged questions made
since the backup. Remove files introduced by the failed release that were absent from the old release,
restore `faqbot:faqbot` ownership (UID/GID `10001`) on `data/`, and start using the saved image override above.
Reload or recreate the proxy too if its configuration was restored, then repeat the deployment checks.
Restore the website widget copy if that update also needs reversing. Before the next normal deployment,
restore the intended source/configuration and rebuild; the temporary override is used only when passed with `-f`.

Do not use `docker compose down -v` as an update step: it deletes the Caddy certificate volume.
Normal `up`/recreate operations preserve the mounted `data/` and named volumes.

### Troubleshooting

| Symptom | Check |
|---|---|
| Container exits immediately | `docker compose logs --tail=100 api`; check admin token, FAQ validity, and writable `data/`. |
| HTTPS/certificate failure | DNS A/AAAA records, inbound 80/443, conflicting listeners, and Caddy logs. |
| 502 from proxy | Local `/health`, API logs, and the proxy's upstream address/network. |
| Browser CORS error | Exact website origin in `.env`, API recreated after editing it, and correct HTTPS `data-api`. |
| `semantic: false` unexpectedly | Model build argument matches `.env`, model loading logs, and available memory. |
| FAQ edit ignored | Invalid JSON/schema; `/admin/reload` reports the error while the previous FAQ keeps serving. |
| Settings did not change | Recreate the API; `docker compose restart` keeps its old environment. |

## Tuning

- Too many "sorry" replies → add aliases (preferred), or lower `SEMANTIC_THRESHOLD` a little.
- Any wrong answer → check it with `python -m app.tune "<question>"`, raise whichever threshold let it through,
  and add the question to `test_never_guesses` / `test_real_model_refuses_unrelated`.
