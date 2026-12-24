#!/usr/bin/env python3
"""Nippon India MF: scheme -> fund managers from the monthly 'Fundamentals' factsheet PDF.
Run: python3 -I extract_nippon.py [path/to/Nippon-FS-<Month>-<Year>.pdf]   (file name month = publication month; data is as on previous month-end)
Primary = per-scheme 'Fund Manager Details' block (names / 'Managing Since: A / B'); cross-check = 'Fund Management Team' table (pages ~322-323)."""
import re, sys, json, warnings
warnings.filterwarnings("ignore")
import fitz
BASE='/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb/'   # set to the run's WORK folder
PDF=sys.argv[1] if len(sys.argv)>1 else BASE+'factsheets/nippon/FS-November-2026.pdf'
MON={m:i+1 for i,m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
def sp(s): return re.sub(r'\s+',' ',s).strip()
def ym(s):
    s=re.sub(r'(?i)^w\.?e\.?f\.?\s*','',sp(s))
    s=re.sub(r'^([A-Za-z]+) \d{1,2}, ?(\d{4})$',r'\1 \2',s)
    m=re.match(r'([A-Za-z]{3})[a-z]*[ -]+(?:(\d{4})|(\d{2}))$',sp(s))
    if not m: return None
    y=m.group(2) or '20'+m.group(3); return '%s-%02d'%(y,MON[m.group(1).lower()])
d=fitz.open(PDF); P={i+1:p.get_text() for i,p in enumerate(d)}
log=[]; schemes=[]
# index (pages 2-3): fund name -> page
idx={}; buf=[]
for pn in (2,3):
    for l in P[pn].split('\n'):
        l=l.strip()
        if re.fullmatch(r'\d{1,3}',l) and buf:
            idx[int(l)]=sp(' '.join(buf[-3:])) ; buf=[]
        else: buf.append(l)
def idxname(pn):
    v=idx.get(pn)
    return v
for pn,t in P.items():
    if not t.startswith('Absolute Returns\n'): continue
    m=re.match(r'Absolute Returns\n(.*?)Type of Scheme',t,re.S)
    if not m: continue
    name=sp(m.group(1))
    name=re.sub(r'^Since the fund has not completed a fiscal year, the performance has not been given\s*','',name)
    if not name:
        name=idxname(pn) or ''
        name=re.sub(r'^.*?(Nippon India)','\\1',name)
        log.append('p%d scheme name missing on page; taken from index: %s'%(pn,name))
    b=re.search(r'Fund Manager Details\s*\n(.*?)(?:Minimum Investment|Load Structure|Expense Ratio)',t,re.S)
    if not b: log.append('NO manager block p%d %s'%(pn,name)); continue
    blk=b.group(1)
    nm=re.search(r'Name of Fund Managers\s*\n(.*?)Total Experience',blk,re.S)
    ms=re.search(r'Managing Since:\s*(.*)$',blk,re.S)
    if not nm or not ms: log.append('unparsed block p%d %s %r'%(pn,name,blk)); continue
    names=[sp(x) for x in re.split(r'(?:^|\n)\s*•',nm.group(1)) if sp(x)]
    sinces=[sp(x) for x in sp(ms.group(1)).split('/')]
    mg=[]; gone=set()
    for n in names:
        role=None
        # mid-month changes are printed as 'Name till <date>' / 'Name w.e.f <date>'
        till=re.search(r'(?i)\s+till\s+.*$',n)
        if till: gone.add(len(mg)); n=n[:till.start()]
        n=re.sub(r'(?i)\s+w\.?e\.?f\b.*$','',n)
        r=re.search(r'\(([^()]*)\)\s*$',n)
        if r: role=sp(r.group(1)); n=sp(n[:r.start()])
        n=re.sub(r'^(Mr|Mrs|Ms|Dr)\.?\s+','',n)
        mg.append([n,role])
    if len(mg)!=len(sinces): log.append('COUNT MISMATCH p%d %s names=%s since=%s'%(pn,name,names,sinces))
    for i,x in enumerate(mg):
        v=sinces[i] if i<len(sinces) else ''
        if re.search(r'(?i)\btill\b',v): gone.add(i)
        x.append(ym(re.split(r'(?i)\s+till\b',v)[0]) if v else None)
    for i in sorted(gone): log.append('p%d %s: %s no longer manages (printed "till" a date up to the data date); left out'%(pn,name,mg[i][0]))
    mg=[x for i,x in enumerate(mg) if i not in gone]
    for x in mg:
        if x[0]=='Kinjal Desai' and not x[1]: x[1]='Dedicated fund manager for overseas investments'
    schemes.append({'scheme':name,'page':pn,'managers':[{'name':n,'since':s,'role':r} for n,r,s in mg]})
# cross-check with Fund Management Team table
tab={}
cur=None
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
txt=''
for pn in range(300,len(P)+1):
    if 'FUND MANAGER’S / EXPERIENCE' in P.get(pn,''): txt+=P[pn]+P.get(pn+1,''); break
lines=[l for l in txt.split('\n')]
buf=''
for l in lines:
    l=l.strip()
    mm=re.match(r'^(?:Mr|Mrs|Ms|Dr)\.?\s+(.*?)\s*\((\d+) Years?\)$',l)
    if mm: cur=mm.group(1); tab.setdefault(cur,[]); buf=''; continue
    if cur is None or l.startswith('Fund Manager (Industry') or l in ('Managing the','Fund Since','December 2026','Fundamentals') or re.fullmatch(r'\d+',l): continue
    dm=re.search(r'(?:^|\s)((?:[A-Z][a-z]{2}[ -]\d{2,4}))$',l)
    if dm and re.fullmatch(r'[A-Z][a-z]{2}[ -]\d{2,4}',l):
        tab[cur].append((sp(buf),ym(l))); buf=''
    else: buf+=' '+l
xmis=[]
mine={}
for s in schemes:
    for m in s['managers']: mine[(norm(s['scheme']),norm(m['name']))]=m['since']
tabset={}
for mgr,items in tab.items():
    for sc,since in items:
        sc=re.sub(r'\(Existing Number of Segregated Portfolios - \d\)','',sc)
        tabset[(norm(sc),norm(re.sub(r'^(Mr|Mrs|Ms|Dr)\.?\s+','',mgr)))]=since
def short(k): return k
tot=0;ok=0;bad=[]
for (sc,mg),since in tabset.items():
    cand=[k for k in mine if k[1]==mg and (k[0]==sc or k[0].startswith(sc) or sc.startswith(k[0]))]
    tot+=1
    if not cand: bad.append(('NOT-IN-PAGES',sc,mg,since)); continue
    if mine[cand[0]]==since: ok+=1
    else: bad.append(('SINCE-DIFF',sc,mg,since,mine[cand[0]]))
doc={"schemes":schemes,"log":log,"xcheck":{"table_rows":tot,"agree":ok,"disagree":bad}}
json.dump(doc,open(BASE+'managers/_nippon_raw.json','w'),indent=1,ensure_ascii=False)
print(len(schemes),'schemes; log',len(log),'; xcheck',ok,'/',tot)
for l in log: print(' -',l)
for b in bad: print(' x',b)
notes=("Nippon-FS-December-2026.pdf ('Fundamentals December 2026') carries data as on November 30, 2026. "
 "Names/dates read from each scheme page 'Fund Manager Details' (Name of Fund Managers / Managing Since, month-level). Role strings are as printed in brackets after the name. "
 "Kinjal Desai is listed in the Fund Management Team table as 'Dedicated Fund Manager for Overseas Investments', so that role is attached wherever she appears. "
 "Vikram Dhawan is printed 'till November 27, 2026' on Multi Asset Allocation, ETF Gold BeES, Silver ETF and Multi - Asset Omni FoF and is left out; Saif Mukadam is printed 'w.e.f November 27, 2026' there (two Managing Since fields say November 20; month is the same). "
 "Cross-check against the 'Fund Management Team' table: %d of %d table rows agree with a scheme page; the rest use older scheme names or schemes without a factsheet page (one differs: Shirish Guthe on Multi - Asset Omni FoF, table Mar 2026, page Feb 2026; page kept)."%(ok,tot))
spot={}
out={"house":"nippon","amc":"Nippon India Mutual Fund",
 "source":{"kind":"factsheet","url":"https://mf.nipponindiaim.com/InvestorServices/FactSheetsDocuments/Nippon-FS-December-2026.pdf","month":"2026-12","as_on":"2026-11-30","file":PDF},
 "extracted_on":"2026-12-25","blocked_hosts":[],"schemes":schemes,"notes":notes,"spot_check":spot}
json.dump(out,open(BASE+'managers/nippon.json','w'),indent=1,ensure_ascii=False)
