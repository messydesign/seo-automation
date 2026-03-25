# Heroku + Slack + Google Slides

Deploy the Flask app with **gunicorn**, **`$PORT`**, and secrets in **Config Vars**. After deploy, import **Slack** from **`slack-manifest.yaml`** (edit the hostname first). **Slides** use the same placeholders as in **[docs/SLIDES.md](docs/SLIDES.md)**; set `SLIDES_PRESENTATION_ID` on Heroku or `slides.presentation_id` in `config.yaml`.

---

## End-to-end order (do this once)

1. **GCP:** Enable **Google Slides API** (same project as the service account).  
2. **Git + Heroku:** Commit, create app, push (see §0–1).  
3. **Config vars:** Set `GOOGLE_SERVICE_ACCOUNT_JSON`, `MOZ_API_TOKEN`, `REPORT_PASSWORD`, `FLASK_SECRET_KEY`, and optional `SLIDES_PRESENTATION_ID` (§2).  
4. **Verify web:** Open `https://YOUR-APP.herokuapp.com/`, run report.  
5. **Slack:** Edit `slack-manifest.yaml` → replace `YOUR-HEROKU-APP` → import manifest → set `SLACK_SIGNING_SECRET` on Heroku (§3).  
6. **Deck:** Put `{{PLACEHOLDER}}` tokens in your Slides file, share with the service account (Editor), set presentation id (§2 + SLIDES.md).

---

## 0. Git repository (required by Heroku)

Heroku deploys from **git**. If this folder is not a repo yet:

```bash
cd seo-report-automation
git init
git add .
git commit -m "Initial commit"
```

Then create the Heroku app and add the remote (Heroku CLI prints the commands), for example:

```bash
heroku git:remote -a your-seo-report-app
git push heroku main
```

(Use `master` instead of `main` if that is your default branch.)

## 1. Heroku app

**Quick path (creates app + `heroku` git remote):**

```bash
heroku login
cd seo-report-automation
chmod +x scripts/heroku_bootstrap.sh
./scripts/heroku_bootstrap.sh your-unique-app-name
```

Then set config vars (§2) and deploy:

```bash
git push heroku main   # or master; use your deploy branch
```

**Manual path:**

```bash
heroku create your-seo-report-app
heroku git:remote -a your-seo-report-app
git push heroku main
```

The **Procfile** runs:

`gunicorn -w 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT app:app`

**runtime.txt** pins Python 3.11.

## 2. Config vars (match Railway pattern)

Set these in the Heroku dashboard (**Settings → Config Vars**) or with `heroku config:set`:

| Variable | Purpose |
|----------|---------|
| `REPORT_PASSWORD` | Password for the web UI at `/` |
| `FLASK_SECRET_KEY` | Random string for sessions (e.g. `openssl rand -hex 24`) |
| `MOZ_API_TOKEN` | Moz Links API token |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | **Entire** service account JSON as **one line** (preferred on Heroku) |
| `SLACK_SIGNING_SECRET` | After creating the Slack app: signing secret for `/slack/command` |
| `SLACK_ALLOWED_USER_IDS` | Optional: comma-separated Slack user IDs allowed to run `/seo-report` |
| `SLIDES_PRESENTATION_ID` | Optional: Google Slides ID from the deck URL (automates deck + **embeds deck** on the dashboard). See **[docs/SLIDES.md](docs/SLIDES.md)** |
| `SLIDES_ENABLED` | Optional: `false` to skip Slides updates |
| `SLIDES_NARRATIVE_MODE` | Optional: `auto`, `ai`, or `manual` for opening paragraph + 3 recommendations in the deck |
| `OPENAI_API_KEY` | Optional: required if `SLIDES_NARRATIVE_MODE=ai` |
| `OPENAI_MODEL` | Optional: e.g. `gpt-4o-mini` |
| `REPORT_TIMEOUT_SEC` | Optional: subprocess timeout in seconds (default `900`) |

