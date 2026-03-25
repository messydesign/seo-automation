"""
Write Moz and GA4 data to Google Sheet using ranges defined in config.
"""

import copy
import os
from google.oauth2 import service_account
from googleapiclient.discovery import build


def _get_sheets_service(credentials_path: str | None = None):
    path = credentials_path or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if path and os.path.isfile(path):
        credentials = service_account.Credentials.from_service_account_file(
            path,
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
        )
        return build("sheets", "v4", credentials=credentials)
    # Default credentials (e.g. Cloud Run)
    import google.auth
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    return build("sheets", "v4", credentials=credentials)


def _chart_title_from_report_date(report_date: str) -> str:
    """Format report_date (YYYY-MM-DD) to 'Month Year' e.g. February 2026."""
    if not report_date or len(report_date) < 7:
        return report_date
    try:
        y, m = report_date[:4], int(report_date[5:7])
        months = ["January", "February", "March", "April", "May", "June",
                  "July", "August", "September", "October", "November", "December"]
        if 1 <= m <= 12:
            return f"{months[m - 1]} {y}"
    except (ValueError, IndexError):
        pass
    return report_date


def _update_daily_users_chart_title(
    service,
    spreadsheet_id: str,
    tab_name: str,
    report_date: str,
) -> None:
    """Set the first chart on the given tab to title 'User Traffic X Day - {Month, Year}'."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts(chartId,spec))",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        charts = sheet.get("charts") or []
        if not charts:
            return
        chart = charts[0]
        chart_id = chart.get("chartId")
        spec = chart.get("spec")
        if chart_id is None or not spec:
            return
        title = "User Traffic X Day - " + _chart_title_from_report_date(report_date)
        new_spec = copy.deepcopy(spec)
        new_spec["title"] = title
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"updateChartSpec": {"chartId": chart_id, "spec": new_spec}}]},
        ).execute()
        return
    # Tab not found or no chart - no-op
    return


def _ensure_monthly_users_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
) -> None:
    """Create the column chart on the monthly users tab if it does not exist yet."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if (sheet.get("charts") or []):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": f"User traffic x month - {year}",
                    "basicChart": {
                        "chartType": "COLUMN",
                        "legendPosition": "BOTTOM_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": "Month"},
                            {"position": "LEFT_AXIS", "title": "Users"},
                        ],
                        "domains": [
                            {
                                "domain": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 0,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 0,
                                                "endColumnIndex": 1,
                                            }
                                        ]
                                    }
                                }
                            }
                        ],
                        "series": [
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 0,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 1,
                                                "endColumnIndex": 2,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 0,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 2,
                                                "endColumnIndex": 3,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                        ],
                        "headerCount": 1,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {
                            "sheetId": sheet_id,
                            "rowIndex": 0,
                            "columnIndex": 5,
                        },
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 500,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [request]},
    ).execute()


def _ensure_pageviews_monthly_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
) -> None:
    """Create the column chart on the Pageviews x month tab if it does not exist. Data: rows 3-16 (Month header + 2025 avg + Jan-Dec)."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if sheet.get("charts"):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": f"Pageviews x month - {year}",
                    "basicChart": {
                        "chartType": "COLUMN",
                        "legendPosition": "BOTTOM_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": "Month"},
                            {"position": "LEFT_AXIS", "title": "Pageviews"},
                        ],
                        "domains": [
                            {
                                "domain": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 2,
                                                "endRowIndex": 16,
                                                "startColumnIndex": 0,
                                                "endColumnIndex": 1,
                                            }
                                        ]
                                    }
                                }
                            }
                        ],
                        "series": [
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 2,
                                                "endRowIndex": 16,
                                                "startColumnIndex": 1,
                                                "endColumnIndex": 2,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 2,
                                                "endRowIndex": 16,
                                                "startColumnIndex": 2,
                                                "endColumnIndex": 3,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                        ],
                        "headerCount": 1,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {
                            "sheetId": sheet_id,
                            "rowIndex": 0,
                            "columnIndex": 5,
                        },
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 500,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [request]},
    ).execute()


def _ensure_avg_sessions_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
) -> None:
    """Create horizontal bar chart on Avg Sessions tab if missing. Data: rows 2-13 (Jan-Dec). Chart type BAR."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if sheet.get("charts"):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": f"Average Engagement Time - {year}",
                    "basicChart": {
                        "chartType": "BAR",
                        "legendPosition": "BOTTOM_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": "Average session"},
                            {"position": "LEFT_AXIS", "title": "Month"},
                        ],
                        "domains": [
                            {
                                "domain": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 1,
                                                "endRowIndex": 13,
                                                "startColumnIndex": 0,
                                                "endColumnIndex": 1,
                                            }
                                        ]
                                    }
                                }
                            }
                        ],
                        "series": [
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 1,
                                                "endRowIndex": 13,
                                                "startColumnIndex": 1,
                                                "endColumnIndex": 2,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "BOTTOM_AXIS",
                            },
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 1,
                                                "endRowIndex": 13,
                                                "startColumnIndex": 2,
                                                "endColumnIndex": 3,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "BOTTOM_AXIS",
                            },
                        ],
                        "headerCount": 0,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 5},
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 500,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [request]},
    ).execute()


def _ensure_engagement_bounce_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
) -> None:
    """Create line chart on Engagement/Bounce rates tab if missing. Data: rows 4-16 (Month header + Jan-Dec). Y-axis Bounce rate."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if sheet.get("charts"):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": f"Engagement rates - {year}",
                    "basicChart": {
                        "chartType": "LINE",
                        "legendPosition": "BOTTOM_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": "Month"},
                            {"position": "LEFT_AXIS", "title": "Bounce rate"},
                        ],
                        "domains": [
                            {
                                "domain": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 3,
                                                "endRowIndex": 16,
                                                "startColumnIndex": 0,
                                                "endColumnIndex": 1,
                                            }
                                        ]
                                    }
                                }
                            }
                        ],
                        "series": [
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 3,
                                                "endRowIndex": 16,
                                                "startColumnIndex": 1,
                                                "endColumnIndex": 2,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 3,
                                                "endRowIndex": 16,
                                                "startColumnIndex": 2,
                                                "endColumnIndex": 3,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                        ],
                        "headerCount": 1,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 5},
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 500,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [request]},
    ).execute()


def _format_data_table_requests(
    sheet_id: int,
    num_cols: int,
    num_rows: int,
    freeze_rows: int = 1,
    header_rows: int = 1,
) -> list[dict]:
    """Build batchUpdate requests to format a tab as a clear table: header row(s) (bold, fill), borders, frozen rows."""
    if num_rows < 1 or num_cols < 1:
        return []
    end_row = num_rows
    end_col = num_cols
    requests = []
    # Header row(s): bold, light gray background, center-aligned
    for r in range(min(header_rows, num_rows)):
        requests.append({
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": r, "endRowIndex": r + 1, "startColumnIndex": 0, "endColumnIndex": end_col},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": {"red": 0.92, "green": 0.92, "blue": 0.92},
                        "horizontalAlignment": "CENTER",
                        "textFormat": {"bold": True, "fontSize": 11},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
            }
        })
    requests.append(
        # Borders around full table
        {
            "updateBorders": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": end_row, "startColumnIndex": 0, "endColumnIndex": end_col},
                "top": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "bottom": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "left": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "right": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "innerHorizontal": {"style": "SOLID", "width": 1, "color": {"red": 0.85, "green": 0.85, "blue": 0.85}},
                "innerVertical": {"style": "SOLID", "width": 1, "color": {"red": 0.85, "green": 0.85, "blue": 0.85}},
            }
        })
    requests.append({
        "updateSheetProperties": {
            "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": min(freeze_rows, num_rows)}},
            "fields": "gridProperties.frozenRowCount",
        }
    })
    return requests


def _ensure_sheets(service, spreadsheet_id: str, required_names: list[str]) -> None:
    """Create any sheet tabs that don't exist yet."""
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    existing = {s["properties"]["title"] for s in meta.get("sheets", [])}
    to_add = [n for n in required_names if n and n not in existing]
    if not to_add:
        return
    requests = [
        {"addSheet": {"properties": {"title": name}}}
        for name in to_add
    ]
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": requests},
    ).execute()


