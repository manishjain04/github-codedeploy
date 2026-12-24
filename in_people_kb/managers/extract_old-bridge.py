import pymupdf, re, json, sys
sys.path.insert(0,'/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb/managers')
MN={m:i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
def run(pdf):
    d=pymupdf.open(pdf); out=[]
    for i,p in enumerate(d):
        t=p.get_text()
        if 'Name of Fund Manager' not in t: continue
        name=re.search(r'Old Bridge [A-Za-z ]+? Fund',t).group(0)
        a=t.index('Name of Fund Manager'); b=t.index('Regular',a)
        blk=' '.join(t[a:b].split())
        mg=[]
        for m in re.finditer(r'(?:Mr\.|Ms\.|Mrs\.|Dr\.)\s*(.+?) Total Experience: [^M]*?Managing Since: w\.e\.f (\w+) (\d+), (\d{4})',blk):
            mg.append({'name':m.group(1).strip(),'since':f"{m.group(4)}-{MN[m.group(2)]:02d}-{int(m.group(3)):02d}",'role':None})
        out.append({'scheme':name,'page':i+1,'managers':mg})
    return out
if __name__=='__main__':
    print(json.dumps(run(sys.argv[1])))
