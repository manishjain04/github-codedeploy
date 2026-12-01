import pymupdf, re, json, sys, datetime
K='/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb'
FILES={'active':(K+'/factsheets/motilal/active-2026-10.pdf',3),'passive':(K+'/factsheets/motilal/passive-2026-10.pdf',4)}  # (path, pdf_page - printed_page)
def dt(s):
    s=re.sub(r'\s+',' ',s.strip()).replace(',','')
    return datetime.datetime.strptime(s,'%d %B %Y').strftime('%Y-%m-%d')
schemes=[]; notes=[]
def mk(name,pg,kind,mgrs):
    m=re.match(r'^(.*?)\s*\((Formerly[^)]*)\)\s*$',name)
    r={'scheme':(m.group(1) if m else name),'page':pg,'factsheet':kind,'managers':mgrs}
    if m: r['formerly_note']=m.group(2)
    return r
for kind,(path,off) in FILES.items():
    d=pymupdf.open(path)
    idx=''.join(d[i].get_text().split('INDEX',1)[1] if 'INDEX' in d[i].get_text()[:20] else '' for i in range(min(4,len(d))))
    idx=idx.replace('\n',' | ')
    ents=[(int(a),re.sub(r'\s+',' ',b).strip(' |').replace(' | ',' '),int(c)) for a,b,c in re.findall(r'\|\s*(\d+)\s*\|\s*(Motilal Oswal[^|]*(?:\|[^|\d][^|]*)*?)\s*\|\s*(\d+)\s*(?=\|)',idx+' |')]
    ents=[(a,b,c) for a,b,c in ents if not b.startswith('Assets')]
    starts=[(c+off,b) for a,b,c in ents]
    print(kind,len(ents),'index entries')
    seen={}
    for i,p in enumerate(d):
        t=p.get_text()
        if not re.search(r'Name of (the )?Fund Managers?\s*:',t): continue
        pg=i+1
        cands=[s for s in starts if s[0]<=pg]
        if not cands: notes.append(f'{kind} p{pg}: no scheme for page'); continue
        sp,name=cands[-1]
        if name.split(' (Formerly')[0][:25].lower() not in re.sub(r'\s+',' ',d[sp-1].get_text()).lower() and False: pass
        j=re.search(r'Name of (the )?Fund Managers?\s*:',t).end()
        lines=[l.strip() for l in t[j:].split('\n')]
        role=None; mgrs=[]; cur=None; n=0
        k=0
        while k<len(lines):
            l=lines[k]; k+=1
            if not l: continue
            if re.match(r'^For .+',l) or re.match(r'^Associate Fund Manager',l): role=l; continue
            m=re.match(r'^(Mr|Ms|Mrs|Dr)\.?\s+(.+)$',l)
            if m: cur={'name':m.group(2).strip(),'since':None,'role':role}; continue
            if l.startswith('Total Experience'): continue
            m=re.match(r'^Managing Since\s*:\s*(.+)$',l)
            if m and cur:
                try: cur['since']=dt(m.group(1))
                except Exception: notes.append(f'{kind} p{pg}: bad date {m.group(1)!r}'); cur['since_raw']=m.group(1)
                mgrs.append(cur); cur=None; continue
            break
        nms=len(re.findall(r'Managing Since',t))
        if nms!=len(mgrs): notes.append(f'{kind} p{pg} ({name}): {nms} Managing Since on page, {len(mgrs)} parsed')
        key=(kind,name)
        if key in seen: notes.append(f'{kind} p{pg}: duplicate block for {name}'); continue
        seen[key]=1
        schemes.append(mk(name,pg,kind,mgrs))
    # fallback: single-manager blocks printed without the "Name of Fund Managers" header
    for sp,name in starts:
        if (kind,name) in seen: continue
        nxt=[x for x,_ in starts if x>sp]; end=(nxt[0] if nxt else len(d)+1)
        ms=[]
        for pg in range(sp,end):
            t=d[pg-1].get_text()
            for m in re.finditer(r'(?:^|\n)(?:Mr|Ms|Mrs|Dr)\.?\s+([^\n]+)\nTotal Experience[^\n]*\nManaging Since\s*:\s*([^\n]+)',t):
                ms.append({'name':m.group(1).strip(),'since':dt(m.group(2)),'role':None})
                fb=pg
        if ms:
            seen[(kind,name)]=1; schemes.append(mk(name,fb,kind,ms))
            notes.append(f'{kind} {name}: manager block has no "Name of Fund Managers" header; read from p{fb}')
    miss=[b for a,b,c in ents if (kind,b) not in seen]
    if miss: notes.append(f'{kind}: index schemes without a manager block: {miss}')
out={'house':'motilal','amc':'Motilal Oswal Mutual Fund','source':{'kind':'factsheet','url':'https://www.motilaloswalmf.com/content/dam/motilal-mf/downloads/mf/factsheet/2026/nov/Factsheet%20October%202026%20Active.pdf (active, 95pp) and .../Most%20Factsheet%20Passive.pdf (passive, 170pp)','month':'2026-10','as_on':'2026-10-31','file':K+'/factsheets/motilal/ (active-2026-10.pdf, passive-2026-10.pdf)'},
 'extracted_on':'2026-12-01','blocked_hosts':[],'schemes':schemes,'notes':' | '.join(notes)}
json.dump(out,open(K+'/managers/motilal.json','w'),indent=1,ensure_ascii=False)
print(len(schemes),'schemes'); print('\n'.join(notes))
