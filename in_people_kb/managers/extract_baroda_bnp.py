# usage: python3 -I -W ignore extract_baroda_bnp.py <factsheet.pdf> <out.json>
import pymupdf, re, json, sys, os
PDF,OUT=sys.argv[1],sys.argv[2]
d=pymupdf.open(PDF)
MON={m:i+1 for i,m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
def long_date(s):
    m=re.match(r'^([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})$',s.strip()); return f"{int(m.group(3)):04d}-{MON[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
def short_date(s):
    m=re.match(r'^(\d{1,2})-([A-Za-z]{3})-(\d{2})$',s.strip()); return f"20{m.group(3)}-{MON[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
def key(n):
    n=re.split(r'\(?erstwhile',n,flags=re.I)[0]; k=re.sub(r'[^a-z0-9]','',n.lower()); return k.rstrip('s')
# --- summary pages (primary): 'Fund Managers & Managing Since Details'
sp=[i for i in range(len(d)) if i>20 and 'Fund Managers & Managing Since Details' in d[i].get_text()]
schemes=[]; cur=None; namebuf=[]; pend=None
MGR=re.compile(r'^(?:Mr|Ms|Mrs)\.\s*(.+?)(?:\s*\(([^)]*)\))?\s*(\*+)?$')
DT=re.compile(r'^[A-Za-z]+\s+\d{1,2},\s*\d{4}$')
SKIP=('Past Performance','Fund Facts','Fund Managers &','(as on','The list of','of Schemes page','Scheme Name','Fund Managers','Managing Fund Since','**')
SEC={'Equity Schemes','Fund of Fund Scheme','Hybrid Schemes','Solution Oriented Fund','Debt Schemes','Other Schemes'}
for p in sp:
    for l in [x.strip() for x in d[p].get_text().split('\n') if x.strip()]:
        if l.isdigit() or l in SEC or l.startswith(SKIP): continue
        if pend is not None:
            assert DT.match(l),(l,pend); cur['managers'].append({'name':pend[0],'since':long_date(l),'role':pend[1],'_star':pend[2]}); pend=None; continue
        m=MGR.match(l)
        if m:
            if cur is None or namebuf:
                if namebuf: cur={'scheme':' '.join(namebuf).replace('( ','(').strip(),'page':None,'managers':[]}; schemes.append(cur); namebuf=[]
            pend=(re.sub(r'\s+',' ',m.group(1)).strip(),m.group(2),bool(m.group(3))); continue
        # scheme-name line
        if cur is not None and cur['managers'] and not namebuf: pass
        namebuf.append(l)
        # name lines only start after a manager date; reset cur marker
        if cur is not None and cur['managers']: cur=None
# --- scheme pages (cross-check + page numbers)
BLK=re.compile(r'(?:Mr|Ms|Mrs)\.\s*([A-Za-z\. ]+?)\s*(\*+)?\s*[\d\.]+\s*[Yy]ears?\s*(\d{1,2}-[A-Za-z]{3}-\d{2})')
pages={}
for i in range(7,108):
    t=d[i].get_text()
    if 'Fund Manager And Experience' not in t: continue
    title=next((x.strip() for x in t.split('\n') if x.strip().startswith('Baroda BNP Paribas')),None)
    j=t.index('Fund Manager And Experience'); blk=re.sub(r'\s+',' ',t[j:j+900])
    for stop in ('Market Capitalization','Scheme Riskometer','Load Structure','Major Risk','Fund Performance'):
        k=blk.find(stop,30)
        if k>0: blk=blk[:k]
    ms=[(re.sub(r'\s+',' ',m.group(1)).strip(),short_date(m.group(3))) for m in BLK.finditer(blk)]
    pages[i+1]=(title,ms)
# page for each scheme: scheme-page title may be missing on pages whose title line isn't first -> use index text
idx={}
t2=d[1].get_text(); L=[x.strip() for x in t2.split('\n') if x.strip()]
for a,b in zip(L,L[1:]):
    if a.startswith('Baroda BNP Paribas') and b.isdigit(): idx[key(a)]=int(b)
    elif a.startswith(('Baroda BNP Paribas','(Erstwhile')) is False and False: pass
# multi-line index names (Erstwhile) handled via prefix key
def pg(name):
    k=key(name)
    if k in idx: return idx[k]
    c=[v for kk,v in idx.items() if kk.startswith(k) or k.startswith(kk)]
    return c[0] if len(c)==1 else None
mism=[]; unmatched=[]
for s in schemes:
    for m in s['managers']: m.pop('_star',None)
    s['page']=pg(s['scheme'])
    if s['page'] in pages:
        a={(n.lower(),dt) for n,dt in pages[s['page']][1]}
        b={(m['name'].lower(),m['since']) for m in s['managers']}
        if a!=b: mism.append((s['scheme'],sorted(a-b),sorted(b-a)))
    else: unmatched.append(s['scheme'])
res={"house":"baroda-bnp","amc":"Baroda BNP Paribas Mutual Fund","source":{"kind":"factsheet","url":"https://www.barodabnpparibasmf.in/assets/download_documents/Factsheet-October_2026_20826.pdf","month":"2026-10","as_on":"2026-10-31","file":os.path.abspath(PDF)},
 "extracted_on":"2026-12-01","blocked_hosts":[],"schemes":schemes,"notes":"","spot_check":{}}
json.dump(res,open(OUT,'w'),indent=1)
print(len(schemes),'schemes; index',len(idx),'; unmatched pages',unmatched); print('MISMATCH',json.dumps(mism,indent=1))
