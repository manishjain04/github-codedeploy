"""JioBlackRock: factsheet files sit on blocked CDN hosts, so read scheme pages on www.jioblackrockamc.com.
usage: extract_jio-blackrock.py <dir containing f.html (the /funds page) and sp/<slug>.html scheme pages>"""
import re, json, sys, os
from datetime import datetime
D = sys.argv[1]; B = os.path.dirname(os.path.abspath(__file__))
fl = open(f'{D}/f.html').read().replace('\\"','"')
links = re.findall(r'href="/funds/(jioblackrock-[a-z0-9-]+)">([^<]+)<', fl)
seen = {}; [seen.setdefault(s, re.sub(r'\s+',' ',n).strip()) for s, n in links]
def dt(s):
    s = re.sub(r'(\d)(st|nd|rd|th)\b', r'\1', s.replace('\xa0',' ').replace(',',' ')); s = re.sub(r'\s+',' ',s).strip()
    for f in ('%d %b %Y','%d %B %Y','%b %d %Y','%B %d %Y'):
        try: return datetime.strptime(s, f).strftime('%Y-%m-%d')
        except Exception: pass
schemes = []; alt = {}
for slug, name in seen.items():
    h = open(f'{D}/sp/{slug}.html').read().replace('\\"','"').replace('\xa0',' ')
    mg = re.findall(r'<div class="text-grey100 text-sm font-bold">([^<]*)</div><div class="text-xs font-medium text-slate-500">([^<]*)</div>', h)
    mg = [(re.sub(r'\s+',' ',a).strip(), b.strip()) for a, b in mg]
    since = {}
    first = lambda n: n.split()[0]
    for m in re.finditer(r'(?:The scheme is currently managed by )?([A-Z][A-Za-z ,]+?)(?: are| is)? (?:managing this fund from|since) ?([0-9A-Za-z ,]+?\d{4})\.', h):
        pass
    # sentence forms seen: "currently managed by A, B and C since D." / "A, B are managing this fund from D. X is managing this fund from D2."
    sents = set(re.findall(r'(?:currently managed by [^"\\.]+? since [0-9A-Za-z ]+?\d{4}|[A-Z][^"\\.]*? (?:are|is) managing this fund from [A-Za-z0-9 ,]+?\d{4})', h))
    for s in sents:
        m = re.match(r'(?:currently managed by )?(.+?)(?: are| is)? (?:since|managing this fund from) (.+)$', s.replace('currently managed by ','',1) if s.startswith('currently') else s)
        # simpler: split names / date
        if s.startswith('currently managed by '):
            names, d = re.match(r'currently managed by (.+?) since (.+)$', s).groups()
        else:
            names, d = re.match(r'(.+?) (?:are|is) managing this fund from (.+)$', s).groups()
        d = dt(d)
        for n in re.split(r',\s*| and ', names):
            n = n.strip()
            for disp, _ in mg:
                if n and (first(n) == first(disp)) and (n.split()[-1][0] == disp.split()[-1][0]): since[disp] = d
    h1 = re.findall(r'<h1[^>]*>(.*?)</h1>', h)
    label = name
    name = re.sub(r'\s*-\s*Direct Growth$','', h1[0].strip() if h1 else name)
    if label != name and label != name + ' - Direct Growth': alt[name] = label
    schemes.append({'scheme': name, 'page': None, 'url': f'https://www.jioblackrockamc.com/funds/{slug}',
                    'managers': [{'name': a, 'since': since.get(a), 'role': None} for a, b in mg]})
res = {'house':'jio-blackrock','amc':'Jio BlackRock Mutual Fund',
 'source':{'kind':'website','url':'https://www.jioblackrockamc.com/funds/<scheme>','month':'2026-12','as_on':'2026-12-01','file':D},
 'extracted_on':'2026-12-01','blocked_hosts':['cdnstorage-ddh3hqhvg3gyedd9.a02.azurefd.net','jioinvest.cdn.jio.com'],
 'schemes':schemes,'notes':'','spot_check':{}}
res['alt_labels_on_funds_list'] = alt
json.dump(res, open(f'{B}/jio-blackrock.json','w'), indent=1)
for s in schemes: print(s['scheme'], [(m['name'], m['since']) for m in s['managers']])
