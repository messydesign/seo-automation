"""
Pull SEO metrics from Moz Links API V2 (URL Metrics endpoint).
Returns structured data for each domain: Site, DA, Linking Root Domains, Total Links, Spam Score.
"""

import os
import base64
import requests


MOZ_URL_METRICS = "https://lsapi.seomoz.com/v2/url_metrics"


def _get_auth_headers():
    """Build auth headers: prefer MOZ_API_TOKEN (x-moz-token), else Basic with Access ID + Secret."""
    token = os.environ.get("MOZ_API_TOKEN", "").strip()
    if token:
        return {"x-moz-token": token}
    access_id = os.environ.get("MOZ_ACCESS_ID", "").strip()
    secret = os.environ.get("MOZ_SECRET_KEY", "").strip()
    if access_id and secret:
        encoded = base64.b64encode(f"{access_id}:{secret}".encode()).decode()
        return {"Authorization": f"Basic {encoded}"}
    raise ValueError(
        "Set MOZ_API_TOKEN or both MOZ_ACCESS_ID and MOZ_SECRET_KEY in environment"
    )


def _targets_from_domains(domains: list[str]) -> list[str]:
    """Convert domains to URL targets (Moz expects URLs)."""
    return [d if d.startswith("http") else f"https://{d}" for d in domains]


def pull_moz(domains: list[str]) -> list[dict]:
    """
    Fetch URL metrics for the given domains from Moz API V2.
    Returns list of dicts with keys: site, domain_authority, root_domains_to_root_domain,
    pages_to_root_domain, spam_score (and optional report_date if caller adds it).
    """
    if not domains:
        return []
    headers = {
        "Content-Type": "application/json",
        **_get_auth_headers(),
    }
    targets = _targets_from_domains(domains)
    # API accepts up to 50 per request
    body = {"targets": targets}
    resp = requests.post(MOZ_URL_METRICS, json=body, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results") or []
    # Map back to original domain order (Moz returns in same order as targets)
    domain_list = [d.replace("https://", "").replace("http://", "").split("/")[0] for d in targets]
    out = []
    for i, r in enumerate(results):
        domain = domain_list[i] if i < len(domain_list) else r.get("root_domain", "")
        out.append({
            "site": domain,
            "domain_authority": r.get("domain_authority"),
            "page_authority": r.get("page_authority"),
            "root_domains_to_root_domain": r.get("root_domains_to_root_domain"),
            "pages_to_root_domain": r.get("pages_to_root_domain"),
            "spam_score": r.get("spam_score"),
        })
    return out
