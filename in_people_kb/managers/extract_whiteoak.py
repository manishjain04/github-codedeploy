# 2026-12-01 retry: content.whiteoakamc.com is now allowed, but the factsheet file URL is not discoverable from allowed hosts: the Factsheet page
# (mf.whiteoakamc.com/resources/downloads/factsheet) fills its list client-side from cms.whiteoakamc.com (GraphQL), and the server HTML only links
# a Market Perspective PDF. File names carry random hash suffixes, so they cannot be guessed. Fallback below kept; rerun the factsheet route once the URL is known.
# WhiteOak: factsheet PDFs sit on content.whiteoakamc.com (blocked host). Fallback: scheme pages on mf.whiteoakamc.com
# embed lead_fund_manager + fund_managers (names only, NO start dates). since is therefore null.
# usage: python3 -I extract_whiteoak.py <out.json>
import re, json, sys, subprocess, time
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
H="https://mf.whiteoakamc.com"
def get(p):
    return subprocess.run(["curl","-s","-m","90","-L","-A",UA,H+p],capture_output=True,text=True).stdout.replace('\\"','"')
lst=get("/scheme-list/all-funds"); time.sleep(2)
slugs=sorted({s for s in re.findall(r'"fund_slug":"([a-z0-9-]+)"',lst) if s.endswith("-regular-growth")})
schemes=[];prob=[]
for s in slugs:
    t=get("/scheme/"+s); time.sleep(2)
    m=re.search(r'"fund_title":"([^"]+)"',t)
    i=t.find('"lead_fund_manager"',m.start()) if m else -1
    if i<0: prob.append(s); continue
    lead=re.search(r'"name":"([^"]+)"',t[i:i+400]).group(1)
    j=t.find('"fund_managers"',i)
    names=re.findall(r'"__typename":"FundManager","name":"([^"]+)"',t[j:j+2500].split('"invest_button"')[0])
    title=re.sub(r' - Regular Plan$','',m.group(1))
    mg=[{"name":n,"since":None,"role":"Lead fund manager" if n==lead else None} for n in names]
    if lead not in names: mg.insert(0,{"name":lead,"since":None,"role":"Lead fund manager"})
    schemes.append({"scheme":title,"page":None,"managers":mg,"url":H+"/scheme/"+s})
json.dump({"house":"whiteoak","amc":"WhiteOak Capital Mutual Fund","schemes":schemes,"problems":prob},open(sys.argv[1],"w"),indent=1)
print(len(schemes),prob)
