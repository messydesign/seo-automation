"""
Pull Google Search Console search analytics (impressions) by month for a site.
Used for ORG Search Visibility tab: visibility score % by month and year (2021–current).
"""

import os
from collections import defaultdict
from google.oauth2 import service_account
from googleapiclient.discovery import build

GSC_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"


def _get_gsc_service(credentials_path: str | None = None):
    path = credentials_path or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if path and os.path.isfile(path):
        credentials = service_account.Credentials.from_service_account_file(
            path,
            scopes=[GSC_SCOPE],
        )
        return build("searchconsole", "v1", credentials=credentials)
    import google.auth
    credentials, _ = google.auth.default(scopes=[GSC_SCOPE])
    return build("searchconsole", "v1", credentials=credentials)


def pull_gsc_search_visibility(
    site_url: str,
    start_year: int = 2021,
    end_year: int | None = None,
    credentials_path: str | None = None,
) -> dict:
    """
    Pull impressions by month from GSC for the given site, then compute a visibility score
    per month as (month_impressions / max_impressions_in_year) * 100 so values are 0–100 (display as %).
    Returns dict: title_label, years, by_year_month[year][month], averages[year].
    """
    if not site_url or not site_url.strip():
        return {}
    site_url = site_url.strip()
    if not site_url.startswith("http") and not site_url.startswith("sc-domain:"):
        site_url = "https://" + site_url + "/"
    from datetime import date
    if end_year is None:
        end_year = date.today().year
    service = _get_gsc_service(credentials_path)
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    # by_year_month[year][month_1_12] = impressions (we'll convert to visibility % later)
    by_year_month = defaultdict(lambda: {m: 0 for m in range(1, 13)})
    for year in range(start_year, end_year + 1):
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"
        try:
            response = service.searchanalytics().query(
                siteUrl=site_url,
                body={
                    "startDate": start_date,
                    "endDate": end_date,
                    "dimensions": ["date"],
                    "rowLimit": 366,
                },
            ).execute()
        except Exception:
            continue
        rows = response.get("rows") or []
        for row in rows:
            keys = row.get("keys") or []
            if not keys:
                continue
            date_str = keys[0]
            if len(date_str) >= 7:
                try:
                    month = int(date_str[5:7])
                    if 1 <= month <= 12:
                        by_year_month[year][month] += int(row.get("impressions") or 0)
                except (ValueError, TypeError):
                    pass
    # Convert to visibility score: (impressions / max_in_year) so 0-1 scale; Sheets % format shows as 0-100%
    years = sorted(by_year_month.keys())
    visibility = defaultdict(lambda: {m: None for m in range(1, 13)})
    averages = {}
    for year in years:
        imp = by_year_month[year]
        monthly_imp = [imp[m] for m in range(1, 13)]
        max_imp = max(monthly_imp) if monthly_imp else 0
        for month in range(1, 13):
            v = imp[month]
            if max_imp and v is not None:
                visibility[year][month] = round(v / max_imp, 4)
            else:
                visibility[year][month] = 0.0 if v == 0 else None
        vals = [visibility[year][m] for m in range(1, 13) if visibility[year][m] is not None]
        averages[year] = round(sum(vals) / len(vals), 4) if vals else None
    # Build title label from site (e.g. dallasbuilders.org -> DallasBuilders.org Search Visibility Score)
    if site_url.startswith("sc-domain:"):
        domain = site_url.replace("sc-domain:", "").strip()
    else:
        from urllib.parse import urlparse
        parsed = urlparse(site_url if "://" in site_url else "https://" + site_url)
        domain = (parsed.netloc or parsed.path or "").strip().strip("/") or "Site"
    if "." in domain:
        label = domain.split(".")[0].capitalize() + "." + domain.split(".")[-1]
    else:
        label = domain.capitalize()
    title_label = f"{label} Search Visibility Score"
    return {
        "title_label": title_label,
        "years": years,
        "by_year_month": dict(visibility),
        "averages": averages,
    }
