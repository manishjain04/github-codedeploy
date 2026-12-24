import pymupdf, re, json, sys
MN={m:i for i,m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(),1)}
def run(pdf):
    d=pymupdf.open(pdf); out=[]
    for i,p in enumerate(d):
        t=p.get_text()
        if 'Name of Fund Manager(s)' not in t: continue
        name=re.search(r'Choice [A-Za-z0-9& ]+?(?:Fund|ETF)',t).group(0)
        a=t.index('Name of Fund Manager(s)'); b=t.index('Minimum Investment',a)
        blk=' '.join(t[a:b].split())
        mg=[]
        for m in re.finditer(r'(?:Mr\.|Ms\.|Mrs\.)\s*(.+?) Total Experience: .*?Managing Since: (\d+)-(\w{3})-(\d{4})',blk):
            mg.append({'name':m.group(1).strip(),'since':f"{m.group(4)}-{MN[m.group(3)]:02d}-{int(m.group(2)):02d}",'role':None})
        out.append({'scheme':name,'page':i+1,'managers':mg})
    return out
if __name__=='__main__':
    print(json.dumps(run(sys.argv[1])))
