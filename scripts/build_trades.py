#!/usr/bin/env python3
"""Build data/trades.json: U.S. House Periodic Transaction Reports (STOCK Act) from the House Clerk.
Incremental: reuses already-parsed filings found in the existing output file; only new DocIDs are downloaded.
Usage: build_trades.py [out.json]   (needs `pdftotext` from poppler-utils)"""
import re, sys, json, subprocess, tempfile, os, datetime, urllib.request, concurrent.futures as cf
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/trades.json"
BASE = "https://disclosures-clerk.house.gov/public_disc/"
KEEP = {"ST": "stock", "OP": "option", "CT": "crypto"}
DAYS = 400
def fetch(url, retries=3):
    for i in range(retries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "BallotBites-data/1.0"}), timeout=60).read()
        except Exception as e:
            err = e
    raise err
def index(year):
    x = fetch(f"{BASE}financial-pdfs/{year}FD.xml").decode("utf-8-sig")
    out = []
    for m in re.findall(r"<Member>(.*?)</Member>", x, re.S):
        g = lambda t: (re.search(rf"<{t}>(.*?)</{t}>", m, re.S) or [None, ""])[1].strip()
        if g("FilingType") != "P": continue
        d = datetime.datetime.strptime(g("FilingDate"), "%m/%d/%Y").date()
        name = " ".join(p for p in (g("First"), g("Last"), g("Suffix")) if p)
        out.append({"doc": g("DocID"), "year": year, "member": name, "last": g("Last"), "dist": g("StateDst"), "filed": d.isoformat()})
    return out
ROW = re.compile(r"^\s*(?:(SP|DC|JT)\s{2,})?(.+?)\s{2,}(P|S \(partial\)|S|E)\s+(\d\d/\d\d/\d{4})\s+(\d\d/\d\d/\d{4})\s+(\$[\d,]+)(?:\s*-\s*(\$[\d,]+)?)?\s*$")
def money(s): return int(s.replace("$", "").replace(",", "")) if s else None
def parse(text):
    lines = text.splitlines(); rows = []; cur = None
    for ln in lines:
        m = ROW.match(ln)
        if m:
            if cur: rows.append(cur)
            cur = {"owner": m.group(1) or "", "asset": m.group(2).strip(), "type": m.group(3), "date": m.group(4), "notified": m.group(5), "lo": money(m.group(6)), "hi": money(m.group(7))}
            continue
        if cur is None: continue
        if re.match(r"^\s*F\s+S\s*:", ln) or "* For the complete" in ln or "Owner Asset" in ln or "Filing ID" in ln or re.match(r"^\s*I\s+(P|V)\s", ln):
            rows.append(cur); cur = None; continue
        if not ln.strip(): continue
        am = re.match(r"^\s{30,}(\$[\d,]+)\s*$", ln)
        if am:
            if cur["hi"] is None: cur["hi"] = money(am.group(1))
            continue
        am = re.search(r"\s{6,}(\$[\d,]+)\s*$", ln)
        left = ln[:am.start()] if am else ln
        if am and cur["hi"] is None: cur["hi"] = money(am.group(1))
        if left.strip() and not re.match(r"^\s*(S|D|L|C)\s+[A-Z]?\s*:", left) and len(left) - len(left.lstrip()) < 40:
            cur["asset"] += " " + left.strip()
    if cur: rows.append(cur)
    return rows
def process(f):
    try:
        pdf = fetch(f"{BASE}ptr-pdfs/{f['year']}/{f['doc']}.pdf")
    except Exception as e:
        return f, None
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as t: t.write(pdf); p = t.name
    try: text = subprocess.run(["pdftotext", "-layout", p, "-"], capture_output=True, text=True, timeout=60).stdout
    finally: os.unlink(p)
    return f, parse(text)

# ---------------- U.S. Senate (eFD) ----------------
import http.cookiejar, urllib.parse, html as _html
SEN = "https://efdsearch.senate.gov"
def senate_session():
    cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", "BallotBites-data/1.0")]
    h = op.open(SEN + "/search/home/", timeout=60).read().decode()
    tok = re.search(r'csrfmiddlewaretoken" value="([^"]+)', h).group(1)
    op.open(urllib.request.Request(SEN + "/search/home/", urllib.parse.urlencode({"csrfmiddlewaretoken": tok, "prohibition_agreement": "1"}).encode(), {"Referer": SEN + "/search/home/"}), timeout=60).read()
    csrf = [c.value for c in cj if c.name == "csrftoken"][0]
    return op, csrf
def senate_filings(op, csrf, cutoff):
    out, start = [], 0
    start_date = datetime.date.fromisoformat(cutoff).strftime("%m/%d/%Y") + " 00:00:00"
    while True:
        body = urllib.parse.urlencode({"start": start, "length": 100, "report_types": "[11]", "filer_types": "[]", "submitted_start_date": start_date, "submitted_end_date": "", "candidate_state": "", "senator_state": "", "office_id": "", "first_name": "", "last_name": "", "csrfmiddlewaretoken": csrf}).encode()
        r = json.loads(op.open(urllib.request.Request(SEN + "/search/report/data/", body, {"Referer": SEN + "/search/", "X-CSRFToken": csrf}), timeout=60).read())
        for first, last, name, link, filed in r["data"]:
            m = re.search(r'/search/view/ptr/([0-9a-f-]+)/', link)
            if not m: continue  # paper filings are scanned images; skipped
            d = datetime.datetime.strptime(filed, "%m/%d/%Y").date().isoformat()
            nm = re.sub(r"\s+", " ", first.strip() + " " + last.strip())
            out.append({"doc": "S-" + m.group(1), "uuid": m.group(1), "member": nm, "dist": "Senate", "filed": d})
        start += 100
        if start >= r["recordsFiltered"]: break
    return out
