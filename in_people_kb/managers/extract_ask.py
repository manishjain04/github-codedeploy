import pymupdf, re, json, sys
MN={m:i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
def run(pdf):
    d=pymupdf.open(pdf); out=[]
    for i,p in enumerate(d):
        t=p.get_text()
        if 'Fund Manager Details' not in t or 'Managing Since' not in t: continue
        flat=' '.join(t.split())
        raw=re.match(r'(ASK [A-Z ]+? FUND)',flat).group(1)
        name=raw.title().replace('Ask','ASK')
        mg=[]
        for m in re.finditer(r'(?:Mr\.|Ms\.|Mrs\.) (.+?) Total Experience: \d+\+? years Managing Since: (\d+)(?:st|nd|rd|th) (\w+) (\d{4})',flat):
            mg.append({'name':m.group(1).strip(),'since':f"{m.group(4)}-{MN[m.group(3)]:02d}-{int(m.group(2)):02d}",'role':None})
        out.append({'scheme':name,'page':i+1,'managers':mg})
    return out
if __name__=='__main__':
    print(json.dumps(run(sys.argv[1])))
