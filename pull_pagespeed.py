"""
Pull page load speed metrics from Google PageSpeed Insights API (Lighthouse).
Returns performance score and Core Web Vitals for the given URLs.
Used for the Page load speeds tab (DallasBuilders.com and DallasBuilders.org).
"""

import os
import re
import requests

PAGESPEED_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

# Only these two sites for the Page load speeds tab
PAGE_LOAD_SITES = ["dallasbuilders.com", "dallasbuilders.org"]


def _get_pagespeed_params() -> dict:
    params = {}
    key = (os.environ.get("PAGESPEED_API_KEY") or "").strip()
    if key:
        params["key"] = key
    return params


def _extract_metric(audits: dict, audit_id: str) -> float | None:
    """Get numericValue from an audit (in seconds or unitless). Returns None if missing."""
    a = (audits or {}).get(audit_id)
    if not a:
        return None
    val = a.get("numericValue")
    if val is not None:
        try:
            return float(val)
        except (TypeError, ValueError):
            pass
    # Fallback: displayValue e.g. "1.2 s" or "2,345 ms"
    disp = a.get("displayValue") or ""
    m = re.search(r"([\d,.]+)\s*s(?:ec)?", disp, re.I)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except (TypeError, ValueError):
            pass
    m = re.search(r"([\d,.]+)\s*ms", disp, re.I)
    if m:
        try:
            return float(m.group(1).replace(",", "")) / 1000
        except (TypeError, ValueError):
            pass
    return None


def _extract_lcp_from_audit(audit: dict) -> float | None:
    """Get LCP in seconds from a single audit (numericValue usually in ms)."""
    if not audit:
        return None
    val = audit.get("numericValue")
    if val is not None:
        try:
            v = float(val)
            return round(v / 1000, 2) if v > 100 else round(v, 2)
        except (TypeError, ValueError):
            pass
    disp = (audit.get("displayValue") or "").strip()
    if disp:
        for pattern, scale in [(r"([\d,.]+)\s*ms", 0.001), (r"([\d,.]+)\s*s(?:ec)?", 1.0)]:
            m = re.search(pattern, disp, re.I)
            if m:
                try:
                    return round(float(m.group(1).replace(",", "")) * scale, 2)
                except (TypeError, ValueError):
                    pass
    details = audit.get("details") or {}
    items = details.get("items")
    if isinstance(items, list) and items:
        first = items[0] if isinstance(items[0], dict) else {}
        nv = first.get("numericValue") or first.get("value")
        if nv is not None:
            try:
                v = float(nv)
                return round(v / 1000, 2) if v > 100 else round(v, 2)
            except (TypeError, ValueError):
                pass
    return None


def _extract_lcp(data: dict) -> float | None:
    """Extract LCP in seconds from full PageSpeed API response. Tries audits first, then loadingExperience."""
    lh = data.get("lighthouseResult") or {}
    audits = lh.get("audits") or {}
    # Primary: standard Lighthouse audit id
    for audit_id in ("largest-contentful-paint", "largest-contentful-paint-element"):
        a = audits.get(audit_id)
        if a:
            lcp = _extract_lcp_from_audit(a)
            if lcp is not None:
                return lcp
    # Scan any audit whose id suggests LCP
    for key, a in audits.items():
        if "largest" in key.lower() and "contentful" in key.lower():
            lcp = _extract_lcp_from_audit(a)
            if lcp is not None:
                return lcp
    # CrUX loadingExperience
    le = (data.get("loadingExperience") or {}).get("metrics") or {}
    for key in ("LARGEST_CONTENTFUL_PAINT_MS", "largest_contentful_paint_ms"):
        m = le.get(key)
        if isinstance(m, dict) and m.get("percentile") is not None:
            try:
                return round(float(m["percentile"]) / 1000, 2)
            except (TypeError, ValueError):
                pass
    return None


def pull_page_load_speeds(
    sites: list[str] | None = None,
    strategy: str = "mobile",
) -> list[dict]:
    """
    Fetch PageSpeed Insights for each site. strategy: "mobile" or "desktop".
    Returns list of dicts: site, performance (0-100), fcp_sec, lcp_sec, cls, speed_index_sec, fetch_time.
    """
    sites = sites or PAGE_LOAD_SITES
    out = []
    params = _get_pagespeed_params()
    params["strategy"] = strategy if strategy in ("mobile", "desktop") else "mobile"

    for site in sites:
        url = site if site.startswith("http") else f"https://{site}"
        try:
            resp = requests.get(
                PAGESPEED_URL,
                params={**params, "url": url},
                timeout=90,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            out.append({
                "site": site.replace("https://", "").replace("http://", "").split("/")[0],
                "performance": None,
                "fcp_sec": None,
                "lcp_sec": None,
                "cls": None,
                "speed_index_sec": None,
                "fetch_time": None,
            })
            continue

        lh = data.get("lighthouseResult") or {}
        audits = lh.get("audits") or {}
        categories = lh.get("categories") or {}
        perf = categories.get("performance") or {}
        score = perf.get("score")
        if score is not None:
            try:
                score = round(float(score) * 100)
            except (TypeError, ValueError):
                score = None
        else:
            score = None

        # FCP, LCP, CLS: numericValue often in milliseconds for paint, unitless for CLS
        fcp = _extract_metric(audits, "first-contentful-paint")
        if fcp is not None:
            fcp = round(fcp / 1000, 2)  # ms -> seconds
        lcp = _extract_lcp(data)  # tries audits + loadingExperience
        cls = _extract_metric(audits, "cumulative-layout-shift")
        if cls is not None:
            cls = round(cls, 3)
        si = _extract_metric(audits, "speed-index")
        if si is not None:
            si = round(si / 1000, 2)

        fetch_time = lh.get("fetchTime") or data.get("analysisUTCTimestamp")

        domain = site.replace("https://", "").replace("http://", "").split("/")[0]
        out.append({
            "site": domain,
            "performance": score,
            "fcp_sec": fcp,
            "lcp_sec": lcp,
            "cls": cls,
            "speed_index_sec": si,
            "fetch_time": fetch_time,
        })

    return out


def _extract_accessibility_score(data: dict) -> float | None:
    """Extract Lighthouse accessibility score (0-1). Returns None if missing."""
    lh = data.get("lighthouseResult") or {}
    categories = lh.get("categories") or {}
    acc = categories.get("accessibility") or {}
    score = acc.get("score")
    if score is not None:
        try:
            return float(score)
        except (TypeError, ValueError):
            pass
    return None


def pull_accessibility(
    sites: list[str] | None = None,
    strategy: str = "mobile",
) -> list[dict]:
    """
    Fetch Lighthouse accessibility score for each site via PageSpeed Insights.
    Returns list of dicts: site, accessibility_score (0-100), report_date (caller may add).
    """
    if not sites:
        return []
    params = _get_pagespeed_params()
    params["strategy"] = strategy if strategy in ("mobile", "desktop") else "mobile"
    out = []
    for site in sites:
        url = site if site.startswith("http") else f"https://{site}"
        try:
            resp = requests.get(
                PAGESPEED_URL,
                params={**params, "url": url},
                timeout=90,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            domain = site.replace("https://", "").replace("http://", "").split("/")[0]
            out.append({"site": domain, "accessibility_score": None})
            continue
        raw = _extract_accessibility_score(data)
        if raw is not None:
            raw = round(raw * 100)
        domain = site.replace("https://", "").replace("http://", "").split("/")[0]
        out.append({"site": domain, "accessibility_score": raw})
    return out
