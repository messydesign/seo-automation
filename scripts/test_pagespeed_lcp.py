#!/usr/bin/env python3
"""
Test script: fetch PageSpeed for one URL and print LCP + audit keys.
Run from project root: python scripts/test_pagespeed_lcp.py
Set PAGESPEED_API_KEY in .env if you hit rate limits.
"""
import json
import os
import sys

# Load .env if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests

from pull_pagespeed import _extract_lcp, PAGESPEED_URL, _get_pagespeed_params

def main():
    url = "https://dallasbuilders.com"
    params = {**_get_pagespeed_params(), "url": url, "strategy": "desktop"}
    print(f"Fetching PageSpeed (desktop) for {url} ...")
    try:
        r = requests.get(PAGESPEED_URL, params=params, timeout=90)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"Request failed: {e}")
        if "429" in str(e):
            print("\n429 = rate limit. Add a PageSpeed API key to get your own quota:")
            print("  1. Go to https://console.cloud.google.com/apis/credentials")
            print("  2. Create credentials → API key")
            print("  3. Enable 'PageSpeed Insights API' (https://console.cloud.google.com/apis/library/pagespeedonline.googleapis.com)")
            print("  4. In .env add:  PAGESPEED_API_KEY=your_key_here")
        return 1
    lh = data.get("lighthouseResult") or {}
    audits = lh.get("audits") or {}
    lcp = _extract_lcp(data)
    print(f"LCP (extracted): {lcp}s" if lcp is not None else "LCP (extracted): None")
    lcp_audit = audits.get("largest-contentful-paint")
    if lcp_audit:
        print("largest-contentful-paint audit:", json.dumps({
            "numericValue": lcp_audit.get("numericValue"),
            "displayValue": lcp_audit.get("displayValue"),
            "id": lcp_audit.get("id"),
        }, indent=2))
    else:
        keys = [k for k in audits if "contentful" in k.lower() or "lcp" in k.lower()]
        print("No 'largest-contentful-paint' audit. Keys containing 'contentful' or 'lcp':", keys or "none")
    return 0

if __name__ == "__main__":
    sys.exit(main())