def _range_to_a1_only(range_spec: str) -> str:
    """e.g. 'A1:F' -> keep as is; ensure we have a start cell."""
    range_spec = (range_spec or "A1").strip()
    if not range_spec:
        return "A1"
    return range_spec


def _moz_rows(moz_data: list[dict], report_date: str) -> list[list]:
    """Build rows for Moz tab: header + data. Columns: Site, DA, Linking Root Domains, Total Links, Spam Score, Report Date."""
    header = ["Site", "Domain Authority", "Linking Root Domains", "Total Links", "Spam Score", "Report Date"]
    rows = [header]
    for r in moz_data:
        rows.append([
            r.get("site", ""),
            r.get("domain_authority"),
            r.get("root_domains_to_root_domain"),
            r.get("pages_to_root_domain"),
            r.get("spam_score"),
            report_date,
        ])
    return rows


def _ga4_rows(ga4_data: list[dict], report_date: str) -> list[list]:
    """Build rows for GA tab: header + data. Columns: Site, Sessions, Users, Bounce Rate, Avg Session Duration, Conversions, Report Date."""
    header = ["Site", "Sessions", "Users", "Bounce Rate", "Avg Session Duration (sec)", "Conversions", "Report Date"]
    rows = [header]
    for r in ga4_data:
        rows.append([
            r.get("site", ""),
            r.get("sessions"),
            r.get("users"),
            r.get("bounce_rate"),
            r.get("avg_session_duration_sec"),
            r.get("conversions"),
            report_date,
        ])
    return rows


def _daily_users_rows(daily_data: list[dict], sites: list[str]) -> list[list]:
    """Build rows for Daily Users tab: Day (M/D), then one column per site, then Total x 2 Main sites ONLY. One row per day."""
    if not daily_data:
        return [["Day"] + list(sites) + ["Total x 2 Main sites ONLY"]]
    header = ["Day"] + list(sites) + ["Total x 2 Main sites ONLY"]
    rows = [header]
    for r in daily_data:
        raw = r.get("date", "")
        if raw and len(raw) >= 10:
            try:
                m, d = int(raw[5:7]), int(raw[8:10])
                date_val = f"{m}/{d}"
            except (ValueError, IndexError):
                date_val = raw
        else:
            date_val = raw
        site_vals = [r.get(s, 0) or 0 for s in sites]
        # Total = sum of first 2 sites only (main sites: dallasbuilders.com, dallasbuilders.org)
        total = sum(site_vals[:2]) if len(sites) >= 2 else sum(site_vals)
        rows.append([date_val] + site_vals + [total])
    return rows


def _monthly_users_rows(monthly_data: dict, year: int, site_keys: list[str]) -> list[list]:
    """Build rows for Users x month tab: Month x {year}, 2025 average, Jan-Dec, % change, AVERAGE. Two sites only."""
    if not monthly_data or not site_keys:
        return []
    by_month = monthly_data.get("by_month") or []
    prior_avg = monthly_data.get("prior_year_avg") or {}
    display_names = ["DallasBuilders.com", "DallasBuilders.org"]
    rows = []
    rows.append(["Month x " + str(year)] + display_names[: len(site_keys)])
    rows.append([str(year - 1) + " average"] + [prior_avg.get(s, 0) for s in site_keys])
    for m in by_month:
        rows.append([m["month_name"]] + [m.get(s, 0) for s in site_keys])
    rows.append([])
    rows.append([])
    import string
    def col_letter(n: int) -> str:
        return string.ascii_uppercase[n] if n < 26 else "A" + string.ascii_uppercase[n - 26]
    rows.append(["% change"] + [f'=({col_letter(1+i)}3-{col_letter(1+i)}2)/{col_letter(1+i)}2' for i in range(len(site_keys))])
    rows.append([""] + [f'=({col_letter(1+i)}4-{col_letter(1+i)}3)/{col_letter(1+i)}3' for i in range(len(site_keys))])
    rows.append(["AVERAGE"] + [f'=AVERAGE({col_letter(1+i)}3:{col_letter(1+i)}14)' for i in range(len(site_keys))])
    return rows


# Display names for comparison traffic tab (McSam, Parade of Homes, Green Built Texas, GBT Registry)
_COMPARISON_TRAFFIC_DISPLAY_NAMES = {
    "mcsamawards.com": "McSam",
    "paradeofhomesdallas.com": "Parade of Homes",
    "greenbuilttexas.com": "Green Built Texas",
    "registry.greenbuilttexas.com": "GBT Registry",
}


def _comparison_traffic_rows(monthly_data: dict, year: int, site_keys: list[str]) -> list[list]:
    """Build rows for Comparison traffic tab: 'User traffic {year}' title, Month + site columns, Jan-Dec. Simple table for line chart."""
    if not monthly_data or not site_keys:
        return []
    by_month = monthly_data.get("by_month") or []
    display_names = [_COMPARISON_TRAFFIC_DISPLAY_NAMES.get(s, s) for s in site_keys]
    rows = []
    rows.append(["User traffic " + str(year)] + [""] * (len(site_keys) - 1))
    rows.append(["Month"] + display_names)
    for m in by_month:
        rows.append([m["month_name"]] + [m.get(s, 0) for s in site_keys])
    return rows


