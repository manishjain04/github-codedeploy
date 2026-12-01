#!/usr/bin/env python3
"""Bandhan: resolve latest all-scheme factsheet URL from the allowed host.
Parsing step is NOT implemented: the PDF sits on storage.googleapis.com, which was not authorised.
Usage: extract_bandhan.py            -> prints latest factsheet label + URL
"""
import json, subprocess
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
out = subprocess.run(["curl", "-s", "-m", "60", "-A", UA, "-H", "Content-Type: application/json",
    "-H", "Origin: https://bandhanmutual.com", "-d", '{"type":"FACTSHEET"}',
    "https://bandhanmutual.com/investor/v1/dashboard/cms-call"], capture_output=True, text=True).stdout
for post in json.loads(out)["data"]:
    if post["sub_category"] == "Factsheet – All Scheme":
        for f in post["acf_fields"]["disclosure_files"]:
            link = f["document_link"]
            print(post["acf_fields"]["financial_year"], f["document_name"], link["url"] if isinstance(link, dict) else link)
