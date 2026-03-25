"""
One-off migration: copy all tabs and their data from an existing Google Sheet
(source) to the sheet used by the report (destination). Use this to seed the
new sheet with structure and historical data from the old one.

Requires:
  - Both spreadsheets shared with the service account (Editor):
    seo-report-automation@seo-automation-tool-489619.iam.gserviceaccount.com
  - config.yaml: spreadsheet_id = destination (new sheet)
  - config.yaml: source_spreadsheet_id = source (old sheet to copy from)

Run: python copy_sheet.py
"""

import os
import sys
from pathlib import Path

import yaml

# Reuse Sheets auth from write_sheet
from write_sheet import _get_sheets_service


def _load_config() -> dict:
    path = os.environ.get("SEO_CONFIG") or Path(__file__).parent / "config.yaml"
    with open(path, "r") as f:
        return yaml.safe_load(f) or {}


def _quote_sheet_name(name: str) -> str:
    """Quote sheet name for A1 range if it contains space or '."""
    if not name:
        return "Sheet1"
    if any(c in name for c in " '\""):
        return "'" + name.replace("'", "''") + "'"
    return name


def _col_to_letter(n: int) -> str:
    """0-based column index to column letter(s). 0 -> A, 26 -> AA."""
    if n < 0:
        return "A"
    s = ""
    while True:
        s = chr(65 + (n % 26)) + s
        n = n // 26 - 1
        if n < 0:
            break
    return s or "A"


def copy_all_tabs(
    service,
    source_id: str,
    dest_id: str,
    credentials_path: str | None = None,
    copy_aliases: dict | None = None,
) -> None:
    """Copy every tab and its cell values from source to destination. Creates missing tabs in dest.
    copy_aliases: optional map of source_tab_name -> destination_tab_name to also write the same data there (e.g. "Avg Sessions" -> "Avg Sessions Test").
    """
    copy_aliases = copy_aliases or {}
    # Get source sheet list and dimensions
    meta_src = service.spreadsheets().get(
        spreadsheetId=source_id,
        fields="sheets(properties(title,sheetId,gridProperties(rowCount,columnCount)))",
    ).execute()
    sheets_src = meta_src.get("sheets") or []

    # Get destination sheet titles
    meta_dst = service.spreadsheets().get(
        spreadsheetId=dest_id,
        fields="sheets(properties(title))",
    ).execute()
    existing_dst = {s["properties"]["title"] for s in (meta_dst.get("sheets") or [])}

    # Tabs to create: source tab names plus any alias names that don't exist yet
    tab_names_to_add = set()
    for s in sheets_src:
        t = s["properties"]["title"]
        if t not in existing_dst:
            tab_names_to_add.add(t)
        alias = copy_aliases.get(t)
        if alias and alias not in existing_dst and alias not in tab_names_to_add:
            tab_names_to_add.add(alias)
    to_add = sorted(tab_names_to_add)
    if to_add:
        service.spreadsheets().batchUpdate(
            spreadsheetId=dest_id,
            body={
                "requests": [{"addSheet": {"properties": {"title": name}}} for name in to_add],
            },
        ).execute()
        print(f"Created {len(to_add)} tab(s) in destination: {', '.join(to_add)}")
        existing_dst = existing_dst | set(to_add)

    # Copy data for each tab
    for sheet in sheets_src:
        title = sheet["properties"]["title"]
        grid = sheet["properties"].get("gridProperties") or {}
        row_count = max(1, grid.get("rowCount") or 1000)
        col_count = max(1, grid.get("columnCount") or 100)
        end_col = _col_to_letter(col_count - 1)
        range_spec = f"{_quote_sheet_name(title)}!A1:{end_col}{row_count}"

        try:
            result = service.spreadsheets().values().get(
                spreadsheetId=source_id,
                range=range_spec,
            ).execute()
        except Exception as e:
            print(f"  Skip '{title}': could not read ({e})")
            continue

        values = result.get("values") or []
        if not values:
            print(f"  '{title}': no data")
            continue

        dest_range = f"{_quote_sheet_name(title)}!A1"
        try:
            service.spreadsheets().values().update(
                spreadsheetId=dest_id,
                range=dest_range,
                valueInputOption="USER_ENTERED",
                body={"values": values},
            ).execute()
            print(f"  '{title}': copied {len(values)} rows x {len(values[0]) if values else 0} cols")
        except Exception as e:
            print(f"  '{title}': write failed ({e})")
            continue

        # If this tab has an alias, write the same data to the alias tab (e.g. "Avg Sessions Test")
        alias = copy_aliases.get(title)
        if alias and alias != title:
            alias_range = f"{_quote_sheet_name(alias)}!A1"
            try:
                service.spreadsheets().values().update(
                    spreadsheetId=dest_id,
                    range=alias_range,
                    valueInputOption="USER_ENTERED",
                    body={"values": values},
                ).execute()
                print(f"  -> also copied to '{alias}'")
            except Exception as e:
                print(f"  -> copy to '{alias}' failed ({e})")


def main() -> int:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    config = _load_config()
    source_id = (config.get("source_spreadsheet_id") or "").strip()
    dest_id = (config.get("spreadsheet_id") or "").strip()
    credentials_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")

    if not source_id:
        print("Config has no source_spreadsheet_id. Add to config.yaml:", file=sys.stderr)
        print("  source_spreadsheet_id: \"1V8QXFC7PaDee0Hc5GRWCjAWVDPkz4YwqULq6_-nl2EI\"", file=sys.stderr)
        return 1
    if not dest_id:
        print("Config has no spreadsheet_id (destination).", file=sys.stderr)
        return 1

    print(f"Copying from source -> destination")
    print(f"  Source: {source_id}")
    print(f"  Dest:   {dest_id}")
    copy_aliases = config.get("copy_sheet_aliases") or {}
    if copy_aliases:
        print(f"  Aliases: {list(copy_aliases.items())}")
    service = _get_sheets_service(credentials_path)
    copy_all_tabs(service, source_id, dest_id, credentials_path, copy_aliases=copy_aliases)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
