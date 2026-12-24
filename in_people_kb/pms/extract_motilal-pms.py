"""Re-run: python3 -I extract_motilal-pms.py  (reads PDFs in files/motilal-pms/, writes motilal-pms.json).
Layout: page 3 text lists all scrip names, then all weights; then sector names, then weights. Metadata hand-entered below.

4-page layout (September 2026 onwards): python3 -I extract_motilal-pms.py PDF_DIR OUT.json
Tables are read by position on page 3; dates and portfolio actions from the text. Names, inception and managers are in NEW."""
import pymupdf, json, re, os, sys, datetime
D=os.path.dirname(os.path.abspath(__file__)); F=D+"/files/motilal-pms/"
BASE="https://www.motilaloswalmf.com/content/dam/motilal-mf/downloads/pms/leafletsbrochures/2026/jan/"
def tbl(pdf):
    t=pymupdf.open(F+pdf)[2].get_text().split("\n")
    hdr={"Holdings & Sectoral Allocation","Scrip Name","(%) Holding","Sector","(%) Allocation"}
    end=t.index("Fund Details")
    t=[x for x in t[:end] if x and x not in hdr]
    num=lambda x: re.fullmatch(r"\d+\.\d",x) is not None
    runs=[];
    for x in t:
        if runs and num(x)==runs[-1][0]: runs[-1][1].append(x)
        else: runs.append((num(x),[x]))
    assert [r[0] for r in runs]==[False,True,False,True],[(r[0],len(r[1])) for r in runs]
    (_,hn),(_,hw),(_,sn),(_,sw)=runs
    assert len(hn)==len(hw) and len(sn)==len(sw)
    return ([{"company":n,"weight":float(v)} for n,v in zip(hn,hw)],[{"name":n,"weight":float(v)} for n,v in zip(sn,sw)])
# file -> (name, inception as printed on page 1, style, fund managers as printed on page 1, url file name)
NEW={
 "mid-to-mega-strategy.pdf":("Motilal Oswal Mid to Mega Strategy","2019-12-24","Invests predominantly in midcap stocks of India's emerging businesses, bottom-up, for earnings growth and re-rating",["Vaibhav Agarwal","Dhaval Mehta","Aadesh Mehta"],"Mid to Mega Strategy"),
 "india-growth-fund.pdf":("Motilal Oswal India Growth Strategy","2023-11-01","Long-term capital appreciation from equity across market capitalisation",["Vaibhav Agarwal","Dhaval Mehta","Aadesh Mehta"],"India Growth Fund"),
 "value-migration-strategy.pdf":("Motilal Oswal Value Migration Strategy","2003-02-18","Long-term compounding from good businesses benefiting from value migration",["Vaibhav Agarwal","Abhishek Anand","Dhaval Mehta"],"Value Migration Strategy"),
 "founders-portfolio.pdf":("Motilal Oswal Founders Strategy","2023-03-16","Long-term capital appreciation from founder-driven businesses across market capitalisation",["Vaibhav Agarwal","Abhishek Anand","Dhaval Mehta"],"Founders Portfolio"),
 "ntdop-strategy.pdf":("Motilal Oswal Next Trillion Dollar Opportunity Strategy","2007-08-03","Stocks from sectors that can benefit from the next trillion dollar of GDP growth, across market capitalisation",["Vaibhav Agrawal","Dhaval Mehta","Aadesh Mehta"],"NTDOP Strategy"),
 "ethical-strategy.pdf":("Motilal Oswal Ethical Strategy","2021-06-08","Medium to long-term capital gains from equity across market capitalisation under ethical screens",["Vaibhav Agrawal"],"Ethical Strategy"),
 "multifactor-equity-strategy.pdf":("Motilal Oswal Multifactor Equity Strategy","2021-05-06","Factor-based (quality, value, low volatility, momentum) investing across market capitalisation",["Sankarnarayanan Krishnan"],"Multifactor Equity Strategy"),
}

def lines(page):
    return [(pymupdf.Rect(l["bbox"])," ".join("".join(s["text"] for s in l["spans"]).split()))
            for b in page.get_text("dict")["blocks"] for l in b.get("lines",[]) if "".join(s["text"] for s in l["spans"]).strip()]

