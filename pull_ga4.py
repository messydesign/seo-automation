"""
Pull metrics from Google Analytics 4 (GA4) Data API.
Returns sessions, users, bounce rate, average session duration, conversions per site/property.
"""

import os
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange,
    Dimension,
    Filter,
    FilterExpression,
    FilterExpressionList,
    Metric,
    RunReportRequest,
)
from google.oauth2 import service_account


def _get_ga4_client(credentials_path: str | None = None):
    """Build GA4 client from service account JSON path or default credentials."""
    path = credentials_path or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if path and os.path.isfile(path):
        credentials = service_account.Credentials.from_service_account_file(path)
        return BetaAnalyticsDataClient(credentials=credentials)
    return BetaAnalyticsDataClient()


def _parse_date_range(spec: str) -> tuple[str, str]:
    """Return (start_date, end_date) as YYYY-MM-DD. Supports 'last_month' or explicit dates.
    last_month = previous full calendar month only (e.g. run on March 8 → Feb 1 through Feb 28).
    """
    spec = (spec or "last_month").strip().lower()
    if spec == "last_month":
        from datetime import date, timedelta
        today = date.today()
        first_this_month = today.replace(day=1)
        last_day_prev_month = first_this_month - timedelta(days=1)
        first_day_prev_month = last_day_prev_month.replace(day=1)
        return first_day_prev_month.isoformat(), last_day_prev_month.isoformat()
    if "-" in spec and len(spec) == 21 and spec[10:11] == " ":
        # "YYYY-MM-DD to YYYY-MM-DD"
        start, _, end = spec.partition(" to ")
        return start.strip(), end.strip()
    if "-" in spec and len(spec) >= 10:
        # single range "YYYY-MM-DD" -> use as both (single day) or assume month
        parts = spec.split()
        start = parts[0]
        end = parts[1] if len(parts) > 1 else start
        return start, end
    from datetime import date
    today = date.today()
    first = today.replace(day=1)
    from datetime import timedelta
    last_prev = first - timedelta(days=1)
    first_prev = last_prev.replace(day=1)
    return first_prev.isoformat(), last_prev.isoformat()


def pull_ga4(
    site_to_property: dict[str, str],
    date_range_spec: str = "last_month",
    credentials_path: str | None = None,
) -> list[dict]:
    """
    For each site, if it has a property_id, run a GA4 report and return metrics.
    site_to_property: map of site domain -> GA4 property ID (numeric string).
    Returns list of dicts: site, sessions, users, bounce_rate, avg_session_duration_sec, conversions.
    Sites with no property_id are skipped (or you can pass a single property for all).
    """
    start_date, end_date = _parse_date_range(date_range_spec)
    client = _get_ga4_client(credentials_path)
    out = []
    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            out.append({
                "site": site,
                "sessions": None,
                "users": None,
                "bounce_rate": None,
                "avg_session_duration_sec": None,
                "conversions": None,
            })
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        request = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="hostName")],
            metrics=[
                Metric(name="sessions"),
                Metric(name="activeUsers"),
                Metric(name="bounceRate"),
                Metric(name="averageSessionDuration"),
                Metric(name="conversions"),
            ],
            date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
        )
        response = client.run_report(request)
        # Aggregate totals (we may have multiple rows if multiple hostnames)
        total_sessions = 0
        total_users = 0
        total_conversions = 0
        bounce_sum = 0.0
        bounce_count = 0
        duration_sum = 0.0
        duration_count = 0
        for row in response.rows:
            for i, metric in enumerate(response.metric_headers):
                val = row.metric_values[i].value if i < len(row.metric_values) else "0"
                name = metric.name
                if name == "sessions":
                    total_sessions += int(val)
                elif name == "activeUsers":
                    total_users += int(val)
                elif name == "bounceRate":
                    bounce_sum += float(val)
                    bounce_count += 1
                elif name == "averageSessionDuration":
                    duration_sum += float(val)
                    duration_count += 1
                elif name == "conversions":
                    total_conversions += float(val)
        avg_bounce = (bounce_sum / bounce_count) if bounce_count else None
        avg_duration = (duration_sum / duration_count) if duration_count else None
        out.append({
            "site": site,
            "sessions": total_sessions,
            "users": total_users,
            "bounce_rate": round(avg_bounce, 2) if avg_bounce is not None else None,
            "avg_session_duration_sec": round(avg_duration, 2) if avg_duration is not None else None,
            "conversions": total_conversions,
        })
    return out


