#!/usr/bin/env python3
"""
Fetch current Page Authority from Moz for the Page authority tab sites and print them.
Use this to verify what Moz returns "today". January and other past months only exist in
the sheet if the report was run that month; Moz does not provide historical PA.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Same as main.py: load .env from project root so MOZ_API_TOKEN works without manual export
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

import yaml
from pull_moz import pull_moz


def main():
    config_path = os.environ.get("SEO_CONFIG") or Path(__file__).resolve().parent.parent / "config.yaml"
    with open(config_path) as f:
        config = yaml.safe_load(f) or {}
    sheet = config.get("sheet") or {}
    _ = sheet.get("page_authority") or {}
    sites = ["dallasbuilders.com", "dallasbuilders.org"]
    display = {"dallasbuilders.com": "DallasBuilders.com", "dallasbuilders.org": "DallasBuilders.org"}

    from datetime import date
    today = date.today()
    print(f"Page Authority from Moz (as of {today.isoformat()} — current snapshot)\n")

    try:
        data = pull_moz(sites)
    except Exception as e:
        print(f"Error calling Moz API: {e}", file=sys.stderr)
        print("Set MOZ_API_TOKEN or MOZ_ACCESS_ID + MOZ_SECRET_KEY in the environment.", file=sys.stderr)
        return 1

    if not data:
        print("No data returned from Moz.")
        return 0

    for r in data:
        site = r.get("site", "")
        name = display.get(site, site)
        pa = r.get("page_authority")
        print(f"  {name}: Page Authority = {pa}")

    print("\nNote: January (or any past month) scores are only in the sheet if the report was run that month.")
    print("Moz returns current PA only; the app writes it to the row for the report month.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
