"""
Update a Google Slides deck via placeholder replacement ({{PLACEHOLDER}} text in the deck).

Enable in config.yaml under `slides` with `presentation_id` (from the Slides URL). Share the deck
with your service account email (Editor). Enable "Google Slides API" in the same GCP project as
your service account key.
"""

from __future__ import annotations

import os
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build

SLIDES_SCOPE = "https://www.googleapis.com/auth/presentations"


def extract_presentation_plain_text(
    presentation_id: str,
    credentials_path: str | None = None,
    max_chars: int = 8000,
) -> str:
    """
    Read all text from a Slides presentation (for style/tone reference in AI narrative).
    Service account needs at least Viewer on that deck.
    """
    if not (presentation_id or "").strip():
        return ""
    try:
        service = _get_slides_service(credentials_path)
        pres = service.presentations().get(presentationId=presentation_id.strip()).execute()
    except Exception:
        return ""

    def shape_text(text_obj: dict) -> str:
        if not text_obj:
            return ""
        chunks: list[str] = []
        for el in text_obj.get("textElements") or []:
            tr = el.get("textRun")
            if tr and tr.get("content"):
                chunks.append(str(tr["content"]))
        return "".join(chunks)

    parts: list[str] = []
    for slide in pres.get("slides") or []:
        for page_el in slide.get("pageElements") or []:
            shape = page_el.get("shape")
            if not shape:
                continue
            raw = shape_text(shape.get("text") or {})
            raw = raw.strip()
            if raw:
                parts.append(raw)
            tbl = page_el.get("table")
            if tbl:
                try:
                    for row in (tbl.get("tableRows") or []):
                        for cell in (row.get("tableCells") or []):
                            t = shape_text((cell.get("text") or {}))
                            t = t.strip()
                            if t:
                                parts.append(t)
                except (TypeError, KeyError):
                    pass

    blob = "\n\n".join(parts)
    if len(blob) > max_chars:
        blob = blob[:max_chars].rsplit(" ", 1)[0] + "…"
    return blob


def _get_slides_service(credentials_path: str | None):
    path = credentials_path or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if path and os.path.isfile(path):
        creds = service_account.Credentials.from_service_account_file(
            path,
            scopes=[SLIDES_SCOPE],
        )
        return build("slides", "v1", credentials=creds)
    import google.auth
    credentials, _ = google.auth.default(scopes=[SLIDES_SCOPE])
    return build("slides", "v1", credentials=credentials)


def _report_period_label(report_date: str) -> str:
    if not report_date or len(report_date) < 7:
        return report_date
    try:
        y, m = report_date[:4], int(report_date[5:7])
        months = [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ]
        if 1 <= m <= 12:
            return f"{months[m - 1]} {y}"
    except (ValueError, IndexError):
        pass
    return report_date


