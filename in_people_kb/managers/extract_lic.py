import pymupdf, re, json, sys
PDF=sys.argv[1]; OUT=sys.argv[2]
d=pymupdf.open(PDF)
# index (pages 3-4): scheme -> page
idx={}
for p in range(2,5):
    t=d[p].get_text()
    lines=[l.strip() for l in t.split('\n') if l.strip()]
    for i,l in enumerate(lines):
        m=re.match(r'^(?:\d+\.\s*)?(LIC MF .*?)\s*\.{3,}',l)
        if m and i+1<len(lines) and lines[i+1].isdigit(): idx[m.group(1).strip()]=int(lines[i+1])
MON={'jan':1,'feb':2,'mar':3,'apr':4,'may':5,'jun':6,'jul':7,'aug':8,'sep':9,'oct':10,'nov':11,'dec':12}
DATE=re.compile(r'^([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})$')
def pd(s):
    m=DATE.match(s.strip()); 
    return f"{int(m.group(3)):04d}-{MON[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
def nm(s):
    s=re.sub(r'\s+',' ',s).strip()
    return ' '.join(w[:1].upper()+w[1:] for w in s.split(' '))
# find summary page
sp=next(i for i in range(len(d)) if 'Fund Manager Details' in d[i].get_text() and 'Managing Since' in d[i].get_text())
text=d[sp].get_text()
lines=[l.strip() for l in text.split('\n') if l.strip()]
section=None; hdr=[]; schemes=[]; cur=None
HEAD={'Equity Funds','Hybrid Funds','Debt Funds','Solution Oriented Funds','ETF, Index & Other Funds'}
for l in lines:
    if l in HEAD: section=l; hdr=[]; cur=None; continue
    if l.startswith('LIC MF') or l.startswith('LIC '):
        cur={'scheme':l,'raw':[],'section':section}; continue
    if cur is None:
        if section and l in('Equity','Debt','Commodity','Equity/Arbitrage'): hdr.append(l)
        continue
    if l.startswith('¢'):
        schemes.append(cur); cur=None; continue
    if l.startswith('Total'): cur=None; continue
    cur['raw'].append(l)
def norm(x): return re.sub(r'[^a-z0-9]','',x.lower())
idxn={norm(k):v for k,v in idx.items()}
idxn[norm('LIC MF Gold Exchange Traded Fund')]=idx.get('LIC MF Gold ETF')
out=[]
for s in schemes:
    names=[x for x in s['raw'] if not DATE.match(x)]
    dates=[pd(x) for x in s['raw'] if DATE.match(x)]
    assert len(names)==len(dates),(s)
    out.append({'scheme':s['scheme'],'page':idxn.get(norm(s['scheme'])),'section':s['section'],'managers':[{'name':nm(n),'since':dt,'role':None} for n,dt in zip(names,dates)]})

# scheme-page manager blocks (names, roles, dates) -> primary source; summary table is cross-check
BR=re.compile(r'(?:Mr\.|Ms\.|Mrs\.)?\s*([A-Z][A-Za-z\.]*(?: [A-Za-z\.]+)*?)\s*(?:\(([^)]*)\))?\s*(\d+\+?\s*years)\s+([A-Za-z]+\s+\d{1,2},\s*\d{4})')
for o in out:
    t=d[o['page']-1].get_text(); i=t.index('Fund Manager Details'); j=t.index('Minimum Investment',i)
    blk=re.sub(r'\s+',' ',t[i:j]); blk=blk.split('Since',1)[1]
    pm=[]
    for m in BR.finditer(blk):
        nmx=re.sub(r'^(Mr|Ms|Mrs)\.?\s*','',m.group(1).strip())
        pm.append({'name':nm(nmx),'since':pd(re.sub(r'\s+',' ',m.group(4)).replace(' ,',',')),'role':(re.sub(r'\s+',' ',m.group(2)).strip() if m.group(2) else None)})
    sm={(m['name'].lower(),m['since']) for m in o['managers']}
    if {(m['name'].lower(),m['since']) for m in pm}!=sm: print('MISMATCH',o['scheme'],pm,o['managers'])
    o['page_managers']=pm
json.dump(out,open(OUT,'w'),indent=1)
print(len(out),'schemes; index has',len(idx),'; missing from summary:',[k for k in idx if k not in {o['scheme'] for o in out}])

# final file (scheme-page block is primary; summary table cross-check)
import os
fin=[{'scheme':o['scheme'],'page':o['page'],'managers':o['page_managers']} for o in out]
res={"house":"lic","amc":"LIC Mutual Fund","source":{"kind":"factsheet","url":"https://www.licmf.com/assets/downloads/monthly_fact_sheet/2026-2027/11/lic-mf-factsheet-31st-october-2026-294800677.pdf","month":"2026-10","as_on":"2026-10-30","file":os.path.abspath(PDF)},
 "extracted_on":"2026-12-01","blocked_hosts":[],"schemes":fin,"notes":"","spot_check":{}}
json.dump(res,open(OUT.replace('_raw',''),'w'),indent=1)
