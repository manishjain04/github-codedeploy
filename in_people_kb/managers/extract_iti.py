"""ITI Mutual Fund: scheme -> fund managers from the monthly factsheet PDF. Run: python3 -I extract_iti.py <pdf> <out.json>"""
import fitz, re, json, sys, datetime
pdf, out = sys.argv[1], sys.argv[2]
MON={m:i for i,m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(),1)}
def d(s):
    m=re.match(r'(\d{1,2})-([A-Za-z]{3})[a-z]*-(\d{2,4})$',s)
    y=int(m.group(3)); y+=2000 if y<100 else 0
    return f"{y}-{MON[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
doc=fitz.open(pdf); schemes=[]
idx=doc[1].get_text()
NAMES={n.strip().upper():n.strip() for n in re.findall(r'^(ITI [^\n]*Fund)\s*$',idx,re.M)}
for i,p in enumerate(doc):
    t=p.get_text()
    m=re.search(r'FUND MANAGERS?\s*\n(.*?)(?:\n(?:FUND PERFORMANCE|LOAD STRUCTURE|NAV as on|MINIMUM|QUANT|Portfolio|SCHEME|THIS PRODUCT|EXPENSE))|FUND MANAGERS?\s*\n(.*)$',t,re.S)
    if not m: continue
    blk=(m.group(1) or m.group(2)); blk=blk.replace('\nSince','  Since')  # "Managing\nSince (..)"
    nm=re.findall(r'\n([A-Z][A-Z &]+ FUND)\n',t)
    if not nm: continue
    mg=[]
    for mm in re.finditer(r'(M[rs]s?\.?\s+[A-Za-z .]+?)\s*\n\s*Total Experience:[^\n]*\n?[^\n]*?Managing\s+Since:?\s*\(?(\d{1,2}-[A-Za-z]+-\d{2,4})',blk):
        name=re.sub(r'^M[rs]s?\.?\s+','',mm.group(1)).strip()
        mg.append({"name":name,"since":d(mm.group(2)),"role":None})
    schemes.append({"scheme":NAMES.get(nm[0].strip(),nm[0].title()),"page":i+1,"managers":mg})

json.dump(schemes,open(out,'w'),indent=1)
print(len(schemes),'schemes',sum(len(s['managers']) for s in schemes),'manager rows')
