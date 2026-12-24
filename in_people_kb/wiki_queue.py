"""Serial Wikipedia lookups, one request per person (search + intro text together).
Paces at GAP seconds, honours Retry-After, never caches a failure, gives up after 5 refusals in a row.
Usage: wiki_queue.py people.json OUTDIR"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
UA = "fund-register-recheck/1.0 (research script; one request at a time)"
GAP = 35.0
last = [0.0]

def get(url):
    """-> (data, None) or (None, reason). Retries a 429 up to 3 times, waiting what the server asks."""
    for attempt in range(4):
        wait = GAP - (time.time() - last[0])
        if wait > 0: time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                last[0] = time.time(); return json.loads(r.read()), None
        except urllib.error.HTTPError as e:
            last[0] = time.time()
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                time.sleep((int(ra) if ra and ra.isdigit() else 60) + 10); continue
            return None, f"http {e.code}"
        except Exception as e:
            last[0] = time.time(); return None, str(e)[:80]
    return None, "429 after retries"

def main(src, out):
    os.makedirs(out, exist_ok=True); refused = 0
    for p in json.load(open(src)):
        f = os.path.join(out, p["slug"] + ".json")
        if os.path.exists(f): continue
        q = urllib.parse.quote(p["query"])
        d, err = get("https://en.wikipedia.org/w/api.php?action=query&generator=search&gsrsearch=" + q +
                     "&gsrlimit=2&prop=extracts|info&exintro=1&explaintext=1&exlimit=2&inprop=url&redirects=1&format=json")
        if err:
            refused += 1; print(p["slug"], "FAILED", err, flush=True)
            if refused >= 5: print("stopping: refused 5 times in a row", flush=True); return 1
            continue
        refused = 0
        pages = sorted((d.get("query", {}).get("pages") or {}).values(), key=lambda x: x.get("index", 9))
        rec = {"slug": p["slug"], "name": p["name"], "query": p["query"],
               "pages": [{"title": g.get("title"), "url": g.get("fullurl"), "touched": g.get("touched"), "extract": g.get("extract")} for g in pages]}
        json.dump(rec, open(f, "w"), indent=1, ensure_ascii=False)
        print(p["slug"], [g.get("title") for g in pages], flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
