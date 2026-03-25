#!/usr/bin/env python3
"""
Compare spreadsheet tabs to config: list mapped tabs (config → sheet) and any tabs in the sheet that are not mapped.
Run from repo root: python scripts/check_tabs.py
"""
import os
import sys
from pathlib import Path

# Repo root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml
from write_sheet import _get_sheets_service

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def load_config(config_path: str | None = None) -> dict:
    path = config_path or os.environ.get("SEO_CONFIG", "config.yaml")
    p = Path(__file__).resolve().parent.parent / path
    if not p.is_file():
        p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Config not found: {path}")
    with open(p, "r") as f:
        return yaml.safe_load(f) or {}


def get_mapped_tab_names(config: dict) -> list[tuple[str, str]]:
    """Return list of (config_key, tab_name) for every sheet tab defined in config."""
    sheet = config.get("sheet") or {}
    out = []
    for key in (
        "moz", "ga4", "daily_users", "monthly_users", "pageviews_monthly",
        "avg_sessions", "engagement_bounce", "page_load_speeds",
        "org_search_visibility", "com_search_visibility", "geo",
        "accessibility", "page_authority", "users_by_channel", "comparison_traffic", "pages_org",
    ):
        block = sheet.get(key)
        if not isinstance(block, dict):
            continue
        tab = block.get("tab")
        if tab and isinstance(tab, str) and tab.strip():
            out.append((key, tab.strip()))
    return out


def get_sheet_titles(service, spreadsheet_id: str) -> list[str]:
    """Return list of tab (sheet) titles in the spreadsheet."""
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title))",
    ).execute()
    return [s.get("properties", {}).get("title") or "" for s in meta.get("sheets", [])]


def main() -> None:
    config = load_config()
    spreadsheet_id = (config.get("spreadsheet_id") or "").strip()
    if not spreadsheet_id:
        print("No spreadsheet_id in config.")
        sys.exit(1)

    service = _get_sheets_service(config.get("credentials_path") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))
    existing = get_sheet_titles(service, spreadsheet_id)
    existing_set = {t for t in existing if t}

    mapped = get_mapped_tab_names(config)
    mapped_names = {name for _key, name in mapped}

    print("=== Mapped tabs (config → sheet) ===\n")
    print(f"{'Config key':<28} {'Tab name':<35} In sheet?")
    print("-" * 75)
    for key, name in mapped:
        in_sheet = "Yes" if name in existing_set else "No"
        print(f"{key:<28} {name:<35} {in_sheet}")

    unmapped = [t for t in existing if t and t not in mapped_names]
    print("\n=== Tabs in spreadsheet but NOT mapped in config ===\n")
    if not unmapped:
        print("(none)")
    else:
        for t in sorted(unmapped):
            print(f"  • {t}")

    missing = [name for _key, name in mapped if name not in existing_set]
    if missing:
        print("\n=== Mapped tab names that do NOT exist in the sheet (will be created on next write) ===\n")
        for name in missing:
            print(f"  • {name}")


if __name__ == "__main__":
    main()
