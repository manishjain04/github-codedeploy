import pymupdf, re, json, sys, os, glob
K='/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb'
FILES=[K+'/factsheets/sbi/all_oct.pdf', K+'/factsheets/sbi/passives_oct.pdf']
OUT=K+'/managers/_sbi_raw.json'
if len(sys.argv)>=3: FILES=sys.argv[1:3]   # usage: extract_sbi.py <all.pdf> <passives.pdf> [out_raw.json]
if len(sys.argv)>=4: OUT=sys.argv[3]
TITLE=re.compile(r'^(Mr|Ms|Mrs|Dr|Shri|Smt)\b\.?',re.I)
MON={'jan':1,'feb':2,'mar':3,'apr':4,'may':5,'jun':6,'jul':7,'aug':8,'sep':9,'oct':10,'nov':11,'dec':12}
def since(s):
    s=re.sub(r'(?<=\d)(st|nd|rd|th)\b','',s)
    m=re.search(r'([A-Za-z]{3})[a-z]*\.?[\s\-,]*(?:\d{1,2}[\s,\-]*)?(\d{4})',s)
    if m and m.group(1).lower() in MON: return '%s-%02d'%(m.group(2),MON[m.group(1).lower()])
    m=re.search(r'(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})',s)
    if m: return '%s-%02d-%02d'%(m.group(3),int(m.group(2)),int(m.group(1)))
    return None
def lines(p):
    out=[]
    for b in p.get_text('dict')['blocks']:
        if b['type']!=0: continue
        for l in b['lines']:
            s=''.join(sp['text'] for sp in l['spans']).strip()
            if s: out.append((l['bbox'],l['spans'][0]['size'],s))
    return out
def page_info(p):
    L=lines(p)
    hdr=[x for x in L if x[2]=='Managers' and x[0][0]<80]
    if not hdr: return None
    hb=hdr[0][0][3]; hy=hdr[0][0][1]
    tot=[x for x in L if x[2]=='Total' and abs(x[0][1]-hy+9)<6 or (x[2]=='Total' and abs(x[0][1]-(hy-9))<6)]
    mg_=[x for x in L if x[2]=='Managing' and abs(x[0][1]-(hy-9))<6]
    if not tot or not mg_: return None
    tx=tot[0][0][0]; mx=mg_[0][0][0]
    title=' '.join(s for bb,sz,s in sorted(L,key=lambda x:(x[0][1],x[0][0])) if sz>=13 and bb[1]<60)
    cand=sorted([x for x in L if x[0][1]>=hy+6 and x[0][2]<mx+60 and x[0][0]<mx+40],key=lambda x:(x[0][1],x[0][0]))
    tab=[];last=hb
    for bb,sz,s in cand:
        if bb[1]-last>25 or re.match(r'^(Minimum|Lump|SIP|Exit|Load|Please|Fund |Quant|Risk|Ratio|Past|Type|Product|Experience|Since|Managers)',s): break
        if re.search(r'^\d+\s*years?$',s) and tx-25<=bb[0]<mx-8: kind='exp'
        elif bb[0]>=mx-12 and re.search(r'[A-Za-z]{3}|\d{4}|w\.e\.f|\d{2}/',s) and len(s)<35: kind='since'
        elif bb[2]<=tx+8 and not re.match(r'^(TER|BER|Regular|Direct)$',s): kind='name'
        else: break
        tab.append((kind,bb,s)); last=bb[3]
    return title,tab
def parse(tab):
    names=[]
    for k,bb,s in sorted([t for t in tab if t[0]=='name'],key=lambda t:(t[1][1],t[1][0])):
        if TITLE.match(s) or not names: names.append({'y':bb[1],'t':[s]})
        else: names[-1]['t'].append(s)
    sl=[[] for _ in names]
    for k,bb,s in sorted([t for t in tab if t[0]=='since'],key=lambda t:(t[1][1],t[1][0])):
        idx=0
        for j,n in enumerate(names):
            if n['y']<=bb[1]+7: idx=j
        sl[idx].append(s)
    mg=[]
    for n in names:
        full=' '.join(n['t']).replace('*','').replace('#','').replace('^','').strip(); role=None
        m=re.search(r'\(([^)]*)\)?\s*$',full)
        if m: role=re.sub(r'\s+',' ',m.group(1)).strip(); full=full[:m.start()].strip()
        m=re.match(r'^(.*?)\s+-\s*(.+)$',full)
        if m:
            full=m.group(1).strip(); r2=re.sub(r'^\(|\)$','',m.group(2).strip()).strip()
            role=r2 if not role else r2+' '+role
        mg.append({'name':re.sub(r'\s+',' ',full).strip(' -'),'since':None,'role':role})
    return mg,[' '.join(x) for x in sl]
