#!/usr/bin/env bash
# One-time Heroku setup: create app, remote, print config reminders.
# Usage:
#   chmod +x scripts/heroku_bootstrap.sh
#   ./scripts/heroku_bootstrap.sh your-unique-app-name
#
# Requires: Heroku CLI (brew install heroku/brew/heroku), `heroku login`

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v heroku &>/dev/null; then
  echo "Install Heroku CLI: https://devcenter.heroku.com/articles/heroku-cli"
  echo "  macOS: brew install heroku/brew/heroku"
  exit 1
fi

APP="${1:-}"
if [[ -z "$APP" ]]; then
  echo "Usage: $0 <heroku-app-name>"
  echo "Example: $0 dba-seo-report"
  exit 1
fi

if git remote get-url heroku &>/dev/null; then
  echo "Git remote 'heroku' already exists. To push: git push heroku main"
else
  heroku create "$APP"
  heroku git:remote -a "$APP"
fi

echo ""
echo "Set config vars (use your real secrets):"
echo "  heroku config:set -a $APP REPORT_PASSWORD='choose-a-strong-password'"
echo "  heroku config:set -a $APP FLASK_SECRET_KEY=\"\$(openssl rand -hex 24)\""
echo "  heroku config:set -a $APP MOZ_API_TOKEN='...'"
echo "  heroku config:set -a $APP GOOGLE_SERVICE_ACCOUNT_JSON=\"\$(jq -c . /path/to/service-account.json)\""
echo "Optional:"
echo "  heroku config:set -a $APP SLACK_SIGNING_SECRET='...'"
echo "  heroku config:set -a $APP SLIDES_PRESENTATION_ID='...'"
echo ""
echo "Deploy:"
echo "  git push heroku main"
echo "Open:"
echo "  heroku open -a $APP"