def _ensure_comparison_traffic_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
    num_series: int,
) -> None:
    """Create line chart on Comparison traffic tab if missing. Title 'User traffic - {year}', X=Month, Y=Users, one line per site."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if sheet.get("charts"):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    # Domain: column A rows 1-13 (Month header + Jan-Dec). Series: columns B, C, D, ... rows 1-13.
    series = [
        {
            "series": {
                "sourceRange": {
                    "sources": [
                        {
                            "sheetId": sheet_id,
                            "startRowIndex": 1,
                            "endRowIndex": 14,
                            "startColumnIndex": i + 1,
                            "endColumnIndex": i + 2,
                        }
                    ]
                }
            },
            "targetAxis": "LEFT_AXIS",
        }
        for i in range(num_series)
    ]
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": f"User traffic - {year}",
                    "basicChart": {
                        "chartType": "LINE",
                        "legendPosition": "RIGHT_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": "Month"},
                            {"position": "LEFT_AXIS", "title": "Users"},
                        ],
                        "domains": [
                            {
                                "domain": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 1,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 0,
                                                "endColumnIndex": 1,
                                            }
                                        ]
                                    }
                                }
                            }
                        ],
                        "series": series,
                        "headerCount": 1,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 5},
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 500,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [request]},
    ).execute()


def _pageviews_monthly_rows(monthly_data: dict, year: int, site_keys: list[str]) -> list[list]:
    """Build rows for Pageviews x month tab: PAGEVIEWS / 2026 header, Month, prior-year avg, Jan-Dec, % change, average. Two sites only."""
    if not monthly_data or not site_keys:
        return []
    by_month = monthly_data.get("by_month") or []
    prior_avg = monthly_data.get("prior_year_avg") or {}
    display_names = ["DallasBuilders.com", "DallasBuilders.org"]
    rows = []
    rows.append(["PAGEVIEWS", "", ""][: 1 + len(site_keys)])
    rows.append([str(year), "", ""][: 1 + len(site_keys)])
    rows.append(["Month"] + display_names[: len(site_keys)])
    rows.append([str(year - 1) + " average"] + [prior_avg.get(s, 0) for s in site_keys])
    for m in by_month:
        rows.append([m["month_name"]] + [m.get(s, 0) for s in site_keys])
    rows.append(["", "", ""][: 1 + len(site_keys)])
    import string
    def col_letter(n: int) -> str:
        return string.ascii_uppercase[n] if n < 26 else "A" + string.ascii_uppercase[n - 26]
    # % change: Jan vs 2025 avg (data row 5 vs row 4 in sheet), then Feb vs Jan (row 6 vs 5)
    rows.append(["% change"] + [f'=IF({col_letter(1+i)}4=0,"",({col_letter(1+i)}5-{col_letter(1+i)}4)/{col_letter(1+i)}4)' for i in range(len(site_keys))])
    rows.append([""] + [f'=IF({col_letter(1+i)}5=0,"",({col_letter(1+i)}6-{col_letter(1+i)}5)/{col_letter(1+i)}5)' for i in range(len(site_keys))])
    rows.append(["", "", ""][: 1 + len(site_keys)])
    rows.append(["average"] + [f'=AVERAGE({col_letter(1+i)}5:{col_letter(1+i)}16)' for i in range(len(site_keys))])
    return rows


def _format_duration_seconds(secs: int | float) -> str:
    """Format seconds as 0:MM:SS for average session duration."""
    s = int(secs or 0)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"0:{m:02d}:{s:02d}"


def _avg_sessions_rows(avg_sessions_data: dict, year: int, site_keys: list[str]) -> list[list]:
    """Build rows for Avg Sessions tab: row1 = year | sites, then Jan-Dec, then average. Values as 0:MM:SS."""
    if not avg_sessions_data or not site_keys:
        return []
    by_month = avg_sessions_data.get("by_month") or []
    averages = avg_sessions_data.get("average") or {}
    display_names = ["DallasBuilders.com", "DallasBuilders.org"]
    rows = []
    rows.append([str(year)] + display_names[: len(site_keys)])
    for m in by_month:
        rows.append([m["month_name"]] + [_format_duration_seconds(m.get(s)) for s in site_keys])
    rows.append(["average"] + [_format_duration_seconds(averages.get(s)) for s in site_keys])
    return rows


def _engagement_bounce_rows(bounce_data: dict, year: int, site_keys: list[str]) -> list[list]:
    """Build rows for Engagement/Bounce rates tab: title, year, blank, Month header, Jan-Dec (bounce %)."""
    if not bounce_data or not site_keys:
        return []
    by_month = bounce_data.get("by_month") or []
    display_names = ["DallasBuilders.com", "DallasBuilders.org"]
    rows = []
    rows.append(["Engagement rates", "", ""][: 1 + len(site_keys)])
    rows.append([str(year), "", ""][: 1 + len(site_keys)])
    rows.append(["", "", ""][: 1 + len(site_keys)])
    rows.append(["Month"] + display_names[: len(site_keys)])
    for m in by_month:
        vals = []
        for s in site_keys:
            v = m.get(s)
            vals.append(round(v, 2) if v is not None else "")
        rows.append([m["month_name"]] + vals)
    return rows


def _org_search_visibility_rows(data: dict) -> list[list]:
    """Build rows for ORG Search Visibility tab: B1 = title, row2 = Month | 2021..2026, Jan-Dec + average. Values 0-1 for Sheets % format."""
    if not data or not data.get("years"):
        return []
    title = data.get("title_label") or "Search Visibility Score"
    years = data["years"]
    by_year_month = data.get("by_year_month") or {}
    averages = data.get("averages") or {}
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    rows = []
    row1 = [""] + [title] + [""] * max(0, len(years) - 1)
    rows.append(row1)
    rows.append(["Month"] + [str(y) for y in years])
    for i, month_name in enumerate(month_names, start=1):
        vals = []
        for y in years:
            ym = by_year_month.get(y) or {}
            v = ym.get(i)
            vals.append(round(v, 4) if v is not None else "")
        rows.append([month_name] + vals)
    rows.append(["average"] + [round(averages[y], 4) if averages.get(y) is not None else "" for y in years])
    return rows


def _page_load_speeds_rows(
    speeds_data: list[dict],
    year: int,
    current_month: int,
    existing_rows: list[list] | None = None,
) -> list[list]:
    """Build rows for Page load speeds tab: 2026 | DallasBuilders.com | DallasBuilders.org, then Month, then Jan–Dec with LCP (desktop) per site. Always 14 rows x 3 columns. Merges into existing for current month if provided."""
    month_names = ["January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December"]
    lcp_com = None
    lcp_org = None
    for r in (speeds_data or []):
        site = (r.get("site") or "").lower().strip()
        lcp = r.get("lcp_sec")
        if site == "dallasbuilders.com" or site.endswith("dallasbuilders.com"):
            lcp_com = round(lcp, 2) if lcp is not None else None
        elif site == "dallasbuilders.org" or site.endswith("dallasbuilders.org"):
            lcp_org = round(lcp, 2) if lcp is not None else None

    year_str = str(year)

    def three_col(row: list, is_header_row: bool = False) -> list:
        # If header row has year in column B (A empty), use B,C,D as the three columns
        if is_header_row and len(row) >= 2 and (row[0] or "").strip() != year_str and (row[1] or "").strip() == year_str:
            return [
                row[1],
                row[2] if len(row) > 2 else "",
                row[3] if len(row) > 3 else "",
            ]
        return [row[0] if len(row) > 0 else "", row[1] if len(row) > 1 else "", row[2] if len(row) > 2 else ""]

    existing = None
    if existing_rows and len(existing_rows) >= 14:
        r0 = existing_rows[0]
        has_year = (len(r0) > 0 and (r0[0] or "").strip() == year_str) or (len(r0) > 1 and (r0[1] or "").strip() == year_str)
        if has_year:
            existing = [three_col(list(r), is_header_row=(i == 0)) for i, r in enumerate(existing_rows[:14])]

    # Write LCP as numbers (float) so the sheet shows numeric values, not text
    def cell_lcp(val):
        return round(float(val), 2) if val is not None else ""

    if existing:
        existing[0] = [year_str, "DallasBuilders.com", "DallasBuilders.org"]
        row_idx = 1 + current_month  # row 2 = Jan, 3 = Feb, ... 13 = Dec (1-based month)
        if row_idx < len(existing):
            existing[row_idx] = [
                month_names[current_month - 1],
                cell_lcp(lcp_com) if lcp_com is not None else existing[row_idx][1],
                cell_lcp(lcp_org) if lcp_org is not None else existing[row_idx][2],
            ]
        return existing

    rows = [
        [str(year), "DallasBuilders.com", "DallasBuilders.org"],
        ["Month", "", ""],
    ]
    for i, name in enumerate(month_names, start=1):
        if i == current_month:
            rows.append([name, cell_lcp(lcp_com), cell_lcp(lcp_org)])
        else:
            rows.append([name, "", ""])
    return rows


def _ensure_page_load_speeds_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
) -> None:
    """Create line chart 'Page Load Speeds' on the tab if missing. X=Month (col A rows 2-13), Y=Seconds (cols B, C)."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if sheet.get("charts"):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": "Page Load Speeds",
                    "basicChart": {
                        "chartType": "LINE",
                        "legendPosition": "BOTTOM_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": f"Month ({year})"},
                            {"position": "LEFT_AXIS", "title": "Seconds"},
                        ],
                        "domains": [
                            {
                                "domain": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 2,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 0,
                                                "endColumnIndex": 1,
                                            }
                                        ]
                                    }
                                }
                            }
                        ],
                        "series": [
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 2,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 1,
                                                "endColumnIndex": 2,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                            {
                                "series": {
                                    "sourceRange": {
                                        "sources": [
                                            {
                                                "sheetId": sheet_id,
                                                "startRowIndex": 2,
                                                "endRowIndex": 14,
                                                "startColumnIndex": 2,
                                                "endColumnIndex": 3,
                                            }
                                        ]
                                    }
                                },
                                "targetAxis": "LEFT_AXIS",
                            },
                        ],
                        "headerCount": 0,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 5},
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 500,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    try:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [request]},
        ).execute()
    except Exception:
        pass