def pull_ga4_single_property(
    property_id: str,
    sites: list[str],
    date_range_spec: str = "last_month",
    credentials_path: str | None = None,
) -> list[dict]:
    """
    Single GA4 property; we run one report and split by hostname/dimension to map to sites.
    If no dimension split, returns one row per site with same totals (or first site gets totals).
    """
    start_date, end_date = _parse_date_range(date_range_spec)
    client = _get_ga4_client(credentials_path)
    prop = property_id if property_id.startswith("properties/") else f"properties/{property_id}"
    request = RunReportRequest(
        property=prop,
        dimensions=[Dimension(name="hostName")],
        metrics=[
            Metric(name="sessions"),
            Metric(name="activeUsers"),
            Metric(name="bounceRate"),
            Metric(name="averageSessionDuration"),
            Metric(name="conversions"),
        ],
        date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
    )
    response = client.run_report(request)
    # Map hostname -> metrics
    host_metrics = {}
    for row in response.rows:
        host = row.dimension_values[0].value if row.dimension_values else ""
        host_clean = host.replace("https://", "").replace("http://", "").split("/")[0].lower()
        vals = {}
        for i, metric in enumerate(response.metric_headers):
            val = row.metric_values[i].value if i < len(row.metric_values) else "0"
            vals[metric.name] = val
        host_metrics[host_clean] = {
            "sessions": int(vals.get("sessions", 0)),
            "users": int(vals.get("activeUsers", 0)),
            "bounce_rate": round(float(vals.get("bounceRate", 0)), 2),
            "avg_session_duration_sec": round(float(vals.get("averageSessionDuration", 0)), 2),
            "conversions": float(vals.get("conversions", 0)),
        }
    out = []
    for site in sites:
        site_clean = site.replace("https://", "").replace("http://", "").split("/")[0].lower()
        m = host_metrics.get(site_clean) or host_metrics.get(site)
        if m:
            out.append({"site": site, **m})
        else:
            out.append({
                "site": site,
                "sessions": None,
                "users": None,
                "bounce_rate": None,
                "avg_session_duration_sec": None,
                "conversions": None,
            })
    return out


def pull_ga4_daily_users(
    site_to_property: dict[str, str],
    date_range_spec: str = "last_month",
    credentials_path: str | None = None,
) -> list[dict]:
    """
    Pull activeUsers per day for each property over the date range.
    Returns list of dicts, one per day: {"date": "YYYY-MM-DD", "site1": N, "site2": N, ...}.
    Days are in order; missing days (no data) still get a row with 0s.
    """
    start_date, end_date = _parse_date_range(date_range_spec)
    from datetime import datetime, timedelta
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    all_dates = []
    d = start_dt
    while d <= end_dt:
        all_dates.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)

    client = _get_ga4_client(credentials_path)
    date_to_sites = {d: {} for d in all_dates}

    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            for d in all_dates:
                date_to_sites[d][site] = None
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        request = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="date")],
            metrics=[Metric(name="activeUsers")],
            date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
        )
        response = client.run_report(request)
        for row in response.rows:
            ga4_date = row.dimension_values[0].value if row.dimension_values else ""
            users_val = row.metric_values[0].value if row.metric_values else "0"
            users = int(users_val)
            if len(ga4_date) == 8:
                y, m, d = ga4_date[:4], ga4_date[4:6], ga4_date[6:8]
                norm_date = f"{y}-{m}-{d}"
                if norm_date in date_to_sites:
                    date_to_sites[norm_date][site] = users
        for d in all_dates:
            if site not in date_to_sites[d]:
                date_to_sites[d][site] = 0

    sites_ordered = list(site_to_property.keys())
    out = []
    for day in all_dates:
        row = {"date": day, **{s: date_to_sites[day].get(s, 0) for s in sites_ordered}}
        out.append(row)
    return out