def main():
    res=[];problems=[]
    for f in FILES:
        d=pymupdf.open(f)
        for i,p in enumerate(d):
            r=page_info(p)
            if not r: continue
            title,tab=r
            mg,sl=parse(tab)
            if len(mg)!=len(sl) or not mg:
                problems.append((os.path.basename(f),i+1,title,len(mg),sl)); 
            for j,m in enumerate(mg):
                if j<len(sl): m['since']=since(sl[j]); m['since_raw']=sl[j]
            res.append({'scheme':title,'page':i+1,'file':os.path.basename(f),'managers':mg})
    return res,problems

def passives(p):
    L=lines(p)
    h=[x for x in L if x[2].startswith('Name of Fund Manager')]
    if not h: return None
    title=' '.join(s for bb,sz,s in sorted(L,key=lambda x:(x[0][1],x[0][0])) if sz>=13 and bb[1]<60)
    y0=h[0][0][1]
    seg=sorted([x for x in L if x[0][1]>=y0-1 and x[0][1]<y0+170 and x[0][2]<170],key=lambda x:(x[0][1],x[0][0]))
    mg=[];state=None;cur=None;co=False
    for bb,sz,s in seg:
        if re.match(r'^(Name of )?(Co-?\s?)?Fund Managers?$',s) or re.match(r'^Name of Co',s):
            state='name';cur=None;co=bool(re.search('Co',s));continue
        if s.startswith('Total Experience'): state='exp';continue
        if s.startswith('Managing Since'): state='since';continue
        if state in (None,'since','exp') and TITLE.match(s) and mg:
            cur={'name':s,'since':None,'role':'Co-Fund Manager' if co else None,'since_raw':''}; mg.append(cur); state='name'; continue
        if state=='name':
            if cur is None: cur={'name':s,'since':None,'role':'Co-Fund Manager' if co else None,'since_raw':''}; mg.append(cur)
            else: cur['name']+=' '+s
        elif state=='since' and cur is not None:
            if re.search(r'[A-Za-z]{3}|\d{4}',s) and not re.match(r'^(Minimum|Directly|SIP|For )',s):
                cur['since_raw']=(cur['since_raw']+' '+s).strip()
            else: state=None
        elif state=='exp': pass
    for m in mg: m['since']=since(m['since_raw'])
    return title,mg
def index_names(d):
    out={}
    cur=[]
    for pg in (1,2):
        for ln in d[pg].get_text().split('\n'):
            ln=ln.strip()
            if re.match(r'^\d{2}$',ln) and cur:
                nm=' '.join(cur); nm=re.sub(r'\s*\(Previously.*$','',nm).strip(); out[int(ln)+3]=nm; cur=[]
            elif ln.startswith('SBI ') or (cur and not ln.startswith(('INDEX','Category'))): cur.append(ln)
            elif not ln.startswith('SBI'): cur=[] if not cur else cur
    return out
def build():
    res,pr=main()
    idx=index_names(pymupdf.open(FILES[0]))
    fin=[];notes=[]
    for x in res:
        nm=idx.get(x['page'])
        fin.append({'scheme':nm or x['scheme'],'printed_title':x['scheme'],'page':x['page'],'file':x['file'],'managers':[{k:m[k] for k in ('name','since','role')} for m in x['managers']]})
    d=pymupdf.open(FILES[1])
    for i,p in enumerate(d):
        r=passives(p)
        if not r: continue
        t,mg=r
        fin.append({'scheme':t,'printed_title':t,'page':i+1,'file':os.path.basename(FILES[1]),'managers':[{k:m[k] for k in ('name','since','role')} for m in mg]})
    return fin,pr

if __name__=='__main__':
    fin,pr=build()
    json.dump({'res':fin,'problems':pr},open(OUT,'w'),indent=1)
    print(len(fin),'schemes',len(pr),'problems')