def _format_accessibility_table(
    service,
    spreadsheet_id: str,
    tab_name: str,
) -> None:
    """Format the Accessibility tab: header row (row 0), borders A1:M7, freeze top row."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId))",
    ).execute()
    sheet_id = None
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") == tab_name:
            sheet_id = sheet.get("properties", {}).get("sheetId")
            break
    if sheet_id is None:
        return
    requests = [
        {
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 13},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": {"red": 0.92, "green": 0.92, "blue": 0.92},
                        "horizontalAlignment": "CENTER",
                        "textFormat": {"bold": True, "fontSize": 11},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
            }
        },
        {
            "updateBorders": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 7, "startColumnIndex": 0, "endColumnIndex": 13},
                "top": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "bottom": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "left": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "right": {"style": "SOLID", "width": 1, "color": {"red": 0.55, "green": 0.55, "blue": 0.55}},
                "innerHorizontal": {"style": "SOLID", "width": 1, "color": {"red": 0.85, "green": 0.85, "blue": 0.85}},
                "innerVertical": {"style": "SOLID", "width": 1, "color": {"red": 0.85, "green": 0.85, "blue": 0.85}},
            }
        },
        {
            "updateSheetProperties": {
                "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
                "fields": "gridProperties.frozenRowCount",
            }
        },
    ]
    try:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": requests},
        ).execute()
    except Exception:
        pass


def _ensure_accessibility_chart(
    service,
    spreadsheet_id: str,
    tab_name: str,
    year: int,
) -> None:
    """Create line chart 'Accessibility Scores x website' if missing. X=sites (A2:A7), Y=Score (0-100), one series per month (B..M)."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId),charts)",
    ).execute()
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") != tab_name:
            continue
        if sheet.get("charts"):
            return
        sheet_id = sheet.get("properties", {}).get("sheetId")
        if sheet_id is None:
            return
        break
    else:
        return
    # Domain: site names (A2:A7). Series: B1:B7, C1:C7, ... M1:M7 so row 0 gives series names (January, February, ...)
    series = []
    for col in range(1, 13):
        series.append({
            "series": {
                "sourceRange": {
                    "sources": [{
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": 7,
                        "startColumnIndex": col,
                        "endColumnIndex": col + 1,
                    }]
                }
            },
            "targetAxis": "LEFT_AXIS",
        })
    request = {
        "addChart": {
            "chart": {
                "spec": {
                    "title": "Accessibility Scores x website",
                    "basicChart": {
                        "chartType": "LINE",
                        "legendPosition": "BOTTOM_LEGEND",
                        "axis": [
                            {"position": "BOTTOM_AXIS", "title": "Website"},
                            {"position": "LEFT_AXIS", "title": "Score (0-100)"},
                        ],
                        "domains": [{
                            "domain": {
                                "sourceRange": {
                                    "sources": [{
                                        "sheetId": sheet_id,
                                        "startRowIndex": 1,
                                        "endRowIndex": 7,
                                        "startColumnIndex": 0,
                                        "endColumnIndex": 1,
                                    }]
                                }
                            }
                        }],
                        "series": series,
                        "headerCount": 1,
                    },
                },
                "position": {
                    "overlayPosition": {
                        "anchorCell": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 14},
                        "offsetXPixels": 10,
                        "offsetYPixels": 10,
                        "widthPixels": 520,
                        "heightPixels": 320,
                    }
                },
            }
        }
    }
    try:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [request]},
        ).execute()
    except Exception:
        pass


