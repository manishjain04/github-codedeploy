#!/usr/bin/env python3 -I
"""360 ONE MF: NOT extractable from the allowed host. Prints the latest factsheet URLs from the downloads page payload.
Usage: extract_360-one.py <downloads.html saved from https://www.360.one/asset/mutual-funds/downloads/>"""
import re, sys
t = open(sys.argv[1], errors='ignore').read().replace('\\"', '"')
print(sorted(set(re.findall(r'https://x-docket\.360\.one/360_ONE_MF_[A-Za-z]+_2026_[A-Za-z0-9_]+\.pdf', t)))[-6:])
print('Factsheets sit on x-docket.360.one (proxy-blocked); no per-scheme manager data on www.360.one.')
