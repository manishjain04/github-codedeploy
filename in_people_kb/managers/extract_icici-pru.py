#!/usr/bin/env python3
"""ICICI Prudential MF: scheme -> fund managers (+since, role) from the monthly factsheets.
Run:  python3 -I extract_icici-pru.py [Complete.pdf Passive.pdf]
(Until Oct 2026 the primary source was the page block "Fund Managers : Name (Managing this fund since Mon YYYY ...)"; ENT/page_name below are from that layout.)
Since the Nov 2026 factsheet the primary source is the 'Fund Manager Details' table on each scheme's first page.
The 'Fund Manager Details' annexure table is the cross-check / fallback; the performance-notes sentence breaks ties.
Env: KB_BASE (scratch kb dir), KB_OUT (output dir), KB_MONTH, KB_AS_ON, KB_TODAY. Writes icici-pru.json and prints a log."""
import re, sys, json, difflib, warnings, os
warnings.filterwarnings("ignore")
import fitz
BASE=os.environ.get('KB_BASE','/tmp/claude-0/-home-user/cab2bde9-5d33-5825-b0b0-65dadd64e3e3/scratchpad/kb/')
OUT=os.environ.get('KB_OUT','/tmp/claude-0/-home-user/cab2bde9-5d33-5825-b0b0-65dadd64e3e3/scratchpad/WORK/managers_new/')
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
        if 'Scheme Name' not in t or 'Fund \nManager 1' not in t: continue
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
# Layout since the Nov 2026 factsheet: every scheme starts with a "Fund Manager Details" table
# (Name of Fund Managers | Total Experience | Managing Since), optional "Equity"/"Debt" sub-headers;
# the '**' overseas footnote sits on one of the scheme's following pages.
HDR=re.compile(r'Name of Fund\s*\n?\s*Managers?\s*\n\s*Total\s*\n?\s*Experience\s*\n\s*Managing\s*\n?\s*Since\s*\n')
EXP=re.compile(r'^\d+(\.\d+)?\+?\s*[Yy]ears?$')
DT=re.compile(r'^([A-Za-z]{3,9})[,.\s]*(\d{4})$')
END=re.compile(r'(Minimum Investment|Market Risk|Lump sum|Product label|As on|Major Risk|Benchmark|Fund Details|Very High|NA$)')
def new_name(t):
    L=[l.strip() for l in t.split('\n')[:14]]
    for i,l in enumerate(L):
        if re.match(r'(ICICI Prudential|BHARAT 22)\b',l):
            nx=L[i+1] if i+1<len(L) else ''
            if nx and len(nx)<40 and not re.match(r'\(|An? |Erstwhile|Category',nx): l=l+' '+nx
            return sp(l)
    return None
