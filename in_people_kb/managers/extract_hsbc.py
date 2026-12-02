# usage: python3 -I extract_hsbc.py <factsheet.pdf> <out.json> <url> <month YYYY-MM> <as_on YYYY-MM-DD>
import pymupdf, re, json, sys
from datetime import datetime
pdf,out,url,month,as_on=sys.argv[1:6]
d=pymupdf.open(pdf)
schemes=[];problems=[]
for i,p in enumerate(d):
    t=p.get_text()
    if 'Type of Scheme' not in t[:900] or 'Name of Fund Manager' not in t: continue
    name=re.sub(r'\s+',' ',t.split('\n')[0]).strip()
    s=re.sub(r'\s+',' ',t)
    m=re.search(r'Name of Fund Managers? (.*?) Minimum Investment',s)
    blk=m.group(1)
    names=re.findall(r'•\s*((?:Mr|Ms|Mrs|Dr)\.?\s+[^()•]+?)\s*\(([^)]*)\)',blk)
    dates=re.findall(r'([A-Z][a-z]{2} \d{1,2}, ?\d{4})',blk)
    if not names or len(names)!=len(dates):
        problems.append((name,len(names),len(dates))); continue
    mg=[]
    for (n,r),dt in zip(names,dates):
        iso=datetime.strptime(re.sub(r',(\d)',r', \1',dt),'%b %d, %Y').strftime('%Y-%m-%d')
        n=re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s+','',n).strip()
        mg.append({"name":n,"since":iso,"role":r.strip()})
    schemes.append({"scheme":name,"page":i+1,"managers":mg})
doc={"house":"hsbc","amc":"HSBC Mutual Fund","source":{"kind":"factsheet","url":url,"month":month,"as_on":as_on,"file":pdf},
 "extracted_on":"2026-12-01","blocked_hosts":[],"schemes":schemes,"notes":"; ".join(f"unparsed {p}" for p in problems),"spot_check":None}
json.dump(doc,open(out,"w"),indent=1)
print(len(schemes),"schemes",problems)
