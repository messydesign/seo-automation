# Tab aggregation verification

This document confirms how each configured sheet tab gets its data and that aggregation is correct (as of the current codebase).

---

## Tabs: mapped vs in spreadsheet

**Mapped tabs** are those defined under `sheet` in `config.yaml` (e.g. `sheet.moz.tab`, `sheet.ga4.tab`, …). The app only writes to or creates these tabs.

To see which tabs are mapped, which exist in the spreadsheet, and which tabs exist in the sheet but are **not** mapped (e.g. legacy or manual tabs), run:

```bash
python scripts/check_tabs.py
```

Output:
- **Mapped tabs** — each config key, its tab name, and whether that tab exists in the sheet (Yes/No).
- **Tabs in spreadsheet but NOT mapped** — tab names that appear in the Google Sheet but are not in config (unmapped).
- **Mapped tab names that do NOT exist** — config tab names that will be created on the next `write_sheet` run.

Current config mapping (from `config.yaml`):

| Config key              | Tab name (current config)     |
|-------------------------|-------------------------------|
| moz                     | Moz Metrics                   |
| ga4                     | GA Metrics                    |
| daily_users             | Users x day                   |
| monthly_users           | Users x month Test            |
| pageviews_monthly       | Pageviews x month Test        |
| avg_sessions            | Avg Sessions                  |
| engagement_bounce       | Engagement/Bounce rates       |
| page_load_speeds        | Page load speeds              |
| org_search_visibility   | ORG Search Visibility         |
| com_search_visibility   | COM search vis                |
| geo                     | GEO                           |
| accessibility           | Accessibility                 |
| page_authority          | Page authority                |
| users_by_channel        | Users x channel               |
| pages_org               | Pages on .ORG                 |

---

## 1. **Moz Metrics**
- **Source:** `pull_moz(sites)` — one API call for all domains; returns one row per site.
- **Aggregation:** None. Each row is one site's current metrics (DA, linking root domains, total links, spam score).
- **Write:** `_moz_rows`: header + one row per `moz_data`; report date appended.
- **Status:** OK — pass-through, no aggregation.

---

## 2. **GA Metrics**
- **Source:** `pull_ga4(site_to_property, date_range_spec)` — one report per property for the date range (e.g. last month).
- **Aggregation:** Bounce rate and average session duration are averaged in code (sum/count) when GA4 returns multiple rows.
- **Write:** `_ga4_rows`: header + one row per site (sessions, users, bounce rate, avg session duration, conversions, report date).
- **Status:** OK — one row per site for the report period.

---

## 3. **Users x day**
- **Source:** `pull_ga4_daily_users(site_to_property, date_range_spec)` — one report per property with dimension `date`; fills all days in range.
- **Aggregation:** One row per day; “Total x 2 Main sites ONLY” = sum of first two sites (dallasbuilders.com + dallasbuilders.org) only.
- **Write:** `_daily_users_rows`: Day (M/D), one column per site, then total column; missing days get 0s.
- **Status:** OK — daily granularity, total correctly limited to two main sites.

---

## 4. **Users x month** (e.g. Users x month Test)
- **Source:** `pull_ga4_monthly_users(site_to_property, year)` — 12 monthly date ranges per site for current year; one full-year range for prior year.
- **Aggregation:** `by_month`: one value per site per month (Jan–Dec). `prior_year_avg`: sum of prior year’s 12 months / 12 per site.
- **Write:** `_monthly_users_rows`: “Month x {year}”, “{year-1} average”, Jan–Dec, then % change formulas (Jan vs prior avg, Feb vs Jan), then AVERAGE(B3:B14) / AVERAGE(C3:C14). Row indices match (row 2 = prior avg, rows 3–14 = Jan–Dec).
- **Status:** OK — monthly users and prior-year average are correct; formulas reference the right cells.

---

## 5. **Pageviews x month** (e.g. Pageviews x month Test)
- **Source:** `pull_ga4_monthly_pageviews(site_to_property, year)` — dimension `date` over the year; code aggregates by month (sum of daily pageviews per month). Prior year: full-year query, then sum/12 per site.
- **Aggregation:** `by_month`: sum of screenPageViews per month per site. `prior_year_avg`: prior year total / 12.
- **Write:** `_pageviews_monthly_rows`: PAGEVIEWS header, year, “Month”, prior-year average, Jan–Dec, % change (Jan vs prior, Feb vs Jan), AVERAGE(B5:B16). Row 4 = prior avg, rows 5–16 = Jan–Dec.
- **Status:** OK — monthly pageviews and prior-year average correct; formulas use correct rows/columns.