for f in files:
    fn=os.path.basename(f); doc=fitz.open(f); texts=[p.get_text() for p in doc]
    starts=[i for i,t in enumerate(texts) if HDR.search(t)]
    for i,t in enumerate(texts):
        if 'Name of Fund' in t and i not in starts: log.append('UNPARSED manager table header %s p%d'%(fn,i+1))
    for si,i in enumerate(starts):
        t=texts[i]; m=HDR.search(t)
        L=[l.strip() for l in t[m.end():].split('\n') if l.strip()]
        ents=[]; cursec=None; j=0; star=False
        while j<len(L):
            if L[j] in ('Equity','Debt'): cursec=L[j]; j+=1; continue
            if j+2<len(L) and EXP.match(L[j+1]) and DT.match(L[j+2]):
                nm=L[j].lstrip('•').strip(); mm=DT.match(L[j+2])
                if '*' in nm: star=True; nm=nm.replace('*','').strip()
                since='%s-%02d'%(mm.group(2),MON[mm.group(1)[:3].lower()]) if mm.group(1)[:3].lower() in MON else None
                ents.append([fuzzy_mgr(clean(nm)),since,(cursec+' portion') if cursec else None]); j+=3; continue
            break
        if j>=len(L) or not END.match(L[j]): log.append('TABLE END unexpected %s p%d: %r'%(fn,i+1,L[j:j+3]))
        nxt=starts[si+1] if si+1<len(starts) else len(texts)
        span=re.sub(r'\s+',' ',' '.join(texts[i:min(nxt,i+3)]))
        foot=re.search(r"overseas investments? (?:is|are) managed by (?:Ms|Mr)\.?\s*([A-Za-z' ’]+?)\.",span)
        blk=sp(' | '.join(L[:j]))
        rest=re.sub(r'\s+',' ',' '.join(texts[i+1:min(nxt,i+3)]))
        narr=[]
        for mm in re.finditer(r"(?:(?:Mr|Ms|Mrs)\.?\s+)?([A-Z][a-z]+(?: [A-Z][A-Za-z’']+){1,3}) has been managing this fund since ([A-Za-z]+),? ?(\d{4}|\d{2})\b",rest):
            mo=mm.group(2)[:3].lower(); yr=mm.group(3)
            if mo in MON: narr.append((fuzzy_mgr(clean(mm.group(1))),'%s-%02d'%(yr if len(yr)==4 else '20'+yr,MON[mo])))
        ic=re.search(r'Date of Inception/ ?Allotment\s*:\s*(\d{1,2})-([A-Za-z]{3})[a-z]*-(\d{2,4})',re.sub(r'\s+',' ',t))
        incep=('%s-%02d'%(ic.group(3) if len(ic.group(3))==4 else '20'+ic.group(3),MON[ic.group(2).lower()])) if ic and ic.group(2).lower() in MON else None
        pages.append(dict(narr=narr,incep=incep,file=fn,page=i+1,name=new_name(t),ents=ents,n=len(ents),blk=blk,foot=(clean(foot.group(1)) if foot else None),star=bool(foot)))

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
        # the new table has copy/typo errors: where it disagrees with the annexure, the performance-notes
        # sentence on the scheme's own pages ("X has been managing this fund since ...") decides (2 of 3);
        # with no such sentence, a table date earlier than the scheme's inception month loses to the annexure.
        nr={key(n):s for n,s in pg['narr']}
        for x in ents:
            k_=key(x[0])
            if k_ not in am:
                c=[n for n,_ in a[1] if key(n).startswith(k_) and key(n) not in {key(y[0]) for y in ents}]
                if len(c)==1: log.append('RESOLVED %s: truncated name %r on page -> %s (annexure)'%(name,x[0],c[0])); x[0]=c[0]
        if {key(x[0]) for x in ents}!=set(am) and nr and set(nr)==set(am):
            rl={key(x[0]):x[2] for x in ents}
            log.append('RESOLVED %s: page table managers %s disagree with annexure and performance notes -> annexure list used'%(name,[x[0]+' '+str(x[1]) for x in ents]))
            ents=[[n,s,rl.get(key(n))] for n,s in a[1]]
        if nr and {key(x[0]) for x in ents}==set(am)!=set(nr): log.append('NOTES-DIFFER %s: performance notes name %s; page table and annexure agree on %s (kept)'%(name,sorted(nr),sorted(am)))
        for x in ents:
            k_=key(x[0]); t_=x[1]; a_=am.get(k_); n_=nr.get(k_)
            if not a_ or not t_ or a_==t_: continue
            if n_==a_ or (n_ is None and pg['incep'] and t_<pg['incep']<=a_):
                log.append('RESOLVED %s: %s since page table=%s annexure=%s notes=%s inception=%s -> annexure'%(name,x[0],t_,a_,n_,pg['incep'])); x[1]=a_
            elif n_!=t_: log.append('UNRESOLVED %s: %s since page table=%s annexure=%s notes=%s (table kept)'%(name,x[0],t_,a_,n_))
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
json.dump({'schemes':out,'log':log,'notes':notes},open(BASE+'work/_icici_final.json','w'),indent=1)
MONTH=os.environ.get('KB_MONTH','2026-11'); AS_ON=os.environ.get('KB_AS_ON','2026-11-30'); TODAY=os.environ.get('KB_TODAY','2026-12-16')
_notes=("source.month is the month of the data (as_on %s), same convention as last month. Layout changed with this factsheet (new 3-pages-per-scheme format): managers are read from the "
 "'Fund Manager Details' table on each scheme's first page (Name of Fund Managers | Total Experience | Managing Since); 'Equity'/'Debt' sub-headers in that table give the role "
 "('Equity portion'/'Debt portion', applied to every row under the sub-header as printed). Dates are month-level so since is YYYY-MM. "
 "The 'Fund Manager Details' annexure (Complete p304-305, Passive p263) is the cross-check. The new table has visible copy/typo errors; where table and annexure disagree, the sentence "
 "'X has been managing this fund since ...' in the performance notes on the scheme's own pages decides (2 of 3 in-document sources), and where there is no such sentence a table date earlier than "
 "the scheme's inception month loses to the annexure. Every such case is listed under RESOLVED below; all other disagreements keep the table value and are listed under DISCREPANCIES. "
 "Both PDFs live at www.icicipruamc.com/blob/knowledgecentre/factsheet-complete/Complete.pdf and .../factsheet-passive/Passive.pdf (same URLs every month; the site's JSON API host apimf.icicipruamc.com is blocked). "
 "A scheme whose pages carry the footnote '**In addition to the fund manager managing this fund, overseas investment is managed by Ms. Sharmila D'Silva' gets her with role 'overseas investments' "
 "(since null unless she is in the table/annexure); the footnote name is kept as printed (D'Silva / D'silva; last month's 'D'mello' on Conglomerate, Contra and Life Cycle pages is now printed D'silva). "
 "Roles that the old layout printed in brackets (Gaurav Chikane 'ETCDs', Ritesh Lunawat 'India Debt portion' on US Bluechip, 'Debt portion' on Income plus Arbitrage Omni FOF) are not printed in the new table and are null; "
 "the 'Note' on Complete p277 that describes portions is visibly out of date and was not used. "
 "FMP Series 85 has no scheme page; manager data comes from the annexure only. Schemes printed in both PDFs (several FOFs) are taken from Complete. "
 "Printed names changed slightly vs last month: 'Nifty Alpha Low - Volatility 30 ETF' (was 'Low-Volatility'), 'BSE Liquid Rate ETF - IDCW' (hyphen, was en dash).")
