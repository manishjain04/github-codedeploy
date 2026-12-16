import pymupdf, re, json, sys, datetime
K='/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb'
# usage: python3 -I extract_ppfas.py <pdf> <out.json> <url> <as_on YYYY-MM-DD> <extracted_on>
PDF=sys.argv[1] if len(sys.argv)>1 else K+'/factsheets/ppfas/ppfas-factsheet-2026-10.pdf'
OUT=sys.argv[2] if len(sys.argv)>2 else K+'/managers/ppfas.json'
URL=sys.argv[3] if len(sys.argv)>3 else 'https://amc.ppfas.com/downloads/factsheet/2026/ppfas-mf-factsheet-for-October-2026.pdf?20112026'
AS_ON=sys.argv[4] if len(sys.argv)>4 else '2026-10-31'
XON=sys.argv[5] if len(sys.argv)>5 else '2026-12-01'
MONTHNAME=datetime.datetime.strptime(AS_ON,'%Y-%m-%d').strftime('%B')
d=pymupdf.open(PDF)
def dt(s):
    s=re.sub(r'\s+',' ',s.strip())
    for f in ('%B %d, %Y','%b %d, %Y'):
        try: return datetime.datetime.strptime(s,f).strftime('%Y-%m-%d')
        except ValueError: pass
    raise ValueError(s)
schemes=[]
for i,p in enumerate(d):
    t=p.get_text()
    if 'Name of the Fund Managers' not in t or 'Managing Since' not in t: continue
    if 'Other Funds Managed' in t: continue
    m=re.search(r'Parag Parikh [A-Za-z &\-]+?(?:Fund|Scheme)',t)
    name=m.group(0).strip()
    inc=re.search(r'Date of Inception[^\n]*\n[^\n]*?([A-Z][a-z]+ \d{1,2}, \d{4})',t)
    inc=dt(inc.group(1)) if inc else None
    basis='labelled'
    if inc is None:
        ms_dates={re.sub(r'\s+',' ',x) for x in re.findall(r'Managing Since:\s*([A-Za-z]+ \d{1,2}, \d{4})',t)}
        cand={re.sub(r'\s+',' ',x) for x in re.findall(r'[A-Z][a-z]{2,8} \d{1,2}, 20\d\d',t)}-ms_dates
        cand={x for x in cand if not x.startswith(MONTHNAME)}
        if len(cand)==1: inc=dt(cand.pop()); basis='inferred_unique_date'
    blk=t.split('Name of the Fund Managers:')[1].split('Minimum Investment')[0]
    mgrs=[]
    for mm in re.finditer(r'(M[rs]s?\.\s+[A-Za-z .]+?)\s*[:\-]\s*(.*?)Managing Since:\s*([^\n]*)',blk,re.S):
        nm=re.sub(r'^M[rs]s?\.\s+','',mm.group(1)).strip()
        desc=re.sub(r'\s+',' ',mm.group(2))
        ms=mm.group(3).strip()
        if ms.lower().startswith('since inception'): since=inc; 
        else: since=dt(ms)
        role=None
        if 'Overseas' in desc: role='Fund Manager dedicated for overseas securities'
        mgrs.append({'name':nm,'since':since,'role':role,'raw_since':ms})
        if ms.lower().startswith('since inception'): mgrs[-1]['since_basis']='inception date ('+basis+')'
    schemes.append({'scheme':name,'page':i+1,'inception':inc,'managers':mgrs})
out={'house':'ppfas','amc':'PPFAS Mutual Fund','source':{'kind':'factsheet','url':URL,'month':AS_ON[:7],'as_on':AS_ON,'file':PDF},
 'extracted_on':XON,'blocked_hosts':[],'schemes':schemes,
 'notes':'Managers listed as "Managing Since: Since Inception" are given since = the scheme Date of Inception printed on the same page; where the page does not label it (Large Cap, Dynamic Asset Allocation, Conservative Hybrid, Arbitrage), the single non-Managing-Since, non-factsheet-month date on the page was used and flagged since_basis=inferred_unique_date.'}
json.dump(out,open(OUT,'w'),indent=1)
for s in schemes: print(s['page'],s['scheme'],[(m['name'],m['since'],m['raw_since']) for m in s['managers']])
