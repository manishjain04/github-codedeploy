import pymupdf, re, json, sys
M={'Jan':1,'Feb':2,'Mar':3,'Apr':4,'May':5,'Jun':6,'Jul':7,'Aug':8,'Sep':9,'Oct':10,'Nov':11,'Dec':12}
MONTHS={m:i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
def run(pdf):
    d=pymupdf.open(pdf); out=[]
    for i,p in enumerate(d):
        t=p.get_text()
        if 'Fund Manager Details' not in t: continue
        name=t.split('\n')[0].strip()
        m=re.search(r'Date of Inception/\s*\nAllotment\s*\n(\d+)\s+(\w+)\s*\n\s*(\d{4})',t)
        inc=f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
        a=t.index('Fund Manager Details'); b=t.index('Minimum Investment',a)
        blk=' '.join(t[a+len('Fund Manager Details'):b].split())
        blk=re.sub(r'^(Name|Experience|Managing|Since|\s)+','',blk)
        mgrs=[]
        for mm in re.finditer(r'([A-Z][a-z]+(?: [A-Z][a-z]+)+?) ([\d.]+\+? yrs) (Inception|[A-Z][a-z]{2} \d{4})',blk):
            s=mm.group(3)
            since=inc if s=='Inception' else f"{s.split()[1]}-{M[s.split()[0]]:02d}"
            mgrs.append({'name':mm.group(1),'since':since,'role':None})
        out.append({'scheme':name,'page':i+1,'managers':mgrs})
    return out
if __name__=='__main__':
    print(json.dumps(run(sys.argv[1]),indent=1))