def strip(h): return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
def senate_parse(op, f):
    h = op.open(SEN + "/search/view/ptr/" + f["uuid"] + "/", timeout=60).read().decode()
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", h, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 8: continue
        n, date, owner, tick, asset, atype, typ, amount = [strip(x) if i != 4 else x for i, x in enumerate(tds[:8])]
        asset_main = strip(re.split(r"<div", asset, 1)[0]); at = strip(atype)
        kind = "stock" if at == "Stock" else "option" if at.startswith("Stock Option") or at == "Option" else "crypto" if "Crypto" in at else None
        if not kind: continue
        mt = {"Purchase": "buy", "Sale (Full)": "sell", "Sale (Partial)": "sell_partial", "Exchange": "exchange"}.get(typ)
        am = re.findall(r"\$([\d,]+)", amount)
        if not mt or not am: continue
        tk = "" if tick in ("--", "") else tick
        own = {"Self": "", "Spouse": "SP", "Joint": "JT", "Child": "DC"}.get(owner, "")
        iso = datetime.datetime.strptime(date, "%m/%d/%Y").date().isoformat()
        rows.append({"doc": f["doc"], "chamber": "senate", "member": f["member"], "dist": "Senate", "filed": f["filed"], "date": iso, "owner": own, "asset": asset_main, "ticker": tk, "kind": kind, "type": mt, "lo": money("$" + am[0]), "hi": money("$" + am[1]) if len(am) > 1 else None, **({"odd": 1} if iso > f["filed"] else {})})
    return rows

def main():
    old = json.load(open(OUT)) if os.path.exists(OUT) else {"docs": [], "trades": []}
    done = set(old["docs"]); today = datetime.date.today(); cutoff = (today - datetime.timedelta(days=DAYS)).isoformat()
    filings = [f for y in (today.year - 1, today.year) for f in index(y) if f["filed"] >= cutoff]
    todo = [f for f in filings if f["doc"] not in done]
    print("filings in window", len(filings), "new", len(todo))
    trades = [t for t in old["trades"] if t["filed"] >= cutoff]; docs = set(d for d in old["docs"])
    with cf.ThreadPoolExecutor(6) as ex:
        for f, rows in ex.map(process, todo):
            if rows is None: print("skip", f["doc"]); continue
            docs.add(f["doc"])
            for r in rows:
                tk = re.search(r"\(([A-Z0-9.\-/]{1,8})\)", r["asset"]); ty = re.search(r"\[([A-Z]{2})\]", r["asset"])
                if not ty or ty.group(1) not in KEEP: continue
                asset = re.sub(r"\s*\[[A-Z]{2}\]\s*", " ", re.sub(r"\s*\([A-Z0-9.\-/]{1,8}\)", "", r["asset"])).strip()
                iso = lambda s: datetime.datetime.strptime(s, "%m/%d/%Y").date().isoformat()
                trades.append({"doc": f["doc"], "chamber": "house", "member": f["member"], "dist": f["dist"], "filed": f["filed"], "date": iso(r["date"]), "owner": r["owner"], "asset": asset, "ticker": tk.group(1) if tk else "", "kind": KEEP[ty.group(1)], "type": {"P": "buy", "S": "sell", "S (partial)": "sell_partial", "E": "exchange"}[r["type"]], "lo": r["lo"], "hi": r["hi"], **({"odd": 1} if iso(r["date"]) > iso(r["notified"]) else {})})
    try:
        op, csrf = senate_session()
        sf = senate_filings(op, csrf, cutoff)
        print("senate filings", len(sf))
        for f in sf:
            filings.append(f)
            if f["doc"] in docs: continue
            try: trades.extend(senate_parse(op, f)); docs.add(f["doc"])
            except Exception as e: print("senate skip", f["doc"], e)
    except Exception as e:
        print("senate unavailable:", e)
        keep = set(d for d in old["docs"] if d.startswith("S-")); filings.extend({"doc": d} for d in keep)
    live = set(f["doc"] for f in filings)
    trades = [t for t in trades if t["doc"] in live]
    trades.sort(key=lambda t: (t["date"], t["doc"]), reverse=True)
    json.dump({"updated": today.isoformat(), "source": "U.S. House Clerk and U.S. Senate Office of Public Records (Periodic Transaction Reports)", "sourceUrl": "https://disclosures-clerk.house.gov/FinancialDisclosure", "sourceUrl2": "https://efdsearch.senate.gov/search/", "docs": sorted(docs & live), "trades": trades}, open(OUT, "w"), separators=(",", ":"))
    print("trades", len(trades))
main()