def pull_ga4_monthly_users(
    site_to_property: dict[str, str],
    year: int,
    credentials_path: str | None = None,
) -> dict:
    """
    Pull activeUsers by month for the given year, plus prior-year average (for "2025 average" row).
    Returns dict: by_month = list of {month_name, site1: N, site2: N} for Jan-Dec; prior_year_avg = {site: N}.
    """
    from datetime import date
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    start_this = f"{year}-01-01"
    end_this = f"{year}-12-31"
    start_prior = f"{year - 1}-01-01"
    end_prior = f"{year - 1}-12-31"
    client = _get_ga4_client(credentials_path)
    by_month = {i: {} for i in range(1, 13)}
    prior_year_totals = {s: 0 for s in site_to_property}

    # Last day of each month for date ranges
    import calendar
    def month_end(y: int, m: int) -> int:
        return calendar.monthrange(y, m)[1]

    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        # Query each month separately so we get correct monthly active users (GA4 month dimension can omit rows)
        for m in range(1, 13):
            start_d = f"{year}-{m:02d}-01"
            end_d = f"{year}-{m:02d}-{month_end(year, m):02d}"
            req = RunReportRequest(
                property=property_id,
                metrics=[Metric(name="activeUsers")],
                date_ranges=[DateRange(start_date=start_d, end_date=end_d)],
            )
            try:
                resp = client.run_report(req)
                val = 0
                if resp.rows:
                    val = int(float(resp.rows[0].metric_values[0].value or 0))
                by_month[m][site] = val
            except Exception:
                by_month[m][site] = 0
        prior_req = RunReportRequest(
            property=property_id,
            metrics=[Metric(name="activeUsers")],
            date_ranges=[DateRange(start_date=start_prior, end_date=end_prior)],
        )
        prior_resp = client.run_report(prior_req)
        for row in prior_resp.rows:
            prior_year_totals[site] += int(float(row.metric_values[0].value or 0))

    prior_year_avg = {s: round(tot / 12) for s, tot in prior_year_totals.items()}
    for s in site_to_property:
        if s not in prior_year_avg:
            prior_year_avg[s] = 0

    by_month_list = [
        {"month_name": month_names[i - 1], **{s: by_month[i].get(s, 0) for s in site_to_property}}
        for i in range(1, 13)
    ]
    return {"by_month": by_month_list, "prior_year_avg": prior_year_avg}


def pull_ga4_monthly_pageviews(
    site_to_property: dict[str, str],
    year: int,
    credentials_path: str | None = None,
) -> dict:
    """
    Pull screenPageViews by month for the given year, plus prior-year average (for "2025 average" row).
    Uses date dimension and aggregates by month for reliable current-year data. Returns dict: by_month, prior_year_avg.
    """
    from datetime import date
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    start_this = f"{year}-01-01"
    end_this = f"{year}-12-31"
    start_prior = f"{year - 1}-01-01"
    end_prior = f"{year - 1}-12-31"
    client = _get_ga4_client(credentials_path)
    by_month = {i: {} for i in range(1, 13)}
    prior_year_totals = {s: 0 for s in site_to_property}

    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        # Query by date and aggregate by month so we get all days (GA4 month dimension can omit empty months)
        request = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="date")],
            metrics=[Metric(name="screenPageViews")],
            date_ranges=[DateRange(start_date=start_this, end_date=end_this)],
        )
        response = client.run_report(request)
        for row in response.rows:
            date_str = row.dimension_values[0].value if row.dimension_values else ""
            val = row.metric_values[0].value if row.metric_values else "0"
            if len(date_str) >= 6:
                try:
                    m = int(date_str[4:6])
                    if 1 <= m <= 12:
                        by_month[m][site] = by_month[m].get(site, 0) + int(float(val))
                except (ValueError, TypeError):
                    pass
        for m in range(1, 13):
            if site not in by_month[m]:
                by_month[m][site] = 0
        prior_req = RunReportRequest(
            property=property_id,
            metrics=[Metric(name="screenPageViews")],
            date_ranges=[DateRange(start_date=start_prior, end_date=end_prior)],
        )
        prior_resp = client.run_report(prior_req)
        for row in prior_resp.rows:
            prior_year_totals[site] += int(float(row.metric_values[0].value or 0))

    prior_year_avg = {s: round(tot / 12) for s, tot in prior_year_totals.items()}
    for s in site_to_property:
        if s not in prior_year_avg:
            prior_year_avg[s] = 0

    by_month_list = [
        {"month_name": month_names[i - 1], **{s: by_month[i].get(s, 0) for s in site_to_property}}
        for i in range(1, 13)
    ]
    return {"by_month": by_month_list, "prior_year_avg": prior_year_avg}