def table(ls,title):
    h=[r for r,t in ls if t==title]; assert len(h)==1,(title,len(h)); h=h[0]
    yc=lambda r:(r.y0+r.y1)/2
    pc=min((r for r,t in ls if t in ("(%)","(%) Allocation") and abs(yc(r)-yc(h))<6 and r.x0>h.x1),key=lambda r:r.x0)
    px=(pc.x0+pc.x1)/2
    nums={yc(r):float(t) for r,t in ls if re.fullmatch(r"\d+\.\d",t) and abs((r.x0+r.x1)/2-px)<15 and r.y0>h.y1}
    rows=[]; last=yc(h)
    for r,t in sorted((x for x in ls if h.x0-10<x[0].x0<h.x0+30 and x[0].y0>h.y1),key=lambda x:x[0].y0):
        w=[v for y,v in nums.items() if abs(y-yc(r))<5]
        if not w or yc(r)-last>45: break
        assert len(w)==1,(t,w); rows.append((t,w[0])); last=yc(r)
    assert rows and len(rows)==len([y for y in nums if yc(h)<y<=last+5]),(title,len(rows))
    return rows

def action(doc,label):
    for page in doc:
        ls=lines(page)
        for r,t in ls:
            if t.startswith(label):
                v=t[len(label):].lstrip(": ")
                if not v:
                    v=" ".join(u for q,u in sorted(ls,key=lambda x:x[0].y0) if q.x0>r.x1 and abs((q.y0+q.y1-r.y0-r.y1)/2)<=14)
                assert v,(label,"empty")
                return [] if v in ("NA","Nil") else [x.strip() for x in v.split(",") if x.strip()]
    return None

def new_layout(folder,out_path):
    iso=lambda d,m,y:datetime.datetime.strptime(f"{d} {m} {y}","%d %B %Y").date().isoformat()
    res={"firm":"motilal-pms","firm_name":"Motilal Oswal Asset Management (PMS)","people":["vaibhav-agrawal"],
         "extracted_on":datetime.date.today().isoformat(),"blocked_hosts":[],
         "listing_page":"https://www.motilaloswalamc.com/pms/downloads/leaflets-brochures","strategies":[]}
    failed=[]
    for f,(name,inception,style,pms,urlname) in NEW.items():
        try:
            doc=pymupdf.open(os.path.join(folder,f))
            month=re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December) (20\d\d)\b",doc[0].get_text())
            mon=datetime.datetime.strptime(month.group(0),"%B %Y").strftime("%Y-%m")
            text=" ".join(" ".join(p.get_text() for p in doc).split())
            dates={iso(*m) for m in re.findall(r"Data as on (\d+)(?:st|nd|rd|th) (\w+) (20\d\d)",text)}
            assert len(dates)==1,dates
            asof=dates.pop(); assert asof.startswith(mon),(asof,mon)
            ls=lines(doc[2])
            hold=table(ls,"Scrip Name"); sec=table(ls,"Sector")
            caps=[float(t[:-1]) for r,t in ls if re.fullmatch(r"\d+\.\d%",t) and r.y0>next(q.y0 for q,u in ls if u=="Market Cap Breakup")]
            assert len(caps)==3,caps   # pie labels run clockwise: large, mid, small
            cash=dict(sec).get("Cash & Cash Equivalent")
            top10=any(t.startswith("Portfolio Top 10") for r,t in ls)
            total=sum(w for _,w in hold)+(cash or 0)
            assert top10 or abs(total-100)<1,("weights",total)
            cap=dict(zip(("large","mid","small"),caps))
            if cash is not None: cap["cash"]=cash
            assert abs(sum(cap.values())-100)<1,cap
            url="https://www.motilaloswalmf.com/content/dam/motilal-mf/downloads/pms/leafletsbrochures/%s/%s/Motilal%%20Oswal%%20%s.pdf"%(
                "2026","oct",urlname.replace(" ","%20"))
            res["strategies"].append({"name":name,"kind":"pms","factsheet_month":mon,"holdings_as_on":asof,"performance_as_on":asof,
                "inception":inception,"style":style,"portfolio_managers":pms,"market_cap":cap,
                "sectors":[{"name":n,"weight":w} for n,w in sec],"holdings":[{"company":n,"weight":w} for n,w in hold],
                "holdings_count_printed":"top 10" if top10 else "full table (all holdings)",
                "new_entrants":action(doc,"Companies Added"),"exits":action(doc,"Companies Exited"),
                "source":{"title":f"{name} one-pager, {month.group(0)} (data as on {asof})","url":url}})
        except Exception as e:
            failed.append(f"{f}: {type(e).__name__} {e}")
    res["notes"]=("Read by script from the text layer (page 3 tables by position). Files are listed under leafletsbrochures/2026/oct "
                  "(published 16 Oct 2026). " + ("Not extracted: "+"; ".join(failed) if failed else "All files parsed."))
    json.dump(res,open(out_path,"w"),indent=1,ensure_ascii=False)
    for s in res["strategies"]:
        print(s["name"],s["holdings_as_on"],len(s["holdings"]),s["holdings_count_printed"],"+",s["new_entrants"],"-",s["exits"])
    if failed: print("FAILED",failed)

