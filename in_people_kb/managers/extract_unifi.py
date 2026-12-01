import sys, re, json, pymupdf
from datetime import datetime
pdf, out, url = sys.argv[1], sys.argv[2], sys.argv[3]
d = pymupdf.open(pdf); schemes = []
for i, p in enumerate(d):
    t = p.get_text()
    m = re.match(r'(Unifi [^\n]+? Fund)\s*\n', t)
    if not m or 'Managing \nSince' not in t: continue
    k = t.index('Managing \nSince') + len('Managing \nSince')
    blk = t[k:k+700]; mg = []
    for m2 in re.finditer(r'((?:[^\n]+\n)+?)\s*(\d+) years\s*\n(\d{1,2})(?:st|nd|rd|th) ([A-Za-z]{3}) (\d{4})\s*\n\(([^)]*)\)', blk):
        name = re.sub(r'\s+',' ',m2.group(1)).strip()
        since = datetime.strptime(f'{m2.group(3)} {m2.group(4)} {m2.group(5)}', '%d %b %Y').strftime('%Y-%m-%d')
        mg.append({'name': name, 'since': since, 'role': None})
    schemes.append({'scheme': m.group(1).strip(), 'page': i+1, 'managers': mg})
res = {'house':'unifi','amc':'Unifi Mutual Fund',
 'source':{'kind':'factsheet','url':url,'month':'2026-10','as_on':'2026-10-31','file':pdf},
 'extracted_on':'2026-12-01','blocked_hosts':[],'schemes':schemes,'notes':'','spot_check':{}}
json.dump(res, open(out,'w'), indent=1)
for s in schemes: print(s['page'], s['scheme'], [(m['name'], m['since']) for m in s['managers']])