def pull_ga4_monthly_avg_session(
    site_to_property: dict[str, str],
    year: int,
    credentials_path: str | None = None,
) -> dict:
    """
    Pull averageSessionDuration (seconds) by month for the given year for two main sites.
    Returns dict: by_month = list of {month_name, site1: secs, site2: secs}; average = {site: secs}.
    """
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    start_this = f"{year}-01-01"
    end_this = f"{year}-12-31"
    client = _get_ga4_client(credentials_path)
    by_month = {i: {} for i in range(1, 13)}

    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        request = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="month")],
            metrics=[Metric(name="averageSessionDuration")],
            date_ranges=[DateRange(start_date=start_this, end_date=end_this)],
        )
        response = client.run_report(request)
        for row in response.rows:
            mo = row.dimension_values[0].value if row.dimension_values else ""
            val = row.metric_values[0].value if row.metric_values else "0"
            if len(mo) >= 6:
                m = int(mo[4:6])
                if 1 <= m <= 12:
                    by_month[m][site] = round(float(val))
        for m in range(1, 13):
            if site not in by_month[m]:
                by_month[m][site] = 0

    by_month_list = [
        {"month_name": month_names[i - 1], **{s: by_month[i].get(s, 0) for s in site_to_property}}
        for i in range(1, 13)
    ]
    averages = {}
    for s in site_to_property:
        vals = [by_month[i].get(s, 0) for i in range(1, 13)]
        non_zero = [v for v in vals if v]
        averages[s] = round(sum(non_zero) / len(non_zero)) if non_zero else 0
    return {"by_month": by_month_list, "average": averages}


def pull_ga4_monthly_bounce_rate(
    site_to_property: dict[str, str],
    year: int,
    credentials_path: str | None = None,
) -> dict:
    """
    Pull bounceRate by month for the given year for two main sites. GA4 returns 0-1; we store as 0-100 for display.
    Queries each month separately (same fix as Users/Pageviews: month dimension can omit rows).
    Returns dict: by_month = list of {month_name, site1: rate, site2: rate} (rate in 0-100, 2 decimals).
    """
    import calendar
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    client = _get_ga4_client(credentials_path)
    by_month = {i: {} for i in range(1, 13)}

    def month_end(y: int, m: int) -> int:
        return calendar.monthrange(y, m)[1]

    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        for m in range(1, 13):
            start_d = f"{year}-{m:02d}-01"
            end_d = f"{year}-{m:02d}-{month_end(year, m):02d}"
            req = RunReportRequest(
                property=property_id,
                metrics=[Metric(name="bounceRate")],
                date_ranges=[DateRange(start_date=start_d, end_date=end_d)],
            )
            try:
                resp = client.run_report(req)
                v = None
                if resp.rows and resp.rows[0].metric_values:
                    v = float(resp.rows[0].metric_values[0].value or 0)
                    if v <= 1:
                        v = v * 100
                    v = round(v, 2)
                by_month[m][site] = v
            except Exception:
                by_month[m][site] = None

    by_month_list = [
        {"month_name": month_names[i - 1], **{s: by_month[i].get(s) for s in site_to_property}}
        for i in range(1, 13)
    ]
    return {"by_month": by_month_list}


