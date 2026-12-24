import pymupdf, re, json, sys
MN={m:i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
def run(pdf):
    d=pymupdf.open(pdf); out=[]
    p=d[0]; t=' '.join(p.get_text().split())
    name=re.search(r'(Monarch [A-Za-z ]+? Fund)',t).group(1)
    a=t.index('Fund Manager ')
    mg=[]
    for m in re.finditer(r'(?:Mr\.|Ms\.|Mrs\.) (.+?) Managing since (\w+) (\d+), (\d{4})',t[a:a+400]):
        mg.append({'name':m.group(1).strip(),'since':f"{m.group(4)}-{MN[m.group(2)]:02d}-{int(m.group(3)):02d}",'role':None})
    return [{'scheme':name,'page':1,'managers':mg}]
if __name__=='__main__':
    print(json.dumps(run(sys.argv[1])))