def build_slide_placeholders(
    report_date: str,
    moz_data: list[dict],
    ga4_data: list[dict],
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build {{NAME}} -> value map for DallasBuilders .com / .org plus optional extra from config."""
    m: dict[str, str] = {
        "{{REPORT_DATE}}": report_date or "",
        "{{REPORT_PERIOD}}": _report_period_label(report_date),
    }

    def moz_row(site_key: str) -> dict:
        for r in moz_data or []:
            if (r.get("site") or "").lower() == site_key:
                return r
        return {}

    com = moz_row("dallasbuilders.com")
    org = moz_row("dallasbuilders.org")
    if com:
        m["{{MOZ_DA_COM}}"] = _str(com.get("domain_authority"))
        m["{{MOZ_PA_COM}}"] = _str(com.get("page_authority"))
        m["{{MOZ_LINKING_ROOTS_COM}}"] = _str(com.get("root_domains_to_root_domain"))
        m["{{MOZ_SPAM_COM}}"] = _str(com.get("spam_score"))
    if org:
        m["{{MOZ_DA_ORG}}"] = _str(org.get("domain_authority"))
        m["{{MOZ_PA_ORG}}"] = _str(org.get("page_authority"))
        m["{{MOZ_LINKING_ROOTS_ORG}}"] = _str(org.get("root_domains_to_root_domain"))
        m["{{MOZ_SPAM_ORG}}"] = _str(org.get("spam_score"))

    def ga_row(site_key: str) -> dict:
        for r in ga4_data or []:
            if (r.get("site") or "").lower() == site_key:
                return r
        return {}

    gcom = ga_row("dallasbuilders.com")
    gorg = ga_row("dallasbuilders.org")
    if gcom:
        m["{{GA4_SESSIONS_COM}}"] = _str(gcom.get("sessions"))
        m["{{GA4_USERS_COM}}"] = _str(gcom.get("users"))
        m["{{GA4_BOUNCE_COM}}"] = _str(gcom.get("bounce_rate"))
        m["{{GA4_AVG_SESSION_SEC_COM}}"] = _str(gcom.get("avg_session_duration_sec"))
        m["{{GA4_CONVERSIONS_COM}}"] = _str(gcom.get("conversions"))
    if gorg:
        m["{{GA4_SESSIONS_ORG}}"] = _str(gorg.get("sessions"))
        m["{{GA4_USERS_ORG}}"] = _str(gorg.get("users"))
        m["{{GA4_BOUNCE_ORG}}"] = _str(gorg.get("bounce_rate"))
        m["{{GA4_AVG_SESSION_SEC_ORG}}"] = _str(gorg.get("avg_session_duration_sec"))
        m["{{GA4_CONVERSIONS_ORG}}"] = _str(gorg.get("conversions"))

    if extra:
        for k, v in extra.items():
            key = str(k).strip()
            if not (key.startswith("{{") and key.endswith("}}")):
                key = "{{" + key.strip("{}") + "}}"
            m[key] = str(v) if v is not None else ""

    return m


def _str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if v == int(v):
            return str(int(v))
        return str(round(v, 2))
    return str(v)


def replace_slide_placeholders(
    presentation_id: str,
    replacements: dict[str, str],
    credentials_path: str | None = None,
) -> None:
    """Run replaceAllText batch requests for each placeholder."""
    if not presentation_id.strip():
        return
    service = _get_slides_service(credentials_path)
    requests_body = []
    for needle, repl in replacements.items():
        if not needle:
            continue
        requests_body.append({
            "replaceAllText": {
                "containsText": {
                    "text": needle,
                    "matchCase": True,
                },
                "replaceText": repl,
            },
        })
    if not requests_body:
        return
    # Batch in chunks (Slides API limit per batchUpdate is large; stay under ~50 for safety)
    chunk = 40
    for i in range(0, len(requests_body), chunk):
        service.presentations().batchUpdate(
            presentationId=presentation_id,
            body={"requests": requests_body[i : i + chunk]},
        ).execute()


def populate_slides_from_config(
    config: dict,
    report_date: str,
    moz_data: list[dict],
    ga4_data: list[dict],
    credentials_path: str | None = None,
) -> bool:
    """If slides.presentation_id is set, apply placeholders. Returns True if an update ran."""
    slides_cfg = config.get("slides") or {}
    if not slides_cfg.get("enabled", True):
        return False
    pres_id = (slides_cfg.get("presentation_id") or "").strip()
    if not pres_id:
        return False
    extra = slides_cfg.get("extra_placeholders") or {}
    if not isinstance(extra, dict):
        extra = {}
    from slides_narrative import build_narrative_placeholders

    narrative = build_narrative_placeholders(
        config, report_date, moz_data, ga4_data, credentials_path=credentials_path
    )
    merged_extra = {**narrative, **extra}
    mapping = build_slide_placeholders(report_date, moz_data, ga4_data, extra=merged_extra)
    replace_slide_placeholders(pres_id, mapping, credentials_path=credentials_path)
    return True