def pull_ga4_pages_org(
    property_id: str,
    pages_config: list[dict],
    this_month_start: str,
    this_month_end: str,
    last_month_start: str,
    last_month_end: str,
    credentials_path: str | None = None,
) -> list[dict]:
    """
    Pull users and page views by page category for .ORG (one property). pages_config = list of
    {name: "Publications", path_contains: "publications"} (pagePath substring, case-insensitive).
    Returns list of {name, this_month_users, this_month_page_views, last_month_users, pct_change}.
    """
    if not pages_config:
        return []
    prop = property_id if property_id.startswith("properties/") else f"properties/{property_id}"
    client = _get_ga4_client(credentials_path)

    def run_page_report(start: str, end: str) -> list[tuple[str, int, int]]:
        request = RunReportRequest(
            property=prop,
            dimensions=[Dimension(name="pagePath")],
            metrics=[
                Metric(name="activeUsers"),
                Metric(name="screenPageViews"),
            ],
            date_ranges=[DateRange(start_date=start, end_date=end)],
        )
        response = client.run_report(request)
        rows = []
        for row in response.rows:
            path = (row.dimension_values[0].value if row.dimension_values else "").lower()
            users = int(row.metric_values[0].value if len(row.metric_values) > 0 else 0)
            views = int(row.metric_values[1].value if len(row.metric_values) > 1 else 0)
            rows.append((path, users, views))
        return rows

    this_rows = run_page_report(this_month_start, this_month_end)
    last_rows = run_page_report(last_month_start, last_month_end)

    def aggregate_by_categories(rows: list[tuple[str, int, int]]) -> dict[str, tuple[int, int]]:
        out = {}
        for p in pages_config:
            name = (p.get("name") or "").strip()
            path_contains = (p.get("path_contains") or "").strip().lower()
            if not name:
                continue
            u, v = 0, 0
            for path, users, views in rows:
                if path_contains in path:
                    u += users
                    v += views
            out[name] = (u, v)
        return out

    this_agg = aggregate_by_categories(this_rows)
    last_agg = aggregate_by_categories(last_rows)

    out = []
    for p in pages_config:
        name = (p.get("name") or "").strip()
        if not name:
            continue
        this_u, this_v = this_agg.get(name, (0, 0))
        last_u, _ = last_agg.get(name, (0, 0))
        if last_u and last_u != 0:
            pct = round((this_u - last_u) / last_u * 100)
        else:
            pct = None if last_u == 0 and this_u == 0 else (100 if this_u else 0)
        out.append({
            "name": name,
            "this_month_users": this_u,
            "this_month_page_views": this_v,
            "last_month_users": last_u,
            "pct_change": pct,
        })
    return out


def pull_ga4_geo(
    site_to_property: dict[str, str],
    date_range_spec: str = "last_month",
    credentials_path: str | None = None,
    max_countries: int = 20,
) -> list[dict]:
    """
    Pull geographic breakdown for GEO tab: total users, US/Texas/Dallas counts and %,
    and country table (Country, Users) for each property.
    Uses GA4 dimensions: country, region (filter US), city (filter US + Texas).
    Returns list of dicts, one per site: site, total, us_count, us_pct, texas_count, texas_pct,
    dallas_count, dallas_pct, countries (list of {country, users} sorted by users desc).
    """
    start_date, end_date = _parse_date_range(date_range_spec)
    client = _get_ga4_client(credentials_path)
    out = []
    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            out.append({
                "site": site,
                "total": 0,
                "us_count": 0,
                "us_pct": None,
                "texas_count": 0,
                "texas_pct": None,
                "dallas_count": 0,
                "dallas_pct": None,
                "countries": [],
                "states": [],
            })
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        date_range = DateRange(start_date=start_date, end_date=end_date)

        # 1. Total users
        total = 0
        req_total = RunReportRequest(
            property=property_id,
            metrics=[Metric(name="activeUsers")],
            date_ranges=[date_range],
        )
        resp = client.run_report(req_total)
        if resp.rows and resp.rows[0].metric_values:
            total = int(float(resp.rows[0].metric_values[0].value or 0))

        # 2. Users by country (for country table + US count)
        countries_list = []
        us_count = 0
        req_country = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="country")],
            metrics=[Metric(name="activeUsers")],
            date_ranges=[date_range],
        )
        resp = client.run_report(req_country)
        for row in resp.rows:
            country_name = (row.dimension_values[0].value if row.dimension_values else "").strip()
            users_val = int(float(row.metric_values[0].value or 0)) if row.metric_values else 0
            if country_name:
                countries_list.append({"country": country_name, "users": users_val})
                if country_name == "United States":
                    us_count = users_val
        countries_list.sort(key=lambda x: -x["users"])
        countries_list = countries_list[: max_countries]

        # 3. Region (US only) -> Texas count + all US states for map chart
        texas_count = 0
        states_list = []  # All US states (region + users) for map chart
        us_filter = FilterExpression(
            filter=Filter(
                field_name="country",
                string_filter=Filter.StringFilter(
                    match_type=Filter.StringFilter.MatchType.EXACT,
                    value="United States",
                    case_sensitive=False,
                ),
            ),
        )
        req_region = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="country"), Dimension(name="region")],
            metrics=[Metric(name="activeUsers")],
            date_ranges=[date_range],
            dimension_filter=us_filter,
        )
        resp = client.run_report(req_region)
        for row in resp.rows:
            region_name = (row.dimension_values[1].value if len(row.dimension_values) > 1 else "").strip()
            users_val = int(float(row.metric_values[0].value or 0)) if row.metric_values else 0
            if region_name == "Texas":
                texas_count = users_val
            if region_name:
                states_list.append({"region": region_name, "users": users_val})
        states_list.sort(key=lambda x: -x["users"])

        # 4. City (US + Texas only) -> Dallas count
        dallas_count = 0
        texas_filter = FilterExpression(
            and_group=FilterExpressionList(
                expressions=[
                    FilterExpression(
                        filter=Filter(
                            field_name="country",
                            string_filter=Filter.StringFilter(
                                match_type=Filter.StringFilter.MatchType.EXACT,
                                value="United States",
                                case_sensitive=False,
                            ),
                        ),
                    ),
                    FilterExpression(
                        filter=Filter(
                            field_name="region",
                            string_filter=Filter.StringFilter(
                                match_type=Filter.StringFilter.MatchType.EXACT,
                                value="Texas",
                                case_sensitive=False,
                            ),
                        ),
                    ),
                ],
            ),
        )
        req_city = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="country"), Dimension(name="region"), Dimension(name="city")],
            metrics=[Metric(name="activeUsers")],
            date_ranges=[date_range],
            dimension_filter=texas_filter,
        )
        resp = client.run_report(req_city)
        for row in resp.rows:
            city_name = (row.dimension_values[2].value if len(row.dimension_values) > 2 else "").strip()
            if city_name == "Dallas":
                dallas_count = int(float(row.metric_values[0].value or 0)) if row.metric_values else 0
                break

        us_pct = round(us_count / total * 100, 2) if total else None
        texas_pct = round(texas_count / us_count * 100, 2) if us_count else None
        dallas_pct = round(dallas_count / us_count * 100, 2) if us_count else None

        out.append({
            "site": site,
            "total": total,
            "us_count": us_count,
            "us_pct": us_pct,
            "texas_count": texas_count,
            "texas_pct": texas_pct,
            "dallas_count": dallas_count,
            "dallas_pct": dallas_pct,
            "countries": countries_list,
            "states": states_list,  # All US states (region + users) for map chart
        })
    return out


