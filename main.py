"""
SEO Report Automation: load config, pull Moz + GA4 data, write to Google Sheet.
Run monthly (e.g. via Cloud Scheduler) or manually for a test month.
"""

import os
import sys
from pathlib import Path

import yaml

# Load .env if present (local dev)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from google_credentials_env import ensure_google_application_credentials

ensure_google_application_credentials()

from pull_moz import pull_moz
from pull_ga4 import (
    pull_ga4,
    pull_ga4_single_property,
    pull_ga4_daily_users,
    pull_ga4_monthly_users,
    pull_ga4_monthly_pageviews,
    pull_ga4_monthly_avg_session,
    pull_ga4_monthly_bounce_rate,
    pull_ga4_pages_org,
    pull_ga4_geo,
    pull_ga4_users_by_channel,
    _parse_date_range as parse_date_range,
)
from pull_gsc import pull_gsc_search_visibility
from pull_pagespeed import pull_page_load_speeds, pull_accessibility, PAGE_LOAD_SITES
from write_sheet import write_sheet


def load_config(config_path: str | None = None) -> dict:
    path = config_path or os.environ.get("SEO_CONFIG", "config.yaml")
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Config not found: {p}")
    with open(p, "r") as f:
        return yaml.safe_load(f) or {}


def resolve_report_date(config: dict) -> str:
    """Return report date for the Sheet: last day of the period (previous calendar month when using last_month)."""
    spec = (config.get("date_range") or "last_month").strip().lower()
    if spec == "last_month":
        from datetime import date, timedelta
        today = date.today()
        first_this_month = today.replace(day=1)
        last_day_prev = first_this_month - timedelta(days=1)
        return last_day_prev.strftime("%Y-%m-%d")
    if "-" in spec:
        parts = spec.split()
        return (parts[1] if len(parts) > 1 else parts[0]).strip()
    from datetime import date
    return date.today().isoformat()