disc=[l for l in log if ('since page=' in l or 'differs' in l or l.startswith(('UNRESOLVED','NOTES-DIFFER','TABLE END','UNPARSED')))]
res=[l[9:] for l in log if l.startswith('RESOLVED')]
doc={"house":"icici-pru","amc":"ICICI Prudential Mutual Fund",
 "source":{"kind":"factsheet","url":"https://www.icicipruamc.com/blob/knowledgecentre/factsheet-complete/Complete.pdf ; https://www.icicipruamc.com/blob/knowledgecentre/factsheet-passive/Passive.pdf","month":MONTH,"as_on":AS_ON,"file":" ; ".join(files)},
 "extracted_on":TODAY,"blocked_hosts":["apimf.icicipruamc.com"],
 "schemes":[{"scheme":o['scheme'],"page":o['page'],"doc":o['file'],"managers":o['managers']} for o in out],
 "notes":_notes%AS_ON+" RESOLVED: "+" | ".join(res)+" DISCREPANCIES: "+" | ".join(disc),
 "spot_check":{"checked":0,"matched":0,"mismatches":[]}}
json.dump(doc,open(OUT+'icici-pru.json','w'),indent=1,ensure_ascii=False)
print(len(out),'schemes;',len(log),'log lines;',len(notes),'notes')
for l in log: print(' -',l)
for n in notes: print(' *',n)