if len(sys.argv)>1:
    new_layout(sys.argv[1],sys.argv[2]); sys.exit()
common=dict(kind="pms",factsheet_month="2026-01",holdings_as_on="2025-12-31",performance_as_on="2025-12-31",
 holdings_count_printed="full table (all holdings)")
out={"firm":"motilal-pms","firm_name":"Motilal Oswal Asset Management (PMS)","people":["vaibhav-agrawal"],"extracted_on":"2026-12-02",
 "blocked_hosts":[],"listing_page":"https://www.motilaloswalmf.com/downloads","strategies":[]}
h,s=tbl("47ddb-motilal-oswal-mid-to-mega-strategy-one-pager.pdf")
out["strategies"].append(dict(common,name="Motilal Oswal Mid to Mega Strategy",inception="2019-12-24",
 style="Invests predominantly in midcap stocks (101st-400th by market cap) of India's emerging businesses, bottom-up, for earnings growth and re-rating",
 portfolio_managers=["Madangopal Ramu","Vaibhav Agrawal"],market_cap={"large":19.3,"mid":41.5,"small":37.1,"cash":2.1},
 sectors=s,holdings=h,new_entrants=["Shriram Finance","Interglobe Aviation","Swiggy","Kaynes Technology"],
 exits=["Bharti Airtel Partly Paid","PG Electroplast"],
 source={"title":"Motilal Oswal Mid to Mega Strategy one-pager, January 2026 (data as on 31 Dec 2025)","url":BASE+"47ddb-motilal-oswal-mid-to-mega-strategy-one-pager.pdf"}))
h,s=tbl("39c25-motilal-oswal-india-growth-fund-one-pager.pdf")
out["strategies"].append(dict(common,name="Motilal Oswal India Growth Strategy",inception="2023-11-01",
 style="Active bottom-up, benchmark-agnostic concentrated portfolio of high-conviction ideas across market caps using QGLP philosophy",
 portfolio_managers=["Vaibhav Agrawal"],market_cap={"large":5.6,"mid":48.8,"small":43.6,"cash":2.0},
 sectors=s,holdings=h,new_entrants=["Birlasoft","Angel One"],exits=[],
 source={"title":"Motilal Oswal India Growth Strategy one-pager, January 2026 (data as on 31 Dec 2025)","url":BASE+"39c25-motilal-oswal-india-growth-fund-one-pager.pdf"}))
out["notes"]=("Read by script from text layer, verified against rendered page images. Newest documents reachable are the January 2026 one-pagers "
 "(old CMS URLs 301 to /content/dam/.../pms/leafletsbrochures/2026/jan/); they are ~11 months old as of extraction. The listing of current PMS one-pagers "
 "could not be found on www.motilaloswalmf.com (/downloads and sitemap list no PMS documents; /pms* paths 404); PMS pages likely live on pms.motilaloswalmf.com, which is not allowed and was not fetched. "
 "India Growth page 1 says 'Data as on 30th November 2025' but footer and rationale say 31 Dec 2025; 31 Dec used. Weights printed are full portfolios (22 and 31 names), 'Exits: Nil' for India Growth recorded as []. "
 "Other strategies (Value Migration, NTDOP, Founders, Business Advantage, Ethical, etc.) not retrieved: no links discoverable on allowed host. Weights in Mid to Mega sum to 100.2 incl. cash 2.1 due to rounding; sectors printed as listed.")
json.dump(out,open(D+"/motilal-pms.json","w"),indent=1,ensure_ascii=False)
