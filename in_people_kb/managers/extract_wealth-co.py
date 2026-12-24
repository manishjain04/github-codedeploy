import pymupdf, re, json, sys
MN={m:i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
def run(pdf):
    d=pymupdf.open(pdf); out=[]
    for i,p in enumerate(d):
        t=p.get_text()
        if 'Fund Manager Details' not in t or 'Managing Since' not in t or not t.startswith('Past Performance'): continue
        name=t.split('\n')[1].strip()
        flat=' '.join(t.split())
        mg=[]
        for m in re.finditer(r'(?:Mr\.|Ms\.|Mrs\.|Dr\.) (.+?)(?: \(([^)]+)\))? Total Experience (\d+) Years Managing Since (\w+) (\d{4})',flat):
            mg.append({'name':m.group(1).strip(),'since':f"{m.group(5)}-{MN[m.group(4)]:02d}",'role':m.group(2)})
        out.append({'scheme':name,'page':i+1,'managers':mg})
    return out
if __name__=='__main__':
    print(json.dumps(run(sys.argv[1])))