# Standard channel labels for Users by channel tab (GA may return variations)
CHANNEL_LABELS = ["Direct", "Organic Search", "Referral", "Social", "Other"]


def _normalize_channel(ga_name: str) -> str:
    """Map GA sessionDefaultChannelGrouping value to tab label."""
    if not ga_name:
        return "Other"
    g = ga_name.strip().lower()
    if g in ("direct",):
        return "Direct"
    if g in ("organic search", "organic"):
        return "Organic Search"
    if g in ("referral",):
        return "Referral"
    if g in ("social",):
        return "Social"
    return "Other"


def pull_ga4_users_by_channel(
    site_to_property: dict[str, str],
    date_range_spec: str = "last_month",
    credentials_path: str | None = None,
) -> list[dict]:
    """
    Pull users by channel (sessionDefaultChannelGrouping) for each site.
    Returns list of dicts: site, channels (list of {channel, users, pct} in Direct, Organic Search, Referral, Social, Other order).
    """
    start_date, end_date = _parse_date_range(date_range_spec)
    client = _get_ga4_client(credentials_path)
    out = []
    for site, prop_id in site_to_property.items():
        prop_id = (prop_id or "").strip()
        if not prop_id:
            out.append({"site": site, "channels": []})
            continue
        property_id = prop_id if prop_id.startswith("properties/") else f"properties/{prop_id}"
        request = RunReportRequest(
            property=property_id,
            dimensions=[Dimension(name="sessionDefaultChannelGrouping")],
            metrics=[Metric(name="activeUsers")],
            date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
        )
        try:
            response = client.run_report(request)
        except Exception:
            out.append({"site": site, "channels": []})
            continue
        by_label = {label: 0 for label in CHANNEL_LABELS}
        for row in response.rows:
            dim = (row.dimension_values[0].value if row.dimension_values else "").strip()
            users_val = int(float(row.metric_values[0].value or 0)) if row.metric_values else 0
            label = _normalize_channel(dim)
            by_label[label] = by_label.get(label, 0) + users_val
        total = sum(by_label.values())
        channels = [
            {"channel": label, "users": by_label[label], "pct": round(by_label[label] / total * 100, 2) if total else 0}
            for label in CHANNEL_LABELS
        ]
        out.append({"site": site, "channels": channels})
    return out
