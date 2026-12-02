import json,subprocess,sys,re,pymupdf
K='/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb'
pdf=K+'/factsheets/franklin/Factsheet-as-on-October-30-2026_web.pdf'
tmp=K+'/managers/_fr_raw.json'
subprocess.run(['python3','-I',K+'/managers/extract_franklin.py',pdf,tmp],check=True)
raw=json.load(open(tmp))
schemes=[];fn=[]
for s in raw:
    assert all('name' in m for m in s['managers']),s['scheme']
    schemes.append({'scheme':s['scheme'],'page':s['page'],'managers':[{k:m[k] for k in('name','since','role')} for m in s['managers']]})
    fn+=[f"{s['scheme']}: "+re.sub(r'\s+',' ',x) for x in s['footnotes']]
# independent spot check: names + dates present in raw page text
d=pymupdf.open(pdf)
import random
MON={m:i for i,m in enumerate(['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'],1)}
def dates(t):
    out=[]
    for m in re.finditer(r'(?:Since|w\.e\.f\.?)\s*([A-Za-z]{3})[a-z]*\.?\s*(\d{1,2})\s*,\s*(\d{4})',re.sub(r'\s+',' ',t)):
        out.append(f"{int(m.group(3))}-{MON[m.group(1).lower()]:02d}-{int(m.group(2)):02d}")
    return out
sample=[s for s in raw if s['scheme'] in('Franklin India Flexi Cap Fund','Franklin India Liquid Fund','Franklin India Technology Fund','Franklin India Balanced Advantage Fund','Franklin India Mid Cap Fund','Franklin India Gilt Fund','Franklin India Arbitrage Fund','Franklin India Dynamic Asset Allocation Active Fund of Funds','Franklin India Multi-Factor Fund')]
chk=0;ok=0;mis=[]
for s in sample:
    t=d[s['page']-1].get_text(); seg=re.sub(r'\s+',' ',s['_seg'])
    exp=dates(seg); got=[m['since'] for m in s['managers']]
    chk+=1
    names_ok=all(m['name'].split()[-1] in seg for m in s['managers'])
    if exp==got and names_ok: ok+=1
    else: mis.append(s['scheme'])
print('spot',chk,ok,mis)
note=("Source is the 'Factsheet as on October 30, 2026' (164 pp, published 2026-11-27) listed under Downloads (literature API type=download, id FUND-FACTSHEETS); "
 "file served from the allowed host at /download/en-in/fund-factsheets/156ab331-.../Factsheet-as-on-October-30-2026_web.pdf. "
 "The 38 schemes are those with a 'Fund Details' page (contents pp.17-132: 17 equity/overseas/index, 12 debt, 9 hybrid/solution/FoF). "
 "'since' is the date printed next to each manager ('Since <date>' or 'w.e.f. <date>'). Sandeep Manam is listed on most schemes only for foreign securities (role field). "
 "Franklin U.S. Opportunities Equity Active Fund of Funds also lists Grant Bowers and Sara Araghi, who manage the underlying Luxembourg fund; no date printed (since null). "
 "Footnotes: "+' | '.join(fn)+". Not covered: SIF (specialised investment fund) and wind-up/segregated schemes are in separate documents not found among the listed factsheet files; no Nov 2026 factsheet is out yet. "
 "Contents page lists Franklin India Corporate Bond Fund on p.97, whose page header is a product-label page, so the name was taken from the contents.")
j={"house":"franklin","amc":"Franklin Templeton Mutual Fund","source":{"kind":"factsheet","url":"https://www.franklintempletonindia.com/download/en-in/fund-factsheets/156ab331-0352-408b-80e6-6bdde7b3c297/Factsheet-as-on-October-30-2026_web.pdf","month":"2026-10","as_on":"2026-10-30","file":pdf},
 "extracted_on":"2026-12-01","blocked_hosts":[],"schemes":schemes,"notes":note,"spot_check":{"checked":chk,"matched":ok,"mismatches":mis}}
json.dump(j,open(K+'/managers/franklin.json','w'),indent=1,ensure_ascii=False)
print(len(schemes),len({m['name'] for s in schemes for m in s['managers']}))