**Google JSON on Heroku:** paste the full JSON into `GOOGLE_SERVICE_ACCOUNT_JSON`. At startup, the app writes it to a temp file and sets `GOOGLE_APPLICATION_CREDENTIALS` (see `google_credentials_env.py`). Alternatively set `GOOGLE_APPLICATION_CREDENTIALS` to a path only if you use a custom buildpack that supplies a file.

**Tip:** Avoid newlines inside the JSON in the dashboard. You can set from a local file:

```bash
heroku config:set GOOGLE_SERVICE_ACCOUNT_JSON="$(cat service-account.json | jq -c .)"
```

## 3. Slack app (run report from Slack)

**Option A — Manifest (fastest)**  
1. Open **`slack-manifest.yaml`** in this repo.  
2. In `slack-manifest.yaml`, replace `YOUR-HEROKU-APP` in the slash-command URL with your Heroku app name (e.g. `https://dba-seo.herokuapp.com` → use `dba-seo`).  
3. In [Slack API – Your Apps](https://api.slack.com/apps): **Create New App** → **From an app manifest** → pick your workspace → paste the edited YAML → **Create**.  
4. **Install to workspace** (left sidebar).  
5. **Basic Information** → **Signing Secret** → copy → `heroku config:set SLACK_SIGNING_SECRET=...` for the same app you deploy in step 1.

**Option B — Manual**  
1. [Slack API – Create New App](https://api.slack.com/apps) → **From scratch**.  
2. **Slash Commands** → **Create New Command**:  
   - **Command:** `/seo-report`  
   - **Request URL:** `https://YOUR-APP.herokuapp.com/slack/command`  
   - **Short description:** Run SEO Google Sheet report  
3. **Basic Information** → **App Credentials** → copy **Signing Secret**.  
4. On Heroku: `heroku config:set SLACK_SIGNING_SECRET=xxxxxxxx`  
5. **Install to workspace**.

**Google Slides (optional):** In your deck, use placeholders like `{{REPORT_PERIOD}}` and `{{GA4_USERS_COM}}` (full list in **[docs/SLIDES.md](docs/SLIDES.md)**). Share the deck with the **same service account** as the Sheet (Editor). Set `SLIDES_PRESENTATION_ID` on Heroku **or** `slides.presentation_id` in `config.yaml`. No extra deploy is needed when you only change the Heroku config var.

### Behavior

- User types **`/seo-report`** in Slack.
- Slack POSTs to your Heroku URL; the app verifies the **signing secret**, starts **`main.py`** in a background thread, and replies immediately with “started…”.
- When the run finishes, the app POSTs summary output (ephemeral) to the user via Slack’s `response_url`.

### Lock to specific people (optional)

In Slack, open a profile → **Copy member ID**. Then:

```bash
heroku config:set SLACK_ALLOWED_USER_IDS=U01234567,U08901234
```

### Slash command names

The endpoint accepts: `/seo-report`, `/seo_report`, and `/seoreport`. Create whichever spelling you prefer in the Slack app (they must match what you configure in **Slash Commands**).

## 4. Limits and ops

- **Web dyno HTTP timeout:** Heroku’s router closes the **browser** request after **30 seconds** (`H12 Request timeout`). The **Run report** button runs `main.py` in a **background thread** and returns immediately so you are not blocked; **refresh the dashboard** after a few minutes to see the log output, or use **`heroku logs --tail`**. The Slack handler already used the same pattern.
- **Long reports:** `REPORT_TIMEOUT_SEC` defaults to **900** seconds (15 min) for the `main.py` subprocess; override in Config Vars if needed.
- **HTTPS:** Slack requires a public **HTTPS** URL; Heroku provides this by default.

## 5. Verify

- Web: `https://YOUR-APP.herokuapp.com/` → log in → **Run report now**.
- Slack: `/seo-report` → wait for the follow-up message with log output.
