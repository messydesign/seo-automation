"""
Simple password-protected web app to run the SEO report automation.
Set REPORT_PASSWORD and (optionally) FLASK_SECRET_KEY in .env.
"""

import hashlib
import hmac
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs

import requests
from flask import Flask, abort, jsonify, redirect, render_template_string, request, session, url_for

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from google_credentials_env import ensure_google_application_credentials

ensure_google_application_credentials()

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-me-in-production")
# Use REPORT_PASSWORD from env, or 1234 for local testing (set REPORT_PASSWORD in production)
REPORT_PASSWORD = (os.environ.get("REPORT_PASSWORD") or "1234").strip()
PROJECT_DIR = Path(__file__).resolve().parent


def get_slides_presentation_id() -> str:
    """Same source as main.py: env overrides config."""
    pid = (os.environ.get("SLIDES_PRESENTATION_ID") or "").strip()
    if pid:
        return pid
    try:
        import yaml
        with open(PROJECT_DIR / "config.yaml") as f:
            cfg = yaml.safe_load(f) or {}
        return ((cfg.get("slides") or {}).get("presentation_id") or "").strip()
    except Exception:
        return ""


def _slides_template_context() -> dict:
    pid = get_slides_presentation_id()
    if not pid:
        return {}
    return {
        "slides_presentation_id": pid,
        "slides_embed_url": (
            f"https://docs.google.com/presentation/d/{pid}/embed"
            f"?start=false&loop=false&delayms=3000"
        ),
        "slides_edit_url": f"https://docs.google.com/presentation/d/{pid}/edit",
    }


def render_dashboard(moz_data: list | None = None, **kwargs):
    ctx = {
        "moz_data": moz_data or [],
        "report_job": snapshot_report_job(),
        **_slides_template_context(),
        **kwargs,
    }
    return render_template_string(DASHBOARD_HTML, **ctx)


def login_required(f):
    def wrapped(*args, **kwargs):
        if not REPORT_PASSWORD:
            return "Set REPORT_PASSWORD in .env (or use default 1234 for local testing).", 500
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    wrapped.__name__ = f.__name__
    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template_string(LOGIN_HTML)
    password = (request.form.get("password") or "").strip()
    if password == REPORT_PASSWORD:
        session["logged_in"] = True
        return redirect(url_for("index"))
    return render_template_string(LOGIN_HTML, error="Wrong password."), 401


@app.route("/logout")
def logout():
    session.pop("logged_in", None)
    return redirect(url_for("login"))


MOZ_SITES = ["dallasbuilders.com", "dallasbuilders.org"]

REPORT_SUBPROCESS_TIMEOUT = int(os.environ.get("REPORT_TIMEOUT_SEC", "900"))

# Heroku HTTP router times out at 30s; long reports run in a background thread instead of blocking POST /run.
_report_lock = threading.Lock()
_report_state: dict = {
    "running": False,
    "returncode": None,
    "output": "",
    "error": None,
}


def snapshot_report_job() -> dict:
    with _report_lock:
        return dict(_report_state)


def _web_report_worker() -> None:
    try:
        result = run_main_py_subprocess(timeout=REPORT_SUBPROCESS_TIMEOUT)
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        combined = (out + "\n" + err).strip()
        with _report_lock:
            _report_state["running"] = False
            _report_state["returncode"] = result.returncode
            _report_state["output"] = combined[:12000]
            _report_state["error"] = None
    except subprocess.TimeoutExpired:
        with _report_lock:
            _report_state["running"] = False
            _report_state["returncode"] = -1
            _report_state["output"] = ""
            _report_state["error"] = "Report subprocess timed out."
    except Exception as e:
        with _report_lock:
            _report_state["running"] = False
            _report_state["returncode"] = -1
            _report_state["output"] = ""
            _report_state["error"] = str(e)


