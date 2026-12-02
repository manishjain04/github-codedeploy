"""Re-run: python3 -I extract_motilal-pms.py  (reads PDFs in files/motilal-pms/, writes motilal-pms.json).
Layout: page 3 text lists all scrip names, then all weights; then sector names, then weights. Metadata hand-entered below."""
import pymupdf, json, re, os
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
