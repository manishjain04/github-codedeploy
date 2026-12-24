# usage: python3 -I extract_hsbc.py <factsheet.pdf> <out.json> <url> <month YYYY-MM> <as_on YYYY-MM-DD>
import pymupdf, re, json, sys
from datetime import datetime
pdf,out,url,month,as_on=sys.argv[1:6]
d=pymupdf.open(pdf)
schemes=[];problems=[]
# index (page 2): scheme name lines followed by the PDF page number; used when a scheme page's text does not
# start with its name (India Export Opportunities, data as on November 2026)
index={int(n):re.sub(r'\s+',' ',m).strip() for m,n in re.findall(r'^(HSBC (?:(?!^\d+$)[^\n]*\n)+?)(\d+)$',d[1].get_text(),re.M)}
for i,p in enumerate(d):
    t=p.get_text()
    if 'Type of Scheme' not in t[:900] or 'Name of Fund' not in t: continue
    name=re.sub(r'\s+',' ',t.split('\n')[0]).strip()
    if not name.startswith('HSBC'): name=index.get(i+1,name)
    s=re.sub(r'\s+',' ',t)
    # layout since the factsheet with data as on October 2026: table "Name of Fund Managers | Total Experience |
    # Managing Since" with rows "<Mr./Ms. Name> (<role>) <N> yrs <Mon-YYYY>" (month precision only)
    m=re.search(r'Name of Fund Managers? Total Experience Managing Since (.*?) Minimum Investment',s)
    if not m: problems.append((name,i+1,'no manager table')); continue
    blk=m.group(1)
    rows=re.findall(r'((?:Mr|Ms|Mrs|Dr)\.?\s+[^()]+?)\s*(?:\(([^)]*)\))?\s*(?:Over\s+)?\d+\+?\s*(?:yrs?|years?)\.?\s+([A-Z][a-z]{2,8})[- ](\d{4})',blk)
    left=re.sub(r'((?:Mr|Ms|Mrs|Dr)\.?\s+[^()]+?)\s*(?:\(([^)]*)\))?\s*(?:Over\s+)?\d+\+?\s*(?:yrs?|years?)\.?\s+([A-Z][a-z]{2,8})[- ](\d{4})','',blk).strip()
    if not rows or left:
        problems.append((name,i+1,len(rows),left[:80])); continue
    mg=[]
    for n,r,mon,yr in rows:
        iso=datetime.strptime(mon[:3]+' '+yr,'%b %Y').strftime('%Y-%m')
        n=re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s+','',n).strip()
        mg.append({"name":n,"since":iso,"role":(re.sub(r'\s*/\s*',' / ',r.strip()) or None)})  # "Gold/Silver ETFs" -> "Gold / Silver ETFs" as in earlier months
    schemes.append({"scheme":name,"page":i+1,"managers":mg})
doc={"house":"hsbc","amc":"HSBC Mutual Fund","source":{"kind":"factsheet","url":url,"month":month,"as_on":as_on,"file":pdf},
 "extracted_on":"2026-12-16","blocked_hosts":[],"schemes":schemes,"notes":"; ".join(f"unparsed {p}" for p in problems),"spot_check":None}
json.dump(doc,open(out,"w"),indent=1,ensure_ascii=False)
print(len(schemes),"schemes",problems)
