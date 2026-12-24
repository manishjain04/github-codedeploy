"""Shriram MF: factsheet PDF sits on cdn.shriramamc.in (blocked), so read scheme pages on www.shriramamc.in.
usage: extract_shriram.py <dir with cached pages>  (fetches any missing page, 2s apart)"""
import re, json, sys, os, time, subprocess
from datetime import datetime
D = sys.argv[1]; B = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
slugs = "aggressive-hybrid-fund balanced-advantage-fund elss-tax-saver-fund flexi-cap-fund goldetffof liquid-fund overnight-fund smaf smmf smurf snifty1detf".split()
def clean(n): return re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s*','',n.strip()).strip()
def dt(s):
    try: return datetime.strptime(s.strip().title(), '%d %b %y').strftime('%Y-%m-%d')
    except Exception: return None
schemes = []
for s in slugs:
    f = f'{D}/{s}.html'
    if not os.path.exists(f):
        time.sleep(2); subprocess.run(['curl','-s','-m','30','-A',UA,'-o',f,f'https://www.shriramamc.in/mutual-funds/{s}'])
    h = open(f).read()
    name = re.sub(r'\s*\|.*$','',re.findall(r'<h1[^>]*>(.*?)</h1>',h)[0]).strip()
    mg = re.findall(r'<h3[^>]*id="manager-name-[^"]*"[^>]*>(.*?)</h3><div[^>]*>Managing this fund since<!-- --> <!-- -->(.*?)</div>',h)
    mgrs = [{'name': clean(a), 'since': dt(b), 'role': None} for a, b in mg]
    if not mgrs:
        t = re.sub(r'<[^>]+>','|',re.sub(r'<script.*?</script>|<style.*?</style>','',h,flags=re.S))
        m = re.search(r'Fund manager\|+((?:Mr|Ms|Mrs|Dr)\.?[^|]+)', t)
        if m: mgrs = [{'name': clean(m.group(1)), 'since': None, 'role': None}]
    schemes.append({'scheme': name, 'page': None, 'url': f'https://www.shriramamc.in/mutual-funds/{s}', 'managers': mgrs})
res = {'house':'shriram','amc':'Shriram Mutual Fund',
 'source':{'kind':'website','url':'https://www.shriramamc.in/mutual-funds/<scheme>','month':'2026-12','as_on':'2026-12-01','file':D},
 'extracted_on':'2026-12-01','blocked_hosts':['cdn.shriramamc.in'],'schemes':schemes,'notes':'','spot_check':{}}
json.dump(res, open(f'{B}/shriram.json','w'), indent=1)
for s in schemes: print(s['scheme'], [(m['name'],m['since']) for m in s['managers']])