def _format_page_load_speeds_table(
    service,
    spreadsheet_id: str,
    tab_name: str,
) -> None:
    """Format the Page load speeds tab as a table: header row style, borders A1:C14, freeze top 2 rows."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId))",
    ).execute()
    sheet_id = None
    for sheet in meta.get("sheets", []):
        if sheet.get("properties", {}).get("title") == tab_name:
            sheet_id = sheet.get("properties", {}).get("sheetId")
            break
    if sheet_id is None:
        return
    requests = [
        # Header row (year + site names): bold, light gray background, center
        {
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 3},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": {"red": 0.9, "green": 0.9, "blue": 0.9},
                        "horizontalAlignment": "CENTER",
                        "textFormat": {"bold": True, "fontSize": 11},
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,textFormat)",
            }
        },
        # Row 2 (Month): bold
        {
            "repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 2, "startColumnIndex": 0, "endColumnIndex": 3},
                "cell": {
                    "userEnteredFormat": {
                        "textFormat": {"bold": True},
                    }
                },
                "fields": "userEnteredFormat.textFormat",
            }
        },
        # Borders around table A1:C14
        {
            "updateBorders": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 14, "startColumnIndex": 0, "endColumnIndex": 3},
                "top": {"style": "SOLID", "width": 1, "color": {"red": 0.6, "green": 0.6, "blue": 0.6}},
                "bottom": {"style": "SOLID", "width": 1, "color": {"red": 0.6, "green": 0.6, "blue": 0.6}},
                "left": {"style": "SOLID", "width": 1, "color": {"red": 0.6, "green": 0.6, "blue": 0.6}},
                "right": {"style": "SOLID", "width": 1, "color": {"red": 0.6, "green": 0.6, "blue": 0.6}},
                "innerHorizontal": {"style": "SOLID", "width": 1, "color": {"red": 0.8, "green": 0.8, "blue": 0.8}},
                "innerVertical": {"style": "SOLID", "width": 1, "color": {"red": 0.8, "green": 0.8, "blue": 0.8}},
            }
        },
        # Freeze top 2 rows (year + Month)
        {
            "updateSheetProperties": {
                "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 2}},
                "fields": "gridProperties.frozenRowCount",
            }
        },
    ]
    try:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": requests},
        ).execute()
    except Exception:
        pass


def _geo_rows(geo_data: list[dict]) -> list[list]:
    """Build rows for GEO tab: two sections (.COM left, .ORG right). Each: TOTAL, heading, US/Texas/Dallas (count + %), Country|Users table, then Map chart data (US + all states) for Insert > Chart > Geo chart."""
    if not geo_data or len(geo_data) < 2:
        return []
    com = next((g for g in geo_data if "dallasbuilders.com" in (g.get("site") or "").lower()), geo_data[0])
    org = next((g for g in geo_data if "dallasbuilders.org" in (g.get("site") or "").lower()), geo_data[1] if len(geo_data) > 1 else geo_data[0])
    def pct_str(v):
        return f"{v}%" if v is not None else ""
    rows = [
        ["TOTAL", com.get("total") or 0, "", "TOTAL", org.get("total") or 0, ""],
        [".COM", "", "", ".ORG", "", ""],
        ["United States", com.get("us_count") or 0, pct_str(com.get("us_pct")), "United States", org.get("us_count") or 0, pct_str(org.get("us_pct"))],
        ["Texas", com.get("texas_count") or 0, pct_str(com.get("texas_pct")), "Texas", org.get("texas_count") or 0, pct_str(org.get("texas_pct"))],
        ["Dallas", com.get("dallas_count") or 0, pct_str(com.get("dallas_pct")), "Dallas", org.get("dallas_count") or 0, pct_str(org.get("dallas_pct"))],
        ["Country", "Users", "", "Country", "Users", ""],
    ]
    com_countries = com.get("countries") or []
    org_countries = org.get("countries") or []
    for i in range(max(len(com_countries), len(org_countries))):
        c_left = com_countries[i] if i < len(com_countries) else {}
        c_right = org_countries[i] if i < len(org_countries) else {}
        rows.append([
            c_left.get("country", ""),
            c_left.get("users", "") if c_left else "",
            "",
            c_right.get("country", ""),
            c_right.get("users", "") if c_right else "",
            "",
        ])
    # Map chart data: State | Users only (no country/city, no extra columns). Geo chart needs exactly 2 columns and state names only for "United States" region mode.
    com_states = com.get("states") or []
    org_states = org.get("states") or []
    rows.append([])
    rows.append(["Map chart – select 2 cols only (State, Users)", "", "", "Map chart – select 2 cols only (State, Users)", "", ""])
    rows.append(["State", "Users", "", "State", "Users", ""])
    for i in range(max(len(com_states), len(org_states))):
        s_left = com_states[i] if i < len(com_states) else {}
        s_right = org_states[i] if i < len(org_states) else {}
        rows.append([
            s_left.get("region", ""),
            s_left.get("users", "") if s_left else "",
            "",
            s_right.get("region", ""),
            s_right.get("users", "") if s_right else "",
            "",
        ])
    return rows


# Accessibility tab: site domain -> display name (matches sheet image)
ACCESSIBILITY_DISPLAY_NAMES = {
    "dallasbuilders.org": "DallasBuilders.org",
    "dallasbuilders.com": "DallasBuilders.com",
    "paradeofhomesdallas.com": "Parade of Homes",
    "mcsamawards.com": "McSam Awards",
    "greenbuilttexas.com": "Green Built Texas",
    "registry.greenbuilttexas.com": "GBT Registry",
}

MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]


def _accessibility_rows(
    accessibility_data: list[dict],
    year: int,
    current_month: int,
    site_order: list[str],
    existing_rows: list[list] | None = None,
) -> list[list]:
    """Build rows for Accessibility tab: sites as rows, months as columns. Row 0 = month names, rows 1+ = site name + scores.
    Merges new scores for current_month into existing sheet data."""
    display = ACCESSIBILITY_DISPLAY_NAMES
    scores_by_site = { (r.get("site") or "").strip().lower(): r.get("accessibility_score") for r in (accessibility_data or []) }

    # Header row: blank, January, February, ..., December
    header = [""] + [MONTH_NAMES[i] for i in range(12)]
    # Data rows: one per site in site_order
    data_rows = []
    for site in site_order:
        name = display.get(site, site.replace(".", " ").title())
        row = [name]
        for m in range(1, 13):
            row.append("")  # fill in from existing or current pull
        data_rows.append(row)

    # Merge from existing: parse existing_rows if present (row 0 = headers, rows 1+ = site rows)
    if existing_rows and len(existing_rows) >= 2:
        for r in range(1, min(len(existing_rows), 1 + len(site_order))):
            ex = existing_rows[r]
            if not ex or r - 1 >= len(data_rows):
                continue
            if len(ex) > 0:
                data_rows[r - 1][0] = ex[0]
            for c in range(1, min(len(ex), 13)):
                if c < len(data_rows[r - 1]) and ex[c] is not None and str(ex[c]).strip() != "":
                    data_rows[r - 1][c] = ex[c]

    # Overwrite current month column with new scores
    col_idx = current_month  # 1-based month -> column index (1 = January)
    if 1 <= col_idx <= 12:
        for i, site in enumerate(site_order):
            if i < len(data_rows):
                val = scores_by_site.get(site) or scores_by_site.get(site.replace("https://", "").split("/")[0])
                if val is not None:
                    data_rows[i][col_idx] = round(val) if isinstance(val, (int, float)) else val

    return [header] + data_rows


def _page_authority_rows(moz_data: list[dict], report_date: str, site_filter: list[str] | None = None) -> list[list]:
    """Build rows for Page authority tab: Site, Page Authority, Report Date. Optional site_filter (e.g. .com and .org only)."""
    header = ["Site", "Page Authority", "Report Date"]
    rows = [header]
    for r in moz_data:
        site = r.get("site", "")
        if site_filter and site not in site_filter:
            continue
        rows.append([
            site,
            r.get("page_authority"),
            report_date,
        ])
    return rows


def _users_by_channel_rows(channel_data: list[dict], domain_display_names: dict[str, str] | None = None) -> list[list]:
    """Build rows for Users by channel tab: two tables (Channel | Count | %), one per site, separated by 2 empty rows.
    domain_display_names maps site domain to display name (e.g. dallasbuilders.com -> DallasBuilders.com)."""
    display = domain_display_names or {}
    rows = []
    for i, site_data in enumerate(channel_data):
        if i:
            rows.append([])
            rows.append([])
        site = site_data.get("site", "")
        name = display.get(site) or site.replace("dallasbuilders.", "DallasBuilders.")
        channels = site_data.get("channels") or []
        rows.append(["Channel", name, ""])  # B:C merged per table
        for c in channels:
            pct = c.get("pct")
            pct_str = f"{pct}%" if pct is not None else ""
            rows.append([c.get("channel", ""), c.get("users", 0), pct_str])
    return rows


def _pages_org_rows(pages_data: list[dict]) -> list[list]:
    """Build rows for Pages on .ORG: Row1 merged THIS MONTH / LAST MONTH; Row2 sub-headers; then data (Category, Users, Page views, % change, Last month Users)."""
    # Row 1: blank, THIS MONTH (merge B1:D1), LAST MONTH (merge E1:F1). Six columns.
    rows = [
        ["", "THIS MONTH", "", "", "LAST MONTH", ""],
        ["", "Users", "Page views", "% change in use Users", "Users", ""],
    ]
    for r in pages_data:
        pct = r.get("pct_change")
        if pct is not None:
            pct_str = f"{pct}%" if pct != 0 else "0%"
        else:
            pct_str = ""
        rows.append([
            r.get("name", ""),
            r.get("this_month_users", 0),
            r.get("this_month_page_views", 0),
            pct_str,
            r.get("last_month_users", 0),
            "",
        ])
    return rows


def write_sheet(
    spreadsheet_id: str,
    moz_sheet_name: str,
    moz_range: str,
    ga4_sheet_name: str,
    ga4_range: str,
    moz_data: list[dict],
    ga4_data: list[dict],
    report_date: str,
    credentials_path: str | None = None,
    daily_users_data: list[dict] | None = None,
    daily_users_tab: str | None = None,
    daily_users_sites: list[str] | None = None,
    monthly_users_data: dict | None = None,
    monthly_users_tab: str | None = None,
    monthly_users_year: int | None = None,
    monthly_users_sites: list[str] | None = None,
    pages_org_data: list[dict] | None = None,
    pages_org_tab: str | None = None,
    pageviews_monthly_data: dict | None = None,
    pageviews_monthly_tab: str | None = None,
    pageviews_monthly_year: int | None = None,
    pageviews_monthly_sites: list[str] | None = None,
    avg_sessions_data: dict | None = None,
    avg_sessions_tab: str | None = None,
    avg_sessions_year: int | None = None,
    avg_sessions_sites: list[str] | None = None,
    engagement_bounce_data: dict | None = None,
    engagement_bounce_tab: str | None = None,
    engagement_bounce_year: int | None = None,
    engagement_bounce_sites: list[str] | None = None,
    org_search_visibility_data: dict | None = None,
    org_search_visibility_tab: str | None = None,
    com_search_visibility_data: dict | None = None,
    com_search_visibility_tab: str | None = None,
    page_load_speeds_data: list[dict] | None = None,
    page_load_speeds_tab: str | None = None,
    geo_data: list[dict] | None = None,
    geo_tab: str | None = None,
    accessibility_data: list[dict] | None = None,
    accessibility_tab: str | None = None,
    accessibility_sites: list[str] | None = None,
    page_authority_tab: str | None = None,
    page_authority_sites: list[str] | None = None,
    users_by_channel_data: list[dict] | None = None,
    users_by_channel_tab: str | None = None,
    comparison_traffic_data: dict | None = None,
    comparison_traffic_tab: str | None = None,
    comparison_traffic_year: int | None = None,
    comparison_traffic_sites: list[str] | None = None,
) -> None:
    """
    Write Moz and GA4 data to the given spreadsheet.
    If daily_users_tab is set and daily_users_data provided, writes a third tab: Day | sites | Total.
    If monthly_users_tab is set and monthly_users_data provided, writes Users x month layout (test tab).
    If pageviews_monthly_tab is set and pageviews_monthly_data provided, writes Pageviews x month layout.
    If avg_sessions_tab is set and avg_sessions_data provided, writes Avg Sessions (engagement time) table.
    If engagement_bounce_tab is set and engagement_bounce_data provided, writes Engagement/Bounce rates table.
    If org_search_visibility_tab is set and org_search_visibility_data provided, writes ORG Search Visibility table.
    If com_search_visibility_tab and com_search_visibility_data provided, writes COM search visibility table.
    If page_load_speeds_tab is set and page_load_speeds_data provided, writes Page load speeds table.
    If pages_org_tab is set and pages_org_data provided, writes Pages on .ORG table (THIS MONTH / LAST MONTH layout).
    If geo_tab is set and geo_data provided, writes GEO tab (.COM and .ORG geographic breakdown).
    If accessibility_tab and accessibility_data provided, writes Accessibility tab (Lighthouse scores per site).
    If page_authority_tab is set, writes Page authority from moz_data (filtered by page_authority_sites).
    If users_by_channel_tab and users_by_channel_data provided, writes Users by channel (two tables: .com and .org).
    If comparison_traffic_tab and comparison_traffic_data provided, writes Comparison traffic (User traffic year table + line chart).
    """
    service = _get_sheets_service(credentials_path)
    moz_rows = _moz_rows(moz_data, report_date)
    ga4_rows = _ga4_rows(ga4_data, report_date)

    # Determine range size from data (end row = number of rows we're writing)
    moz_end_col = len(moz_rows[0]) if moz_rows else 6
    moz_end_row = len(moz_rows)
    ga4_end_col = len(ga4_rows[0]) if ga4_rows else 7
    ga4_end_row = len(ga4_rows)

    import string
    def col_letter(n: int) -> str:
        if n <= 26:
            return string.ascii_uppercase[n - 1]
        return col_letter((n - 1) // 26) + string.ascii_uppercase[(n - 1) % 26]

    def quoted_sheet(name: str) -> str:
        if not name or name.isalnum():
            return name
        return "'" + name.replace("'", "''") + "'"

    tab_names = [moz_sheet_name, ga4_sheet_name]
    data_updates = [
        (moz_sheet_name, moz_rows, moz_end_col, moz_end_row),
        (ga4_sheet_name, ga4_rows, ga4_end_col, ga4_end_row),
    ]

    if daily_users_tab and daily_users_data is not None and daily_users_sites:
        du_rows = _daily_users_rows(daily_users_data, daily_users_sites)
        du_end_col = len(du_rows[0]) if du_rows else 1
        du_end_row = len(du_rows)
        tab_names.append(daily_users_tab)
        data_updates.append((daily_users_tab, du_rows, du_end_col, du_end_row))

    if monthly_users_tab and monthly_users_data and monthly_users_year is not None and monthly_users_sites:
        mu_rows = _monthly_users_rows(monthly_users_data, monthly_users_year, monthly_users_sites)
        if mu_rows:
            mu_end_col = len(mu_rows[0])
            mu_end_row = len(mu_rows)
            tab_names.append(monthly_users_tab)
            data_updates.append((monthly_users_tab, mu_rows, mu_end_col, mu_end_row))

    if pages_org_tab and pages_org_data:
        po_rows = _pages_org_rows(pages_org_data)
        if po_rows:
            po_end_col = len(po_rows[0])
            po_end_row = len(po_rows)
            tab_names.append(pages_org_tab)
            data_updates.append((pages_org_tab, po_rows, po_end_col, po_end_row))

    if pageviews_monthly_tab and pageviews_monthly_data and pageviews_monthly_year is not None and pageviews_monthly_sites:
        pv_rows = _pageviews_monthly_rows(pageviews_monthly_data, pageviews_monthly_year, pageviews_monthly_sites)
        if pv_rows:
            pv_end_col = len(pv_rows[0])
            pv_end_row = len(pv_rows)
            tab_names.append(pageviews_monthly_tab)
            data_updates.append((pageviews_monthly_tab, pv_rows, pv_end_col, pv_end_row))

    if avg_sessions_tab and avg_sessions_data and avg_sessions_year is not None and avg_sessions_sites:
        av_rows = _avg_sessions_rows(avg_sessions_data, avg_sessions_year, avg_sessions_sites)
        if av_rows:
            av_end_col = len(av_rows[0])
            av_end_row = len(av_rows)
            tab_names.append(avg_sessions_tab)
            data_updates.append((avg_sessions_tab, av_rows, av_end_col, av_end_row))

    if engagement_bounce_tab and engagement_bounce_data and engagement_bounce_year is not None and engagement_bounce_sites:
        eb_rows = _engagement_bounce_rows(engagement_bounce_data, engagement_bounce_year, engagement_bounce_sites)
        if eb_rows:
            eb_end_col = len(eb_rows[0])
            eb_end_row = len(eb_rows)
            tab_names.append(engagement_bounce_tab)
            data_updates.append((engagement_bounce_tab, eb_rows, eb_end_col, eb_end_row))

    if org_search_visibility_tab and org_search_visibility_data:
        osv_rows = _org_search_visibility_rows(org_search_visibility_data)
        if osv_rows:
            osv_end_col = len(osv_rows[0])
            osv_end_row = len(osv_rows)
            tab_names.append(org_search_visibility_tab)
            data_updates.append((org_search_visibility_tab, osv_rows, osv_end_col, osv_end_row))

    if com_search_visibility_tab and com_search_visibility_data:
        csv_rows = _org_search_visibility_rows(com_search_visibility_data)
        if csv_rows:
            csv_end_col = len(csv_rows[0])
            csv_end_row = len(csv_rows)
            tab_names.append(com_search_visibility_tab)
            data_updates.append((com_search_visibility_tab, csv_rows, csv_end_col, csv_end_row))

    if page_load_speeds_tab:
        tab_names.append(page_load_speeds_tab)
    if geo_tab and geo_data:
        tab_names.append(geo_tab)
        geo_rows = _geo_rows(geo_data)
        if geo_rows:
            geo_end_col = len(geo_rows[0])
            geo_end_row = len(geo_rows)
            data_updates.append((geo_tab, geo_rows, geo_end_col, geo_end_row))

    if accessibility_tab:
        tab_names.append(accessibility_tab)

    if page_authority_tab and moz_data and page_authority_sites:
        pa_rows = _page_authority_rows(moz_data, report_date, site_filter=page_authority_sites)
        if pa_rows:
            tab_names.append(page_authority_tab)
            pa_end_col = len(pa_rows[0])
            pa_end_row = len(pa_rows)
            data_updates.append((page_authority_tab, pa_rows, pa_end_col, pa_end_row))

    if users_by_channel_tab and users_by_channel_data:
        ubc_rows = _users_by_channel_rows(
            users_by_channel_data,
            domain_display_names={"dallasbuilders.com": "DallasBuilders.com", "dallasbuilders.org": "DallasBuilders.org"},
        )
        if ubc_rows:
            tab_names.append(users_by_channel_tab)
            ubc_end_col = len(ubc_rows[0])
            ubc_end_row = len(ubc_rows)
            data_updates.append((users_by_channel_tab, ubc_rows, ubc_end_col, ubc_end_row))

    if comparison_traffic_tab and comparison_traffic_data and comparison_traffic_year is not None and comparison_traffic_sites:
        ct_rows = _comparison_traffic_rows(
            comparison_traffic_data, comparison_traffic_year, comparison_traffic_sites
        )
        if ct_rows:
            tab_names.append(comparison_traffic_tab)
            ct_end_col = len(ct_rows[0])
            ct_end_row = len(ct_rows)
            data_updates.append((comparison_traffic_tab, ct_rows, ct_end_col, ct_end_row))

    _ensure_sheets(service, spreadsheet_id, tab_names)

    # Page load speeds: LCP by month (year | .com | .org, then Jan–Dec). Always write 14x3; merge into existing when present.
    pls_clear_after = False
    pls_chart_year = None
    if page_load_speeds_tab:
        from datetime import date
        today = date.today()
        pls_year = today.year
        pls_month = today.month
        existing_pls = None
        try:
            quoted = "'" + page_load_speeds_tab.replace("'", "''") + "'" if any(c in page_load_speeds_tab for c in " '\"") else page_load_speeds_tab
            result = service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=f"{quoted}!A1:C14",
            ).execute()
            existing_pls = result.get("values")
        except Exception:
            pass
        pls_rows = _page_load_speeds_rows(page_load_speeds_data or [], pls_year, pls_month, existing_pls)
        if pls_rows:
            data_updates.append((page_load_speeds_tab, pls_rows, 3, 14))
            pls_clear_after = True
            pls_chart_year = pls_year

    # Accessibility: sites as rows, months as columns. Merge current month into existing sheet.
    acc_chart_year = None
    if accessibility_tab:
        from datetime import date
        today = date.today()
        acc_year = today.year
        acc_month = today.month
        # Site order: from config (accessibility_sites) or from pull result so we always write when tab is set
        if accessibility_sites:
            site_order = [s.strip().lower() if isinstance(s, str) else str(s).strip().lower() for s in accessibility_sites if s]
        else:
            site_order = [str((r or {}).get("site", "")).strip().lower() for r in (accessibility_data or []) if (r or {}).get("site")]
        existing_acc = None
        try:
            acc_quoted = "'" + accessibility_tab.replace("'", "''") + "'" if any(c in accessibility_tab for c in " '\"") else accessibility_tab
            result = service.spreadsheets().values().get(
                spreadsheetId=spreadsheet_id,
                range=f"{acc_quoted}!A1:M8",
            ).execute()
            existing_acc = result.get("values")
        except Exception:
            pass
        acc_rows = _accessibility_rows(
            accessibility_data or [],
            year=acc_year,
            current_month=acc_month,
            site_order=site_order,
            existing_rows=existing_acc,
        )
        if acc_rows:
            acc_end_col = len(acc_rows[0])
            acc_end_row = len(acc_rows)
            data_updates.append((accessibility_tab, acc_rows, acc_end_col, acc_end_row))
            acc_chart_year = acc_year

    body_data = [
        {"range": f"{quoted_sheet(name)}!A1:{col_letter(cols)}{rows}", "values": values}
        for name, values, cols, rows in data_updates
    ]
    service.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"valueInputOption": "USER_ENTERED", "data": body_data},
    ).execute()

    # Format all data tabs as clear tables (header row, borders, freeze). Skip Page load speeds (has custom formatting).
    try:
        meta = service.spreadsheets().get(
            spreadsheetId=spreadsheet_id,
            fields="sheets(properties(title,sheetId))",
        ).execute()
        title_to_sheet_id = {
            s.get("properties", {}).get("title"): s.get("properties", {}).get("sheetId")
            for s in meta.get("sheets", [])
        }
        format_requests = []
        for name, _values, cols, rows in data_updates:
            if not name or name in (page_load_speeds_tab, accessibility_tab) or rows < 1 or cols < 1:
                continue
            sheet_id = title_to_sheet_id.get(name)
            if sheet_id is None:
                continue
            # Monthly-style tabs: two header rows (year + column labels), freeze both
            monthly_style = name in (monthly_users_tab, pageviews_monthly_tab, engagement_bounce_tab, org_search_visibility_tab, com_search_visibility_tab, pages_org_tab, comparison_traffic_tab)
            freeze = 2 if monthly_style else 1
            header_rows = 2 if monthly_style else 1
            format_requests.extend(_format_data_table_requests(sheet_id, cols, rows, freeze_rows=freeze, header_rows=header_rows))
        # Merges: Pages on .ORG (THIS MONTH B1:D1, LAST MONTH E1:F1); Users by channel (domain header per table B:C)
        if pages_org_tab:
            sid = title_to_sheet_id.get(pages_org_tab)
            if sid is not None:
                format_requests.append({
                    "mergeCells": {
                        "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 1, "endColumnIndex": 4},
                        "mergeType": "MERGE_ALL",
                    }
                })
                format_requests.append({
                    "mergeCells": {
                        "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 4, "endColumnIndex": 6},
                        "mergeType": "MERGE_ALL",
                    }
                })
        if users_by_channel_tab:
            sid = title_to_sheet_id.get(users_by_channel_tab)
            if sid is not None:
                # First table: row 0 B:C; second table: row 8 B:C (after 1 header + 5 data + 2 empty)
                format_requests.append({
                    "mergeCells": {
                        "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 1, "endColumnIndex": 3},
                        "mergeType": "MERGE_ALL",
                    }
                })
                format_requests.append({
                    "mergeCells": {
                        "range": {"sheetId": sid, "startRowIndex": 8, "endRowIndex": 9, "startColumnIndex": 1, "endColumnIndex": 3},
                        "mergeType": "MERGE_ALL",
                    }
                })
        if format_requests:
            service.spreadsheets().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={"requests": format_requests},
            ).execute()
    except Exception:
        pass

    # Clear old columns (D onward) and extra rows on Page load speeds so only 3-column layout remains
    if pls_clear_after and page_load_speeds_tab:
        try:
            pls_quoted = "'" + page_load_speeds_tab.replace("'", "''") + "'" if any(c in page_load_speeds_tab for c in " '\"") else page_load_speeds_tab
            service.spreadsheets().values().clear(
                spreadsheetId=spreadsheet_id,
                range=f"{pls_quoted}!D1:Z500",
            ).execute()
        except Exception:
            pass
        _format_page_load_speeds_table(service, spreadsheet_id, page_load_speeds_tab)
    if page_load_speeds_tab and pls_chart_year is not None:
        _ensure_page_load_speeds_chart(service, spreadsheet_id, page_load_speeds_tab, pls_chart_year)

    # Accessibility: format table and ensure line chart (sites on X, score on Y, one series per month)
    if accessibility_tab and acc_chart_year is not None:
        _format_accessibility_table(service, spreadsheet_id, accessibility_tab)
        _ensure_accessibility_chart(service, spreadsheet_id, accessibility_tab, acc_chart_year)

    if daily_users_tab and report_date:
        _update_daily_users_chart_title(service, spreadsheet_id, daily_users_tab, report_date)
    if monthly_users_tab and monthly_users_year is not None:
        _ensure_monthly_users_chart(service, spreadsheet_id, monthly_users_tab, monthly_users_year)
    if pageviews_monthly_tab and pageviews_monthly_year is not None:
        _ensure_pageviews_monthly_chart(service, spreadsheet_id, pageviews_monthly_tab, pageviews_monthly_year)
    if avg_sessions_tab and avg_sessions_year is not None:
        _ensure_avg_sessions_chart(service, spreadsheet_id, avg_sessions_tab, avg_sessions_year)
    if engagement_bounce_tab and engagement_bounce_year is not None:
        _ensure_engagement_bounce_chart(service, spreadsheet_id, engagement_bounce_tab, engagement_bounce_year)
    if comparison_traffic_tab and comparison_traffic_year is not None and comparison_traffic_sites:
        _ensure_comparison_traffic_chart(
            service, spreadsheet_id, comparison_traffic_tab, comparison_traffic_year, len(comparison_traffic_sites)
        )