---

## 6. **Avg Sessions**
- **Source:** `pull_ga4_monthly_avg_session(site_to_property, year)` — one GA4 report with dimension `month` for the year (two main sites).
- **Aggregation:** `by_month`: one averageSessionDuration (seconds) per site per month. `average`: per-site mean of non-zero monthly values (so months with 0 are excluded from the average).
- **Write:** `_avg_sessions_rows`: year row, Jan–Dec as 0:MM:SS, then “average” row (formatted duration).
- **Status:** OK — monthly and average aggregation are correct.

---

## 7. **Engagement/Bounce rates**
- **Source:** `pull_ga4_monthly_bounce_rate(site_to_property, year)` — 12 separate date ranges (one per month) per site (dallasbuilders.com, dallasbuilders.org) to avoid missing months.
- **Aggregation:** `by_month`: one bounce rate per site per month (GA4 0–1 converted to 0–100, 2 decimals).
- **Write:** `_engagement_bounce_rows`: title, year, “Month” header, Jan–Dec with bounce % per site. Line chart created if missing.
- **Status:** OK — one value per month per site; no extra aggregation.

---

## 8. **Page load speeds**
- **Source:** `pull_page_load_speeds(sites=PAGE_LOAD_SITES, strategy)` — one PageSpeed Insights request per site (dallasbuilders.com, dallasbuilders.org).
- **Aggregation:** None. LCP (and other metrics) are written for the current month only; existing sheet data (e.g. Jan/Feb historical) is merged and preserved.
- **Write:** `_page_load_speeds_rows`: 14×3 grid (year, .com, .org); “Month”; Jan–Dec. Only the current month’s row is updated with new LCP; other months left as-is. Values written as numbers (seconds).
- **Status:** OK — one LCP per site per run; merge logic keeps historical months intact.

---

## 9. **ORG Search Visibility**
- **Source:** `pull_gsc_search_visibility(site_url, start_year=2021)` — GSC search analytics with dimension `date` per year; code aggregates by month.
- **Aggregation:** Impressions summed by month per year. Visibility score = (month impressions / max month in that year), 0–1 (displayed as %). Average = mean of the 12 monthly visibility values per year.
- **Write:** `_org_search_visibility_rows`: title, “Month” | years, Jan–Dec per year, then “average” row per year.
- **Status:** OK — monthly aggregation and normalization by year max; averages are means over 12 months.

---

## 10. **GEO**
- **Source:** `pull_ga4_geo(site_to_property, date_range_spec)` — for each of the two main sites (dallasbuilders.com, dallasbuilders.org): (1) total activeUsers; (2) users by country (dimension `country`); (3) users by region with filter country=United States (Texas + **all US states** for map chart); (4) users by city with filter country=United States and region=Texas (for Dallas).
- **Aggregation:** Total = one report (metrics only). US count = row where country=United States from the country report. Texas = row where region=Texas from the US-filtered region report. **States** = full list of US regions (state-level) from the same region report, sorted by users desc. Dallas = row where city=Dallas from the US+Texas-filtered city report. Percentages: US% = US/total, Texas% = Texas/US, Dallas% = Dallas/US. Countries = sorted by users desc, limited to `max_countries` (default 20).
- **Write:** `_geo_rows`: two sections (.COM left, .ORG right). Row 1: TOTAL | count | blank | TOTAL | count | blank. Rows 2–5: heading, US, Texas, Dallas (each with count and %). Row 6: Country | Users header. Rows 7+: country table. Then **Map chart data**: section header "Map chart data (US + states)", then Region | Users for .COM and Region | Users for .ORG — first row United States (national), then one row per US state. This table is in the correct format for a Google Sheets **Geo chart** (map).
- **Map chart (manual step):** The Google Sheets API cannot create geo/map charts. To avoid "Incompatible data table": (1) Use only the **Map chart** section (State | Users) — do not use the summary rows (United States, Texas, Dallas) which have a % column and mix country/state/city. (2) Select **exactly two columns** (State and Users) for one site. (3) Insert > Chart > Geo chart, set chart to **United States** (region). Repeat for the other site. The charts update when the report runs.
- **Status:** OK — geographic breakdown plus US + all-state data for map charts.

---

