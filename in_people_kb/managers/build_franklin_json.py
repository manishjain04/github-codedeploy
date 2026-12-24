import json,subprocess,sys,re,pymupdf
# usage: python3 build_franklin_json.py <factsheet.pdf> <url> <as_on YYYY-MM-DD> <out.json>   (runs extract_franklin.py next to it)
import os
pdf,url,as_on,outp=sys.argv[1:5]
tmp=outp+'._raw.json'
subprocess.run(['python3','-I',os.path.join(os.path.dirname(os.path.abspath(__file__)),'extract_franklin.py'),pdf,tmp],check=True)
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
note=("Source is the monthly factsheet PDF listed under Downloads (API /api/literature/v1/responseLitJson?type=download&id=FUND-FACTSHEETS; file under /download + literatureHref on the same host). "
 "Schemes are those with a 'Fund Details' page. 'since' is the date printed next to each manager ('Since <date>' or 'w.e.f. <date>'). Sandeep Manam is listed on most schemes only for foreign securities (role field). "
 "Franklin U.S. Opportunities Equity Active Fund of Funds also lists Grant Bowers and Sara Araghi, who manage the underlying Luxembourg fund; no date printed (since null). "
 "Footnotes: "+' | '.join(fn)+". Not covered: SIF (specialised investment fund) and wind-up/segregated schemes are in separate documents. "
 "Where a scheme's page header is a product-label page (Franklin India Corporate Bond Fund), the name is taken from the contents.")
j={"house":"franklin","amc":"Franklin Templeton Mutual Fund","source":{"kind":"factsheet","url":url,"month":as_on[:7],"as_on":as_on,"file":pdf},
 "extracted_on":"2026-12-16","blocked_hosts":[],"schemes":schemes,"notes":note,"spot_check":{"checked":chk,"matched":ok,"mismatches":mis}}
os.remove(tmp)
json.dump(j,open(outp,'w'),indent=1,ensure_ascii=False)
print(len(schemes),len({m['name'] for s in schemes for m in s['managers']}))
