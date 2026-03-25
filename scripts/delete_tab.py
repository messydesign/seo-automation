#!/usr/bin/env python3
"""
Delete a sheet tab by title. Usage: python scripts/delete_tab.py "Tab name"
Run from repo root. Uses config.yaml spreadsheet_id and credentials.
"""
import os
import sys
from pathlib import Path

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


def main() -> None:
    if len(sys.argv) < 2:
        print('Usage: python scripts/delete_tab.py "Tab name"')
        sys.exit(1)
    tab_title = sys.argv[1].strip()
    if not tab_title:
        print("Tab title cannot be empty.")
        sys.exit(1)

    config = load_config()
    spreadsheet_id = (config.get("spreadsheet_id") or "").strip()
    if not spreadsheet_id:
        print("No spreadsheet_id in config.")
        sys.exit(1)

    service = _get_sheets_service(
        config.get("credentials_path") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    )
    meta = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets(properties(title,sheetId))",
    ).execute()

    sheet_id = None
    for sheet in meta.get("sheets", []):
        if (sheet.get("properties", {}).get("title") or "").strip() == tab_title:
            sheet_id = sheet.get("properties", {}).get("sheetId")
            break

    if sheet_id is None:
        print(f'Tab "{tab_title}" not found in the spreadsheet.')
        sys.exit(1)

    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [{"deleteSheet": {"sheetId": sheet_id}}]},
    ).execute()
    print(f'Deleted tab "{tab_title}".')


if __name__ == "__main__":
    main()