## 11. **Pages on .ORG**
- **Source:** `pull_ga4_pages_org(property_id, pages_list, this_month_start/end, last_month_start/end)` — GA4 report with dimension `pagePath` for “this” and “last” month; then aggregated by category.
- **Aggregation:** For each config entry (name + path_contains), all page paths containing that string are summed: `this_month` users and page_views, `last_month` users. % change = (this − last) / last (users), with edge cases handled.
- **Write:** `_pages_org_rows`: Row 1 merged headers “THIS MONTH” (B1:D1), “LAST MONTH” (E1:F1). Row 2: Users, Page views, % change in use Users, Users. Data rows: category name, this month users, this month page views, % change, last month users.
- **Status:** OK — path-based grouping and sums are correct; % change uses last month users.

---

## 12. **COM search vis**
- **Source:** `pull_gsc_search_visibility(site_url, start_year=2021)` — same as ORG Search Visibility but for `site_url: https://dallasbuilders.com/`.
- **Aggregation:** Impressions summed by month per year. Visibility score = (month impressions / max month in that year), 0–1 (displayed as %). Average = mean of the 12 monthly visibility values per year.
- **Write:** `_org_search_visibility_rows` (same layout as ORG): title, “Month” | years, Jan–Dec per year, then “average” row per year.
- **Status:** OK — same logic as ORG Search Visibility; GSC property must include dallasbuilders.com.

---

## 13. **Accessibility**
- **Source:** `pull_accessibility(sites, strategy)` — PageSpeed Insights (Lighthouse) for each site in `config.sites`; extracts `categories.accessibility.score` (0–1) and converts to 0–100.
- **Aggregation:** None. Scores are written for the current month only; existing sheet data (e.g. January, February) is merged and preserved (same pattern as Page load speeds).
- **Write:** `_accessibility_rows`: Row 0 = month names (January … December). Rows 1+ = one per site (display name in column A, scores in columns B–M). New run merges current month column into existing sheet. Site display names: DallasBuilders.org, DallasBuilders.com, Parade of Homes, McSam Awards, Green Built Texas, GBT Registry. Chart “Accessibility Scores x website” created if missing (line chart: X = websites, Y = Score 0–100, one series per month).
- **Status:** OK — monthly grid; merge keeps history; line chart shows trend by site.

---

## 14. **Page authority**
- **Source:** `pull_moz(domains)` — same Moz URL Metrics API as Moz Metrics; response includes `page_authority`. Tab is filtered to two main sites only.
- **Aggregation:** None. Rows filtered to dallasbuilders.com and dallasbuilders.org.
- **Write:** `_page_authority_rows`: Site, Page Authority, Report Date (only sites in `page_authority_sites`).
- **Status:** OK — uses existing Moz pull; no extra API calls.

---

## 15. **Users x channel**
- **Source:** `pull_ga4_users_by_channel(site_to_property, date_range_spec)` — GA4 report with dimension `sessionDefaultChannelGrouping`, metric `activeUsers` for the report period (e.g. last month). Run once per site (dallasbuilders.com, dallasbuilders.org).
- **Aggregation:** Channel labels normalized to Direct, Organic Search, Referral, Social, Other. Count and percentage per channel (percentage = channel users / total users for that site).
- **Write:** `_users_by_channel_rows`: two tables separated by two empty rows. Each table: header row “Channel” | domain name (merged over Count and %), then one row per channel (Channel, Count, Percentage).
- **Status:** OK — one report per property; percentages sum to 100% per site.

---

## Summary

| Tab                     | Aggregation type              | Verified |
|-------------------------|-------------------------------|----------|
| Moz Metrics             | One row per site              | Yes      |
| GA Metrics              | One row per site (date range) | Yes      |
| Users x day             | Per day; total = first 2 sites| Yes      |
| Users x month           | By month + prior-year average | Yes      |
| Pageviews x month       | By month + prior-year average | Yes      |
| Avg Sessions            | By month + mean (non-zero)    | Yes      |
| Engagement/Bounce rates | By month                      | Yes      |
| Page load speeds        | Current month only; merge     | Yes      |
| ORG Search Visibility   | By month/year; normalized %   | Yes      |
| COM search vis          | By month/year; normalized %   | Yes      |
| GEO                     | Total, US/Texas/Dallas, countries | Yes  |
| Accessibility           | Sites × months; merge; line chart | Yes      |
| Page authority          | One row per site (Moz PA)     | Yes      |
| Users x channel         | Per channel per site; %       | Yes      |
| Pages on .ORG           | By path_contains category     | Yes      |

All tabs are aggregating (or passing through) data as intended. Formula row/column references in the monthly tabs match the written layout.
