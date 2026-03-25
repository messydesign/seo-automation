"""
Opening summary + three recommendations for the monthly client deck.

Modes (slides.narrative_mode in config or SLIDES_NARRATIVE_MODE env):
  - manual: use slides.opening_summary and slides.recommendations from config
  - ai: call OpenAI (OPENAI_API_KEY) when set; else fall back to auto
  - auto: heuristic copy from Moz + GA4 (no API key)

Placeholders written into Google Slides:
  {{OPENING_SUMMARY}}, {{RECOMMENDATION_1}}, {{RECOMMENDATION_2}}, {{RECOMMENDATION_3}}
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests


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


def _str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if v == int(v):
            return str(int(v))
        return str(round(v, 2))
    return str(v)


def _pick_moz_ga_rows(moz_data: list[dict], ga4_data: list[dict]):
    def moz(site: str) -> dict:
        for r in moz_data or []:
            if (r.get("site") or "").lower() == site:
                return r
        return {}

    def ga(site: str) -> dict:
        for r in ga4_data or []:
            if (r.get("site") or "").lower() == site:
                return r
        return {}

    return moz("dallasbuilders.com"), moz("dallasbuilders.org"), ga("dallasbuilders.com"), ga("dallasbuilders.org")


def _compact_metrics_text(report_date: str, m_com: dict, m_org: dict, g_com: dict, g_org: dict) -> str:
    period = _report_period_label(report_date)
    lines = [f"Report period: {period} (report end date {report_date}).", ""]
    for label, m, g in ((".COM", m_com, g_com), (".ORG", m_org, g_org)):
        lines.append(label)
        if m:
            lines.append(
                f"  Moz: DA {_str(m.get('domain_authority'))}, PA {_str(m.get('page_authority'))}, "
                f"linking root domains {_str(m.get('root_domains_to_root_domain'))}, spam {_str(m.get('spam_score'))}."
            )
        if g:
            lines.append(
                f"  GA4: sessions {_str(g.get('sessions'))}, users {_str(g.get('users'))}, "
                f"bounce {_str(g.get('bounce_rate'))}, avg session sec {_str(g.get('avg_session_duration_sec'))}, "
                f"conversions {_str(g.get('conversions'))}."
            )
        lines.append("")
    return "\n".join(lines).strip()


def _fallback_narrative(report_date: str, m_com: dict, m_org: dict, g_com: dict, g_org: dict) -> dict[str, str]:
    period = _report_period_label(report_date)
    s_com = int(g_com.get("sessions") or 0) or 0
    s_org = int(g_org.get("sessions") or 0) or 0
    u_com = int(g_com.get("users") or 0) or 0
    u_org = int(g_org.get("users") or 0) or 0
    da_com = m_com.get("domain_authority")
    da_org = m_org.get("domain_authority")

    opening = (
        f"For {period}, we tracked SEO and site performance for DallasBuilders.com and DallasBuilders.org. "
        f"DallasBuilders.com recorded {u_com:,} users and {s_com:,} sessions in GA4 for the period; "
        f"DallasBuilders.org recorded {u_org:,} users and {s_org:,} sessions. "
    )
    if da_com is not None or da_org is not None:
        opening += (
            f"Moz shows Domain Authority of {_str(da_com)} for .com and {_str(da_org)} for .org, "
            f"giving a snapshot of authority and link equity alongside traffic."
        )
    else:
        opening += "Moz visibility metrics were unavailable this run; focus on session and user trends in GA4."

    recs: list[str] = []
    if s_org and s_com and s_org < s_com * 0.5:
        recs.append(
            "Grow .org engagement: sessions on .org are well below .com—prioritize content and internal links that clarify .org’s role and drive qualified visits."
        )
    else:
        recs.append(
            "Maintain cross-property clarity: keep .com and .org messaging aligned so users and search engines understand each site’s purpose."
        )
    bounce_com = g_com.get("bounce_rate")
    bounce_org = g_org.get("bounce_rate")
    try:
        bc = float(bounce_com) if bounce_com is not None else None
        bo = float(bounce_org) if bounce_org is not None else None
        if bc is not None and bc > 0.55:
            recs.append(
                f"Bounce rate on .com is elevated ({_str(bounce_com)}); test stronger above-the-fold value, page speed, and landing-page-to-query match."
            )
        elif bo is not None and bo > 0.55:
            recs.append(
                f"Bounce rate on .org is elevated ({_str(bounce_org)}); review top landing pages and improve relevance or load experience."
            )
        else:
            recs.append(
                "Review top landing pages in GA4 and Search Console: double down on pages that already earn clicks and conversions."
            )
    except (TypeError, ValueError):
        recs.append(
            "Review top landing pages in GA4 and Search Console: double down on pages that already earn clicks and conversions."
        )

    spam_c = m_com.get("spam_score")
    spam_o = m_org.get("spam_score")
    try:
        sc = int(spam_c) if spam_c is not None else 0
        so = int(spam_o) if spam_o is not None else 0
        if sc > 4 or so > 4:
            recs.append(
                "Moz spam score ticked up on at least one property—investigate new backlinks and disavow or remediate risky links if needed."
            )
        else:
            recs.append(
                "Continue authority building: pursue quality backlinks and on-brand mentions to support long-term DA growth."
            )
    except (TypeError, ValueError):
        recs.append(
            "Continue authority building: pursue quality backlinks and on-brand mentions to support long-term DA growth."
        )

    while len(recs) < 3:
        recs.append("Schedule a monthly review of goals vs. GA4 and GSC trends to adjust tactics early.")

    return {
        "{{OPENING_SUMMARY}}": opening.strip(),
        "{{RECOMMENDATION_1}}": recs[0],
        "{{RECOMMENDATION_2}}": recs[1],
        "{{RECOMMENDATION_3}}": recs[2],
    }


def _ai_narrative(
    report_date: str,
    moz_data: list[dict],
    ga4_data: list[dict],
    api_key: str,
    model: str,
    style_reference_excerpt: str | None = None,
) -> dict[str, str] | None:
    m_com, m_org, g_com, g_org = _pick_moz_ga_rows(moz_data, ga4_data)
    metrics = _compact_metrics_text(report_date, m_com, m_org, g_com, g_org)
    system = (
        "You write concise client-facing SEO report copy for the Dallas Builders Association. "
        "Be professional, specific to the numbers given, and avoid hype. "
        "Output valid JSON only, no markdown."
    )
    if style_reference_excerpt and style_reference_excerpt.strip():
        system += (
            " Match the tone, voice, formality, and pacing of the REFERENCE DECK EXCERPTS the user provides "
            "(consultative, warm, clear—mirror how those lines sound). "
            "Do not copy sentences or branded lines verbatim; adapt style to the new metrics only."
        )
    user = (
        "Using ONLY the metrics below for the stated period:\n\n"
        f"{metrics}\n\n"
    )
    if style_reference_excerpt and style_reference_excerpt.strip():
        user += (
            "--- REFERENCE DECK EXCERPTS (voice and style only; do not treat as factual for this month) ---\n"
            f"{style_reference_excerpt.strip()}\n\n"
            "--- END REFERENCE ---\n\n"
        )
    user += (
        "1) Write \"opening_summary\": one paragraph (3–5 sentences) that summarizes what the data shows "
        "for this month vs. the prior reporting mindset (progress, mix of .com vs .org, authority/traffic signals). "
        '2) Write \"recommendations\": an array of EXACTLY three short, actionable recommendations for next month '
        "(each one sentence, client-ready).\n\n"
        'Return JSON: {"opening_summary":"...","recommendations":["...","...","..."]}'
    )
    try:
        r = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.4,
                "response_format": {"type": "json_object"},
            },
            timeout=90,
        )
        r.raise_for_status()
        content = (r.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
        raw = content.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*", "", raw)
            raw = re.sub(r"\s*```$", "", raw)
        data = json.loads(raw)
        opening = (data.get("opening_summary") or "").strip()
        recs = data.get("recommendations") or []
        if not isinstance(recs, list):
            recs = []
        recs = [str(x).strip() for x in recs[:3]]
        while len(recs) < 3:
            recs.append("")
        if not opening and not any(recs):
            return None
        return {
            "{{OPENING_SUMMARY}}": opening,
            "{{RECOMMENDATION_1}}": recs[0],
            "{{RECOMMENDATION_2}}": recs[1],
            "{{RECOMMENDATION_3}}": recs[2],
        }
    except Exception:
        return None


def _manual_from_config(slides_cfg: dict) -> dict[str, str] | None:
    opening = (slides_cfg.get("opening_summary") or "").strip()
    recs = slides_cfg.get("recommendations") or []
    if not isinstance(recs, list):
        recs = []
    recs = [str(x).strip() for x in recs[:3]]
    while len(recs) < 3:
        recs.append("")
    if not opening and not any(recs):
        return None
    return {
        "{{OPENING_SUMMARY}}": opening,
        "{{RECOMMENDATION_1}}": recs[0],
        "{{RECOMMENDATION_2}}": recs[1],
        "{{RECOMMENDATION_3}}": recs[2],
    }


def build_narrative_placeholders(
    config: dict,
    report_date: str,
    moz_data: list[dict],
    ga4_data: list[dict],
    credentials_path: str | None = None,
) -> dict[str, str]:
    slides_cfg = config.get("slides") or {}
    mode = (slides_cfg.get("narrative_mode") or os.environ.get("SLIDES_NARRATIVE_MODE") or "auto").strip().lower()
    if mode == "manual":
        manual = _manual_from_config(slides_cfg)
        if manual:
            return manual

    if mode == "ai":
        api_key = (os.environ.get("OPENAI_API_KEY") or "").strip()
        ai_cfg = slides_cfg.get("ai") if isinstance(slides_cfg.get("ai"), dict) else {}
        model = (
            os.environ.get("OPENAI_MODEL")
            or (ai_cfg.get("model") if isinstance(ai_cfg, dict) else None)
            or "gpt-4o-mini"
        )
        style_id = (
            (os.environ.get("SLIDES_STYLE_REFERENCE_PRESENTATION_ID") or "").strip()
            or (slides_cfg.get("style_reference_presentation_id") or "").strip()
        )
        style_excerpt = ""
        if style_id:
            from populate_slides import extract_presentation_plain_text

            style_excerpt = extract_presentation_plain_text(
                style_id,
                credentials_path=credentials_path,
                max_chars=int(os.environ.get("SLIDES_STYLE_REFERENCE_MAX_CHARS", "8000")),
            )
        if api_key:
            ai_map = _ai_narrative(
                report_date,
                moz_data,
                ga4_data,
                api_key=api_key,
                model=model,
                style_reference_excerpt=style_excerpt or None,
            )
            if ai_map:
                return ai_map

    m_com, m_org, g_com, g_org = _pick_moz_ga_rows(moz_data, ga4_data)
    return _fallback_narrative(report_date, m_com, m_org, g_com, g_org)