def main() -> int:
    config_path = os.environ.get("SEO_CONFIG") or (Path(__file__).parent / "config.yaml")
    config = load_config(str(config_path))
    spreadsheet_id = (config.get("spreadsheet_id") or "").strip()
    if not spreadsheet_id:
        print("Missing spreadsheet_id in config", file=sys.stderr)
        return 1
    sites = config.get("sites") or []
    if not sites:
        print("No sites in config", file=sys.stderr)
        return 1
    sheet_cfg = config.get("sheet") or {}
    moz_cfg = sheet_cfg.get("moz") or {}
    ga4_cfg = sheet_cfg.get("ga4") or {}
    moz_tab = moz_cfg.get("tab") or "Moz Metrics"
    moz_range = moz_cfg.get("range") or "A1:F"
    ga4_tab = ga4_cfg.get("tab") or "GA Metrics"
    ga4_range = ga4_cfg.get("range") or "A1:G"
    daily_users_cfg = sheet_cfg.get("daily_users") or {}
    daily_users_tab = daily_users_cfg.get("tab") or ""
    monthly_users_cfg = sheet_cfg.get("monthly_users") or {}
    monthly_users_tab = monthly_users_cfg.get("tab") or ""
    pages_org_cfg = sheet_cfg.get("pages_org") or {}
    pages_org_tab = pages_org_cfg.get("tab") or ""
    pageviews_monthly_cfg = sheet_cfg.get("pageviews_monthly") or {}
    pageviews_monthly_tab = pageviews_monthly_cfg.get("tab") or ""
    avg_sessions_cfg = sheet_cfg.get("avg_sessions") or {}
    avg_sessions_tab = avg_sessions_cfg.get("tab") or ""
    engagement_bounce_cfg = sheet_cfg.get("engagement_bounce") or {}
    engagement_bounce_tab = engagement_bounce_cfg.get("tab") or ""
    org_search_visibility_cfg = sheet_cfg.get("org_search_visibility") or {}
    org_search_visibility_tab = org_search_visibility_cfg.get("tab") or ""
    org_search_visibility_site_url = (org_search_visibility_cfg.get("site_url") or "").strip()
    page_load_speeds_cfg = sheet_cfg.get("page_load_speeds") or {}
    page_load_speeds_tab = page_load_speeds_cfg.get("tab") or ""
    geo_cfg = sheet_cfg.get("geo") or {}
    geo_tab = geo_cfg.get("tab") or ""
    accessibility_cfg = sheet_cfg.get("accessibility") or {}
    accessibility_tab = accessibility_cfg.get("tab") or ""
    page_authority_cfg = sheet_cfg.get("page_authority") or {}
    page_authority_tab = page_authority_cfg.get("tab") or ""
    com_search_visibility_cfg = sheet_cfg.get("com_search_visibility") or {}
    com_search_visibility_tab = com_search_visibility_cfg.get("tab") or ""
    com_search_visibility_site_url = (com_search_visibility_cfg.get("site_url") or "").strip()
    users_by_channel_cfg = sheet_cfg.get("users_by_channel") or {}
    users_by_channel_tab = users_by_channel_cfg.get("tab") or ""
    comparison_traffic_cfg = sheet_cfg.get("comparison_traffic") or {}
    comparison_traffic_tab = comparison_traffic_cfg.get("tab") or ""
    page_load_speeds_strategy = (page_load_speeds_cfg.get("strategy") or "mobile").strip().lower()
    if page_load_speeds_strategy not in ("mobile", "desktop"):
        page_load_speeds_strategy = "mobile"
    date_range_spec = config.get("date_range") or "last_month"
    credentials_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")

    report_date = resolve_report_date(config)

    # Moz
    print("Pulling Moz metrics...")
    try:
        moz_data = pull_moz(sites)
        print(f"  Got {len(moz_data)} rows")
    except Exception as e:
        print(f"  Moz failed ({e}); continuing without Moz data.")
        moz_data = []

    # GA4: either per-site property_ids or single_property_id
    ga4_config = config.get("ga4") or {}
    single_prop = (ga4_config.get("single_property_id") or "").strip()
    if single_prop:
        print("Pulling GA4 (single property)...")
        ga4_data = pull_ga4_single_property(
            single_prop, sites, date_range_spec, credentials_path
        )
    else:
        property_ids = ga4_config.get("property_ids") or {}
        site_to_property = {s: (property_ids.get(s) or "").strip() for s in sites}
        print("Pulling GA4 (per-site properties)...")
        ga4_data = pull_ga4(site_to_property, date_range_spec, credentials_path)
    print(f"  Got {len(ga4_data)} rows")

    # Daily users per day (for the report month)
    daily_users_data = []
    if daily_users_tab:
        if single_prop:
            site_to_property_du = {s: single_prop for s in sites}
        else:
            property_ids = ga4_config.get("property_ids") or {}
            site_to_property_du = {s: (property_ids.get(s) or "").strip() for s in sites}
        if any(site_to_property_du.values()):
            print("Pulling GA4 daily users (per day)...")
            daily_users_data = pull_ga4_daily_users(
                site_to_property_du, date_range_spec, credentials_path
            )
            print(f"  Got {len(daily_users_data)} days")

    # Monthly users (Users x month): two main sites, current year + 2025 average
    monthly_users_data = {}
    monthly_users_year = None
    if monthly_users_tab:
        property_ids = ga4_config.get("property_ids") or {}
        main_sites = ["dallasbuilders.com", "dallasbuilders.org"]
        site_to_property_mu = {s: (property_ids.get(s) or "").strip() for s in main_sites}
        if any(site_to_property_mu.values()):
            from datetime import date
            monthly_users_year = date.today().year
            print("Pulling GA4 monthly users (Users x month)...")
            monthly_users_data = pull_ga4_monthly_users(site_to_property_mu, monthly_users_year, credentials_path)
            print(f"  Got 12 months + prior year avg")

    # Comparison traffic: monthly users for McSam, Parade of Homes, Green Built Texas, GBT Registry
    comparison_traffic_data = {}
    comparison_traffic_year = None
    comparison_traffic_sites = []
    if comparison_traffic_tab:
        property_ids = ga4_config.get("property_ids") or {}
        comp_sites = ["mcsamawards.com", "paradeofhomesdallas.com", "greenbuilttexas.com", "registry.greenbuilttexas.com"]
        site_to_property_ct = {s: (property_ids.get(s) or "").strip() for s in comp_sites}
        if any(site_to_property_ct.values()):
            from datetime import date
            comparison_traffic_year = date.today().year
            comparison_traffic_sites = [s for s in comp_sites if site_to_property_ct.get(s)]
            print("Pulling GA4 monthly users (Comparison traffic)...")
            comparison_traffic_data = pull_ga4_monthly_users(
                site_to_property_ct, comparison_traffic_year, credentials_path
            )
            print(f"  Got 12 months for {len(comparison_traffic_sites)} sites")

    # Pageviews x month: two main sites, current year + prior-year average (same as Users x month but screenPageViews)
    pageviews_monthly_data = {}
    pageviews_monthly_year = None
    if pageviews_monthly_tab:
        property_ids = ga4_config.get("property_ids") or {}
        main_sites = ["dallasbuilders.com", "dallasbuilders.org"]
        site_to_property_pv = {s: (property_ids.get(s) or "").strip() for s in main_sites}
        if any(site_to_property_pv.values()):
            from datetime import date
            pageviews_monthly_year = date.today().year
            print("Pulling GA4 monthly pageviews (Pageviews x month)...")
            pageviews_monthly_data = pull_ga4_monthly_pageviews(
                site_to_property_pv, pageviews_monthly_year, credentials_path
            )
            print(f"  Got 12 months + prior year avg")

    # Avg Sessions: average engagement time (averageSessionDuration) by month for two main sites
    avg_sessions_data = {}
    avg_sessions_year = None
    if avg_sessions_tab:
        property_ids = ga4_config.get("property_ids") or {}
        main_sites = ["dallasbuilders.com", "dallasbuilders.org"]
        site_to_property_av = {s: (property_ids.get(s) or "").strip() for s in main_sites}
        if any(site_to_property_av.values()):
            from datetime import date
            avg_sessions_year = date.today().year
            print("Pulling GA4 avg session duration (Avg Sessions)...")
            avg_sessions_data = pull_ga4_monthly_avg_session(
                site_to_property_av, avg_sessions_year, credentials_path
            )
            print(f"  Got 12 months + average")

    # Engagement/Bounce rates: bounce rate % by month for two main sites (current year)
    engagement_bounce_data = {}
    engagement_bounce_year = None
    if engagement_bounce_tab:
        property_ids = ga4_config.get("property_ids") or {}
        main_sites = ["dallasbuilders.com", "dallasbuilders.org"]
        site_to_property_eb = {s: (property_ids.get(s) or "").strip() for s in main_sites}
        if any(site_to_property_eb.values()):
            from datetime import date
            engagement_bounce_year = date.today().year
            print("Pulling GA4 monthly bounce rate (Engagement/Bounce rates)...")
            engagement_bounce_data = pull_ga4_monthly_bounce_rate(
                site_to_property_eb, engagement_bounce_year, credentials_path
            )
            print(f"  Got 12 months bounce rates")

    # Page load speeds: PageSpeed Insights for DallasBuilders.com and DallasBuilders.org
    page_load_speeds_data = []
    if page_load_speeds_tab:
        print("Pulling PageSpeed Insights (Page load speeds)...")
        try:
            page_load_speeds_data = pull_page_load_speeds(
                sites=PAGE_LOAD_SITES,
                strategy=page_load_speeds_strategy,
            )
            print(f"  Got {len(page_load_speeds_data)} sites")
            for r in page_load_speeds_data or []:
                site = r.get("site", "")
                lcp = r.get("lcp_sec")
                print(f"    {site}: LCP={lcp}s" if lcp is not None else f"    {site}: LCP=no data")
        except Exception as e:
            print(f"  PageSpeed pull failed: {e}")

    # ORG Search Visibility: GSC impressions by month (2021–current year), visibility score %
    org_search_visibility_data = {}
    if org_search_visibility_tab and org_search_visibility_site_url:
        print("Pulling GSC search visibility (ORG Search Visibility)...")
        try:
            org_search_visibility_data = pull_gsc_search_visibility(
                org_search_visibility_site_url,
                start_year=2021,
                credentials_path=credentials_path,
            )
            if org_search_visibility_data.get("years"):
                print(f"  Got {len(org_search_visibility_data['years'])} years")
            else:
                print("  No data (check GSC property and service account access)")
        except Exception as e:
            print(f"  GSC pull failed: {e}")

    # COM Search Visibility: GSC search visibility for dallasbuilders.com
    com_search_visibility_data = {}
    if com_search_visibility_tab and com_search_visibility_site_url:
        print("Pulling GSC search visibility (COM search vis)...")
        try:
            com_search_visibility_data = pull_gsc_search_visibility(
                com_search_visibility_site_url,
                start_year=2021,
                credentials_path=credentials_path,
            )
            if com_search_visibility_data.get("years"):
                print(f"  Got {len(com_search_visibility_data['years'])} years")
            else:
                print("  No data (check GSC property and service account access)")
        except Exception as e:
            print(f"  GSC COM pull failed: {e}")

    # GEO: geographic breakdown for .COM and .ORG (total, US/Texas/Dallas, country table)
    geo_data = []
    if geo_tab:
        property_ids = ga4_config.get("property_ids") or {}
        main_sites = ["dallasbuilders.com", "dallasbuilders.org"]
        site_to_property_geo = {s: (property_ids.get(s) or "").strip() for s in main_sites}
        if any(site_to_property_geo.values()):
            print("Pulling GA4 geographic data (GEO)...")
            try:
                geo_data = pull_ga4_geo(
                    site_to_property_geo,
                    date_range_spec=date_range_spec,
                    credentials_path=credentials_path,
                )
                print(f"  Got {len(geo_data)} sites")
            except Exception as e:
                print(f"  GEO pull failed: {e}")

    # Accessibility: Lighthouse accessibility score for all sites
    accessibility_data = []
    if accessibility_tab and sites:
        print("Pulling PageSpeed accessibility (Accessibility tab)...")
        try:
            acc_strategy = (accessibility_cfg.get("strategy") or "mobile").strip().lower()
            if acc_strategy not in ("mobile", "desktop"):
                acc_strategy = "mobile"
            accessibility_data = pull_accessibility(sites=sites, strategy=acc_strategy)
            print(f"  Got {len(accessibility_data)} sites")
        except Exception as e:
            print(f"  Accessibility pull failed: {e}")

    # Users by channel: GA4 sessionDefaultChannelGrouping for .com and .org
    users_by_channel_data = []
    if users_by_channel_tab:
        property_ids = ga4_config.get("property_ids") or {}
        main_sites_ubc = ["dallasbuilders.com", "dallasbuilders.org"]
        site_to_property_ubc = {s: (property_ids.get(s) or "").strip() for s in main_sites_ubc}
        if any(site_to_property_ubc.values()):
            print("Pulling GA4 users by channel (Users by channel)...")
            try:
                users_by_channel_data = pull_ga4_users_by_channel(
                    site_to_property_ubc, date_range_spec, credentials_path
                )
                print(f"  Got {len(users_by_channel_data)} sites")
            except Exception as e:
                print(f"  Users by channel pull failed: {e}")

    # Pages on .ORG: page categories for dallasbuilders.org (this month vs last month)
    pages_org_data = []
    if pages_org_tab and pages_org_cfg:
        pages_list = pages_org_cfg.get("pages") or []
        prop_id = pages_org_cfg.get("property_id") or (ga4_config.get("property_ids") or {}).get("dallasbuilders.org") or ""
        prop_id = (prop_id or "").strip()
        if prop_id and pages_list:
            this_start, this_end = parse_date_range("last_month")
            from datetime import datetime, timedelta
            this_end_dt = datetime.strptime(this_end, "%Y-%m-%d")
            first_this = this_end_dt.replace(day=1)
            last_end_dt = first_this - timedelta(days=1)
            last_start_dt = last_end_dt.replace(day=1)
            last_start = last_start_dt.strftime("%Y-%m-%d")
            last_end = last_end_dt.strftime("%Y-%m-%d")
            print("Pulling GA4 Pages on .ORG...")
            pages_org_data = pull_ga4_pages_org(
                prop_id, pages_list, this_start, this_end, last_start, last_end, credentials_path
            )
            print(f"  Got {len(pages_org_data)} page categories")

    # Write Sheet
    print("Writing to Google Sheet...")
    write_sheet(
        spreadsheet_id=spreadsheet_id,
        moz_sheet_name=moz_tab,
        moz_range=moz_range,
        ga4_sheet_name=ga4_tab,
        ga4_range=ga4_range,
        moz_data=moz_data,
        ga4_data=ga4_data,
        report_date=report_date,
        credentials_path=credentials_path,
        daily_users_data=daily_users_data if daily_users_data else None,
        daily_users_tab=daily_users_tab or None,
        daily_users_sites=sites,
        monthly_users_data=monthly_users_data if monthly_users_data else None,
        monthly_users_tab=monthly_users_tab or None,
        monthly_users_year=monthly_users_year,
        monthly_users_sites=["dallasbuilders.com", "dallasbuilders.org"] if monthly_users_data else None,
        pages_org_data=pages_org_data if pages_org_data else None,
        pages_org_tab=pages_org_tab or None,
        pageviews_monthly_data=pageviews_monthly_data if pageviews_monthly_data else None,
        pageviews_monthly_tab=pageviews_monthly_tab or None,
        pageviews_monthly_year=pageviews_monthly_year,
        pageviews_monthly_sites=["dallasbuilders.com", "dallasbuilders.org"] if pageviews_monthly_data else None,
        avg_sessions_data=avg_sessions_data if avg_sessions_data else None,
        avg_sessions_tab=avg_sessions_tab or None,
        avg_sessions_year=avg_sessions_year,
        avg_sessions_sites=["dallasbuilders.com", "dallasbuilders.org"] if avg_sessions_data else None,
        engagement_bounce_data=engagement_bounce_data if engagement_bounce_data else None,
        engagement_bounce_tab=engagement_bounce_tab or None,
        engagement_bounce_year=engagement_bounce_year,
        engagement_bounce_sites=["dallasbuilders.com", "dallasbuilders.org"] if engagement_bounce_data else None,
        org_search_visibility_data=org_search_visibility_data if org_search_visibility_data else None,
        org_search_visibility_tab=org_search_visibility_tab or None,
        com_search_visibility_data=com_search_visibility_data if com_search_visibility_data else None,
        com_search_visibility_tab=com_search_visibility_tab or None,
        page_load_speeds_data=page_load_speeds_data if page_load_speeds_data else None,
        page_load_speeds_tab=page_load_speeds_tab or None,
        geo_data=geo_data if geo_data else None,
        geo_tab=geo_tab or None,
        accessibility_data=accessibility_data if accessibility_data else None,
        accessibility_tab=accessibility_tab or None,
        accessibility_sites=sites if accessibility_tab else None,
        page_authority_tab=page_authority_tab or None,
        page_authority_sites=["dallasbuilders.com", "dallasbuilders.org"] if page_authority_tab else None,
        users_by_channel_data=users_by_channel_data if users_by_channel_data else None,
        users_by_channel_tab=users_by_channel_tab or None,
        comparison_traffic_data=comparison_traffic_data if comparison_traffic_data else None,
        comparison_traffic_tab=comparison_traffic_tab or None,
        comparison_traffic_year=comparison_traffic_year,
        comparison_traffic_sites=comparison_traffic_sites if comparison_traffic_data else None,
    )
    slides_cfg = dict(config.get("slides") or {})
    env_pres = (os.environ.get("SLIDES_PRESENTATION_ID") or "").strip()
    if env_pres:
        slides_cfg["presentation_id"] = env_pres
    env_style_ref = (os.environ.get("SLIDES_STYLE_REFERENCE_PRESENTATION_ID") or "").strip()
    if env_style_ref:
        slides_cfg["style_reference_presentation_id"] = env_style_ref
    if (os.environ.get("SLIDES_ENABLED") or "").strip().lower() in ("0", "false", "no"):
        slides_cfg["enabled"] = False
    config_with_slides = {**config, "slides": slides_cfg}
    if (slides_cfg.get("presentation_id") or "").strip() and slides_cfg.get("enabled", True):
        print("Updating Google Slides...")
        try:
            from populate_slides import populate_slides_from_config
            if populate_slides_from_config(
                config_with_slides, report_date, moz_data, ga4_data, credentials_path=credentials_path
            ):
                print("  Slides placeholders updated.")
            else:
                print("  Slides skipped (check slides.presentation_id).")
        except Exception as e:
            print(f"  Slides update failed: {e}")

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
