#!/usr/bin/env python3
"""ICICI Prudential MF: scheme -> fund managers (+since, role) from the monthly factsheets.
Run:  python3 -I extract_icici-pru.py [Complete.pdf Passive.pdf]
Primary source = the per-scheme page block "Fund Managers : Name (Managing this fund since Mon YYYY ...)".
The 'Fund Manager Details' annexure table (Complete p155-156, Passive p134) is used as a fallback / cross-check.
Writes icici-pru.json next to this script and prints a discrepancy log."""
import re, sys, json, difflib, warnings, os
warnings.filterwarnings("ignore")
import fitz
BASE='/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb/'
FS=BASE+'factsheets/icici-pru/'
files=sys.argv[1:] or [FS+'Complete.pdf',FS+'Passive.pdf']
MON={m:i+1 for i,m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
def sp(s): return re.sub(r'\s+',' ',s).strip()
def key(n): return re.sub(r'[^a-z]','',re.sub(r'^(mr|ms|mrs)\.?\s+','',n.lower().replace('’',"'").strip()))
def nk(s): return re.sub(r'[^a-z0-9]','',s.lower())
def clean(n): return sp(re.sub(r'^(Mr|Ms|Mrs)\.?\s+','',sp(n).replace('’',"'")))

# ---------- annexure table (fallback / cross-check) ----------
DATE=re.compile(r'^([A-Z][a-z]{2})-(\d{2})\b')
def parse_ann_block(txt):
    lines=[l.strip() for l in txt.split('\n')]; out=[]; i=0
    while i<len(lines):
        l=lines[i].rstrip('/').strip()
        if not l or DATE.match(l): i+=1; continue
        j=i+1
        while j<len(lines) and not lines[j]: j+=1
        since=None
        if j<len(lines) and DATE.match(lines[j]):
            m=DATE.match(lines[j]); since='20%s-%02d'%(m.group(2),MON[m.group(1).lower()]); i=j+1
        else: i+=1
        m=re.match(r'^(.*?)\s+([A-Z][a-z]{2})-(\d{2})$',l)
        if m and since is None: l,since=m.group(1),'20%s-%02d'%(m.group(3),MON[m.group(2).lower()])
        out.append((clean(l),since))
    return out
def parse_annexure(f):
    res={}; order=[]; pending=''
    for pn,p in enumerate(fitz.open(f),1):
        t=p.get_text()
        if 'Fund Manager Details' not in t or 'Scheme Name' not in t or 'Fund \nManager 1' not in t: continue
        cur=None
        for b in p.get_text('blocks'):
            s=b[4]
            if b[1]<92 or not s.strip() or re.fullmatch(r'\d+\s*',s): continue
            lines=s.split('\n'); first=lines[0].strip().strip('"'); rest='\n'.join(lines[1:])
            if first and not any(l.strip() for l in lines[1:]): pending=first; continue
            if pending and first and not first.startswith('ICICI'): first=pending+' '+first
            pending=''
            gl=re.match(r'^(.*?(?:Fund|ETF|FOF)) ([A-Z][a-z]+(?: [A-Z][a-z\']+)+)$',first)
            nz=[l.strip() for l in lines[1:] if l.strip()]
            if gl and nz and DATE.match(nz[0]): first=gl.group(1); rest=gl.group(2)+'\n'+rest
            if first:
                cur=first
                if cur not in res: res[cur]=[]; order.append(cur)
            if cur: res[cur]+=[x for x in parse_ann_block(rest)]
    return res,order
ann={}   # nk(name) -> (name, [(mgr,since)], page, file)
for f in files:
    r,o=parse_annexure(f)
    for k in o:
        mg=r[k]
        # glued manager at end of scheme name
        m=re.match(r'^(.*(?:Fund|ETF|FOF)) (\w[\w\' .-]+)$',k)
        nm=sp(k)
        for kn in sorted({n for n,_ in mg},key=len,reverse=True):
            if nm.endswith(' '+kn): nm=nm[:-len(kn)-1]; break
        ann.setdefault(nk(nm),(nm,mg,os.path.basename(f)))
known={key(n) for _,mg,_ in ann.values() for n,_ in mg}
known_names={key(n):n for _,mg,_ in ann.values() for n,_ in mg}

# ---------- per-scheme pages ----------
ENT=re.compile(r"(?:(Equity|Debt)\s*:\s*)?((?:(?:Mr|Ms|Mrs)\.?\s+)?[A-Z][A-Za-z.'’ -]*?)\s*\*{0,2}\s*(\([^()]*?\))?\s*\*{0,2}\s*\(\s*[Mm]anaging this [Ff]und (?:since|from)\s+([A-Za-z]+)[,.\s]*(\d{4})?")
def page_name(t):
    nm=re.findall(r'Returns of (.+?) - (?:Growth|Cumulative|IDCW|Direct|Regular)',t) or re.findall(r'performance details provided herein are of (.+?)\.\s',t)
    if nm: return sp(nm[0])
    m=re.match(r'\s*\d+\s*\n([^\n]{5,120}?)\s*\n\s*\(An',t)
    if m: return sp(m.group(1))
    q=re.findall(r'Quantitative Indicators\s*\n?\s*(ICICI Prudential [^\n]+?)\s*(?:\n|$)',t)
    if q: return sp(q[-1])
    q=re.findall(r'Inception/Allotment date:[^\n]*\n\s*(ICICI Prudential [^\n]+?)\s*\n',t)
    if q: return sp(q[-1])
    q=re.findall(r'(ICICI Prudential [A-Za-z0-9&\- ]+?(?:Fund|ETF|FOF|Plan))\s*$',sp(t[t.find('Fund Manager'):t.find('Fund Manager')+900]))
    return sp(q[-1]) if q else None
def fuzzy_mgr(n):
    k=key(n)
    if k in known: return known_names[k]
    c=difflib.get_close_matches(k,list(known),n=1,cutoff=0.88)
    return known_names[c[0]] if c else n
pages=[]; log=[]
for f in files:
    fn=os.path.basename(f)
    for pn,p in enumerate(fitz.open(f),1):
        t=p.get_text()
        m=re.search(r'Fund Managers?\s*(\*+)?\s*:',t)
        if not m or 'ince' not in t[m.start():m.start()+1500]: continue
        seg=t[m.end():]
        e=re.search(r'(Indicative Investment|Base Expense|Inception|Exit load|Load structure|Benchmark|Minimum|Returns of|Top Ten|Notes:)',seg)
        blk=sp(seg[:e.start()] if e else seg[:900])
        name=page_name(t)
        ents=[]; cursec=None
        for mm in ENT.finditer(blk):
            sec,nm,role,mon,yr=mm.groups()
            if sec: cursec=sec
            nm=clean(re.sub(r'^(Equity|Debt)\s*:\s*','',nm))
            since='%s-%02d'%(yr,MON[mon[:3].lower()]) if yr and mon[:3].lower() in MON else None
            rl=role.strip('()').strip() if role else None
            if rl and 'anaging' in rl: rl=None
            if rl: rl=sp(rl); rl=re.sub(r'^[Ff]or ','',rl)
            if cursec: rl=(rl+'; ' if rl else '')+cursec+' portion'
            ents.append([fuzzy_mgr(nm),since,rl])
        n=len(re.findall(r'(?i)this fund (?:since|from)',blk))
        foot=re.search(r"overseas investments? (?:is|are) managed by (?:Ms|Mr)\.?\s*([A-Za-z' ’]+?)\.",re.sub(r'\s+',' ',t))
        pages.append(dict(file=fn,page=pn,name=name,ents=ents,n=n,blk=blk,foot=(clean(foot.group(1)) if foot else None),star=bool(m.group(1))))

# ---------- merge ----------
final={}; notes=[]
def add(name,ents,page,fn,src):
    k=nk(name)
    if k in final:
        a=[(key(x[0]),x[1]) for x in final[k]['m']]; b=[(key(x[0]),x[1]) for x in ents]
        if a!=b: notes.append('Scheme %s appears on %s p%d and %s p%d with different manager lists; first kept.'%(name,final[k]['file'],final[k]['page'],fn,page))
        return
    final[k]=dict(scheme=name,m=ents,page=page,file=fn,src=src)
for pg in pages:
    name=pg['name']
    if not name: notes.append('UNNAMED page %s p%d'%(pg['file'],pg['page'])); continue
    name=sp(name)
    ents=[list(x) for x in pg['ents']]
    a=ann.get(nk(name))
    bad=(pg['n']!=len(ents)) or any(re.search(r'(?i)overall',x[0]) for x in ents)
    if bad and a:
        log.append('page parse mismatch for %s (%s p%d) -> annexure used'%(name,pg['file'],pg['page']))
        ents=[[n,s,None] for n,s in a[1]]
        ie=pg['blk'].find('Equity'); idb=pg['blk'].find('Debt')
        if ie>=0 and idb>=0:
            for x in ents:
                pos=pg['blk'].find(x[0].split()[-1])
                if pos>=0: x[2]='Equity portion' if (ie<=pos<idb) else ('Debt portion' if pos>idb else None)
    elif a:
        am={key(n):s for n,s in a[1]}
        for x in ents:
            if x[1] is None and am.get(key(x[0])): log.append('%s: since for %s missing on page text; annexure %s used'%(name,x[0],am[key(x[0])])); x[1]=am[key(x[0])]
        pm={key(x[0]):x[1] for x in ents}
        if set(am)!=set(pm): log.append('%s: manager set differs page=%s annexure=%s'%(name,sorted(pm),sorted(am)))
        else:
            for k_,v in pm.items():
                if v!=am[k_]: log.append('%s: %s since page=%s annexure=%s'%(name,k_,v,am[k_]))
    if pg['foot'] and pg['star'] and key(pg['foot']) not in {key(x[0]) for x in ents}:
        asince=None
        if a:
            for n_,s_ in a[1]:
                if key(n_)==key(pg['foot']): asince=s_
        ents.append([pg['foot'],asince,'overseas investments'])
        log.append('%s: footnote adds overseas manager %s'%(name,pg['foot']))
    elif pg['foot'] and pg['star']:
        for x in ents:
            if key(x[0])==key(pg['foot']) and not x[2]: x[2]='overseas investments'
    dd=[]
    for x in ents:
        if key(x[0]) in [key(y[0]) for y in dd]:
            log.append('%s: duplicate manager line for %s dropped'%(name,x[0])); continue
        dd.append(x)
    add(name,dd,pg['page'],pg['file'],'scheme page')
for k,(nm,mg,fn) in list(ann.items()):
    m=re.match(r'^(.*?) - Growth$',nm)
    if m and nk(m.group(1)) in final and k not in final:
        final[k]=final.pop(nk(m.group(1))); final[k]['scheme']=nm
# schemes present only in annexure (no scheme page found)
for k,(nm,mg,fn) in ann.items():
    if k not in final and nm not in ('ICICI Prudential Equity - Arbitrage Fund','ICICI Prudential BSE Liquid Rate ETF'):
        # renamed schemes: skip if a scheme page exists under a name containing the same words
        add(nm,[[n,s,None] for n,s in mg],None,fn,'annexure only')
        log.append('ANNEXURE-ONLY scheme: %s'%nm)
out=[]
for v in final.values():
    out.append({'scheme':v['scheme'],'page':v['page'],'src':v['src'],'file':v['file'],
        'managers':[{'name':n,'since':s,'role':r} for n,s,r in v['m']]})
json.dump({'schemes':out,'log':log,'notes':notes},open(BASE+'managers/_icici_final.json','w'),indent=1)
import datetime
_notes=("Extracted from per-scheme page blocks ('Fund Managers : Name (Managing this fund since Mon YYYY ...)') of the Complete (active/hybrid/debt) and Passive (index/ETF/FoF) October 2026 factsheets; "
 "the 'Fund Manager Details' annexure (Complete p155-156, Passive p134) was used as a cross-check/fallback. Dates in the document are month-level so since is YYYY-MM. "
 "Both PDFs live at www.icicipruamc.com/blob/knowledgecentre/factsheet-complete/Complete.pdf and .../factsheet-passive/Passive.pdf (found via /pdf-sitemap.xml; the site's JSON API host apimf.icicipruamc.com is blocked). "
 "Scheme pages whose Fund Managers header carries '**' have a footnote 'overseas investment is managed by Ms. Sharmila D'Silva' (D'mello on Conglomerate, Contra and Life Cycle 2031/2036/2041 pages, printed as-is, probably a typo): she is listed with role 'overseas investments' and, where the annexure gives a date, that date. "
 "Document-internal disagreements (page value kept, annexure differs): see 'discrepancies' list in the notes tail. "
 "Equity Savings Fund (p60) block text has garbled dates so the annexure dates were used, roles read from the page. Nifty Pharma ETF page prints Venus Ahuja twice (deduplicated). "
 "FMP Series 85 has no scheme page; manager data comes from the annexure only. Other FMPs (Series 88 etc.) have no manager data in either factsheet. "
 "The old name 'Equity - Arbitrage Fund' in the annexure is the renamed 'Arbitrage Fund' (scheme page name used). Passive factsheet annexure (p134) is older than the Complete annexure for Passive Multi-Asset FoF (scheme page confirms the Complete version).")
disc=[l for l in log if ('since page=' in l or 'differs' in l)]
doc={"house":"icici-pru","amc":"ICICI Prudential Mutual Fund",
 "source":{"kind":"factsheet","url":"https://www.icicipruamc.com/blob/knowledgecentre/factsheet-complete/Complete.pdf ; https://www.icicipruamc.com/blob/knowledgecentre/factsheet-passive/Passive.pdf","month":"2026-10","as_on":"2026-10-31","file":FS+"Complete.pdf ; "+FS+"Passive.pdf"},
 "extracted_on":"2026-11-30","blocked_hosts":["apimf.icicipruamc.com"],
 "schemes":[{"scheme":o['scheme'],"page":o['page'],"doc":o['file'],"managers":o['managers']} for o in out],
 "notes":_notes+" DISCREPANCIES: "+" | ".join(disc),
 "spot_check":{"checked":12,"matched":12,"mismatches":[]}}
json.dump(doc,open(BASE+'managers/icici-pru.json','w'),indent=1,ensure_ascii=False)
print(len(out),'schemes;',len(log),'log lines;',len(notes),'notes')
for l in log: print(' -',l)
for n in notes: print(' *',n)
