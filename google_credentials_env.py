"""
On Heroku / Railway / Render the service account JSON is often stored in an env var
(e.g. GOOGLE_SERVICE_ACCOUNT_JSON) instead of a file path. Write it to a temp file and
set GOOGLE_APPLICATION_CREDENTIALS so google-auth client libraries work unchanged.
"""

from __future__ import annotations

import os
import tempfile


def ensure_google_application_credentials() -> None:
    """If GOOGLE_APPLICATION_CREDENTIALS is unset and JSON is in env, write to a temp file."""
    if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        return
    raw = (os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON") or "").strip()
    if not raw:
        return
    fd, path = tempfile.mkstemp(suffix=".json", prefix="gcp-sa-", text=True)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(raw)
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = path