def run_main_py_subprocess(timeout: int | None = None) -> subprocess.CompletedProcess:
    """Run main.py with the same interpreter as this process (Heroku/Railway-safe)."""
    ensure_google_application_credentials()
    to = timeout if timeout is not None else REPORT_SUBPROCESS_TIMEOUT
    return subprocess.run(
        [sys.executable, str(PROJECT_DIR / "main.py")],
        cwd=str(PROJECT_DIR),
        capture_output=True,
        text=True,
        timeout=to,
        env={**os.environ},
    )


def _slack_verify_request_raw(body: bytes, headers) -> bool:
    secret = (os.environ.get("SLACK_SIGNING_SECRET") or "").strip()
    if not secret:
        return False
    ts = headers.get("X-Slack-Request-Timestamp", "")
    sig = headers.get("X-Slack-Signature", "")
    if not ts or not sig or not body:
        return False
    try:
        if abs(time.time() - int(ts)) > 60 * 5:
            return False
    except ValueError:
        return False
    sig_basestring = b"v0:" + ts.encode("utf-8") + b":" + body
    expected = "v0=" + hmac.new(secret.encode("utf-8"), sig_basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def _slack_allowed_user(user_id: str) -> bool:
    allowed = (os.environ.get("SLACK_ALLOWED_USER_IDS") or "").strip()
    if not allowed:
        return True
    return user_id in {u.strip() for u in allowed.split(",") if u.strip()}


def _slack_post_response(response_url: str, text: str) -> None:
    try:
        requests.post(
            response_url,
            json={"response_type": "ephemeral", "text": text},
            timeout=15,
        )
    except Exception:
        pass


def _slack_report_background(response_url: str) -> None:
    try:
        result = run_main_py_subprocess()
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        ok = result.returncode == 0
        summary = "finished successfully." if ok else f"failed (exit {result.returncode})."
        details = out or err or ""
        if len(details) > 2800:
            details = details[:2800] + "\n…(truncated)"
        emoji = "✅" if ok else "❌"
        msg = f"{emoji} SEO report {summary}"
        if details:
            msg += f"\n```{details}```"
        _slack_post_response(response_url, msg)
    except subprocess.TimeoutExpired:
        _slack_post_response(response_url, "❌ SEO report timed out.")
    except Exception as e:
        _slack_post_response(response_url, f"❌ SEO report error: {e}")


@app.route("/slack/command", methods=["POST"])
def slack_command():
    """
    Slack slash command Request URL. Configure the command to POST here.
    Set SLACK_SIGNING_SECRET (Basic Information → Signing Secret).
    """
    if not (os.environ.get("SLACK_SIGNING_SECRET") or "").strip():
        abort(503)
    body = request.get_data()
    if not _slack_verify_request_raw(body, request.headers):
        abort(403)
    params = parse_qs(body.decode("utf-8"))
    user_id = (params.get("user_id") or [""])[0]
    response_url = (params.get("response_url") or [""])[0]
    command = (params.get("command") or [""])[0].strip().lower()

    if not _slack_allowed_user(user_id):
        return jsonify(
            {
                "response_type": "ephemeral",
                "text": "You are not allowed to run the SEO report from Slack.",
            }
        )

    allowed_commands = {"/seo-report", "/seo_report", "/seoreport"}
    if command and command not in allowed_commands:
        return jsonify(
            {
                "response_type": "ephemeral",
                "text": f"Unknown command `{command}`. Use `/seo-report`.",
            }
        )

    if not response_url:
        return jsonify({"response_type": "ephemeral", "text": "Missing response_url."}), 400

    threading.Thread(target=_slack_report_background, args=(response_url,), daemon=True).start()
    return jsonify(
        {
            "response_type": "ephemeral",
            "text": "SEO report started. I will post the result here when it finishes (this may take several minutes).",
        }
    )


@app.route("/")
@login_required
def index():
    moz_data = []
    try:
        from pull_moz import pull_moz
        moz_data = pull_moz(MOZ_SITES)
        moz_data = [m for m in moz_data if m.get("site") in MOZ_SITES]
    except Exception:
        pass
    return render_dashboard(moz_data=moz_data)


@app.route("/run", methods=["POST"])
@login_required
def run_report():
    with _report_lock:
        if _report_state.get("running"):
            return (
                render_dashboard(
                    moz_data=[],
                    success=False,
                    message="A report is already running. Refresh the page in a few minutes.",
                ),
                200,
            )
        _report_state["running"] = True
        _report_state["returncode"] = None
        _report_state["output"] = ""
        _report_state["error"] = None
    threading.Thread(target=_web_report_worker, daemon=True).start()
    return (
        render_dashboard(
            moz_data=[],
            success=True,
            message=(
                "Report started. It runs in the background (often several minutes). "
                "Heroku closes the browser connection after ~30 seconds, so the full log "
                "appears below after you refresh when the run finishes—or use "
                "heroku logs --tail on your machine."
            ),
            output="",
        ),
        200,
    )


LOGIN_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Login – SEO Report</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, sans-serif; margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center; background: #1a1a2e; color: #eee; }
    .card { background: #16213e; padding: 2rem; border-radius: 12px; width: 100%; max-width: 320px; box-shadow: 0 8px 24px rgba(0,0,0,0.3); }
    h1 { margin: 0 0 1.5rem; font-size: 1.25rem; font-weight: 600; }
    label { display: block; margin-bottom: 0.5rem; font-size: 0.9rem; color: #aaa; }
    input[type="password"] { width: 100%; padding: 0.75rem; border: 1px solid #0f3460; border-radius: 8px; background: #0f3460; color: #fff; font-size: 1rem; }
    input:focus { outline: none; border-color: #e94560; }
    button { width: 100%; margin-top: 1rem; padding: 0.75rem; border: none; border-radius: 8px; background: #e94560; color: #fff; font-size: 1rem; font-weight: 600; cursor: pointer; }
    button:hover { background: #c73e54; }
    .error { margin-top: 1rem; padding: 0.5rem; background: rgba(233,69,96,0.2); border-radius: 6px; color: #e94560; font-size: 0.9rem; }
  </style>
</head>
<body>
  <div class="card">
    <h1>SEO Report</h1>
    <form method="post" action="{{ url_for('login') }}">
      <label for="password">Password</label>
      <input type="password" id="password" name="password" required autofocus>
      <button type="submit">Log in</button>
    </form>
    {% if error %}<p class="error">{{ error }}</p>{% endif %}
  </div>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>SEO Report – Run</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, sans-serif; margin: 0; min-height: 100vh; background: #1a1a2e; color: #eee; padding: 2rem; }
    .wrap { max-width: 960px; margin: 0 auto; }
    h1 { margin: 0 0 0.5rem; font-size: 1.5rem; }
    h2 { margin: 0 0 0.75rem; font-size: 1.15rem; color: #ccc; }
    p.sub { color: #888; margin: 0 0 2rem; font-size: 0.95rem; }
    .card { background: #16213e; padding: 1.5rem; border-radius: 12px; margin-bottom: 1.5rem; box-shadow: 0 8px 24px rgba(0,0,0,0.3); }
    form { margin: 0; }
    button { padding: 0.75rem 1.5rem; border: none; border-radius: 8px; background: #e94560; color: #fff; font-size: 1rem; font-weight: 600; cursor: pointer; }
    button:hover { background: #c73e54; }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    a { color: #7eb8da; text-decoration: none; font-size: 0.9rem; }
    a:hover { text-decoration: underline; }
    .message { margin-top: 1rem; padding: 0.75rem; border-radius: 8px; font-size: 0.95rem; }
    .message.success { background: rgba(46, 213, 115, 0.15); color: #2ed573; }
    .message.error { background: rgba(233, 69, 96, 0.2); color: #e94560; }
    pre { margin: 1rem 0 0; padding: 1rem; background: #0f3460; border-radius: 8px; overflow-x: auto; font-size: 0.85rem; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
    .moz-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; margin: 1rem 0; }
    .moz-table th, .moz-table td { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #0f3460; }
    .moz-table th { color: #888; font-weight: 600; }
    .moz-table .site { font-weight: 500; color: #7eb8da; }
    .suggestions { list-style: none; padding: 0; margin: 1rem 0 0; }
    .suggestions li { padding: 0.5rem 0 0.5rem 1.25rem; position: relative; font-size: 0.95rem; line-height: 1.4; }
    .suggestions li::before { content: "→"; position: absolute; left: 0; color: #e94560; font-weight: bold; }
    .steps { list-style: none; padding: 0; margin: 1rem 0 0; counter-reset: step; }
    .steps li { padding: 0.6rem 0 0.6rem 2.5rem; position: relative; font-size: 0.95rem; line-height: 1.45; counter-increment: step; }
    .steps li::before { content: counter(step); position: absolute; left: 0; width: 1.5rem; height: 1.5rem; border-radius: 50%; background: #e94560; color: #fff; font-size: 0.8rem; font-weight: 600; display: flex; align-items: center; justify-content: center; }
    .steps li strong { color: #ccc; }
    .moz-note { margin-top: 1rem; padding: 0.75rem; background: rgba(15, 52, 96, 0.4); border-radius: 8px; font-size: 0.9rem; color: #aaa; }
    .slides-frame { position: relative; width: 100%; height: 0; padding-bottom: 56.25%; overflow: hidden; border-radius: 8px; background: #0f3460; }
    .slides-frame iframe { position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: 0; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>SEO Report</h1>
    <p class="sub">Run the monthly report and update the Google Sheet.</p>
    <div class="card">
      <form method="post" action="{{ url_for('run_report') }}" id="runForm">
        <button type="submit" id="runBtn">Run report now</button>
      </form>
      <p style="margin-top: 1rem;"><a href="{{ url_for('logout') }}">Log out</a></p>
      {% if report_job is defined and report_job.running %}
      <div class="message success" style="margin-top: 1rem;">Report is running in the background. Refresh this page in a few minutes to see the log below.</div>
      {% elif report_job is defined and report_job.returncode is not none and not report_job.running %}
      <div class="message {{ 'success' if report_job.returncode == 0 else 'error' }}" style="margin-top: 1rem;">
        Last run: {{ 'finished successfully' if report_job.returncode == 0 else 'failed' }} (exit {{ report_job.returncode }}).
      </div>
      {% if report_job.error %}<pre style="margin-top: 0.75rem;">{{ report_job.error }}</pre>{% endif %}
      {% if report_job.output %}<pre style="margin-top: 0.75rem;">{{ report_job.output }}</pre>{% endif %}
      {% endif %}
      {% if message %}
      <div class="message {{ 'success' if success else 'error' }}">{{ message }}</div>
      {% if output %}<pre>{{ output }}</pre>{% endif %}
      {% endif %}
    </div>

    {% if slides_embed_url is defined and slides_embed_url %}
    <div class="card slides-card">
      <h2>Monthly client deck</h2>
      <p class="sub" style="margin-bottom: 1rem;">
        Live Google Slides (same deck the report updates). 
        <a href="{{ slides_edit_url }}" target="_blank" rel="noopener">Open in Google Slides</a>
      </p>
      <p class="moz-note" style="margin-bottom: 1rem;">
        If the embed is empty, use <strong>Share → General access → Anyone with the link (Viewer)</strong> on the deck, or open the link above while signed into Google with access.
      </p>
      <div class="slides-frame">
        <iframe src="{{ slides_embed_url }}" title="Client Google Slides deck" allowfullscreen="true"></iframe>
      </div>
    </div>
    {% endif %}

    <div class="card">
      <h2>Moz data: DallasBuilders.com &amp; DallasBuilders.org</h2>
      <p class="sub" style="margin-bottom: 0.5rem;">Use these metrics and suggestions to better serve your client.</p>

      {% if moz_data is defined and moz_data %}
      <table class="moz-table">
        <thead>
          <tr><th>Site</th><th>Domain Authority</th><th>Linking Root Domains</th><th>Total Links</th><th>Spam Score</th></tr>
        </thead>
        <tbody>
          {% for m in moz_data %}
          <tr>
            <td class="site">{{ m.site }}</td>
            <td>{{ m.domain_authority if m.domain_authority is not none else '—' }}</td>
            <td>{{ m.root_domains_to_root_domain if m.root_domains_to_root_domain is not none else '—' }}</td>
            <td>{{ m.pages_to_root_domain if m.pages_to_root_domain is not none else '—' }}</td>
            <td>{{ m.spam_score if m.spam_score is not none else '—' }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
      {% else %}
      <p class="moz-note">Latest Moz metrics will appear here when available. Run the report or refresh after configuring MOZ_API_TOKEN to see data for DallasBuilders.com and DallasBuilders.org.</p>
      {% endif %}

      <h3 style="margin: 1.25rem 0 0.5rem; font-size: 1rem; color: #ccc;">Aggregated suggestions</h3>
      <ul class="suggestions">
        <li><strong>Domain Authority (DA):</strong> Track monthly. Recommend link-building and quality content when DA is flat or low vs. competitors.</li>
        <li><strong>Linking root domains:</strong> Grow this over time. Suggest outreach, guest posts, and earning mentions to increase unique referring domains.</li>
        <li><strong>Total links:</strong> Use for competitive context. If .com and .org diverge, align strategy (e.g. consolidate or differentiate by purpose).</li>
        <li><strong>Spam score:</strong> Keep low. If either site rises, review new backlinks and consider disavow or outreach to remove bad links.</li>
        <li><strong>Compare .com vs .org:</strong> Share a simple comparison in client reports so they see both properties and where to focus effort.</li>
      </ul>

      <h3 style="margin: 1.5rem 0 0.5rem; font-size: 1rem; color: #ccc;">Step-by-step: Using Moz data to serve the client</h3>
      <ol class="steps">
        <li><strong>Review the Moz Metrics tab</strong> in the Google Sheet (after each report run) for DallasBuilders.com and DallasBuilders.org. Note DA, linking domains, and spam score.</li>
        <li><strong>Add a short “Moz snapshot”</strong> to the client report: one line per site (e.g. “DallasBuilders.com: DA 42, 1,200 linking domains, spam 2%”) so they see progress at a glance.</li>
        <li><strong>Set simple goals</strong> with the client (e.g. “Grow linking root domains by 5% this quarter” or “Keep spam score under 5%”) and track them using the same metrics next month.</li>
        <li><strong>Use DA and links for prioritization</strong>: If one site lags, suggest content or link-building there first; use the other site as a benchmark.</li>
        <li><strong>If spam score increases</strong>, schedule a quick backlink review: identify toxic links in Moz or Search Console and recommend disavow or removal steps.</li>
        <li><strong>Combine with GA4 and GSC</strong>: Pair Moz authority metrics with traffic (GA4) and search visibility (GSC) in the same report so the client sees both “how strong we look” and “how much traffic we get.”</li>
      </ol>
    </div>
  </div>
  <script>
    document.getElementById('runForm').onsubmit = function() {
      document.getElementById('runBtn').disabled = true;
      document.getElementById('runBtn').textContent = 'Running…';
    };
  </script>
</body>
</html>
"""


if __name__ == "__main__":
    if not REPORT_PASSWORD:
        print("Set REPORT_PASSWORD in .env to enable the web app (or use default 1234 for local testing).")
        raise SystemExit(1)
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG", "0") == "1")
