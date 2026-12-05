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
                trades.append({"doc": f["doc"], "member": f["member"], "dist": f["dist"], "filed": f["filed"], "date": iso(r["date"]), "owner": r["owner"], "asset": asset, "ticker": tk.group(1) if tk else "", "kind": KEEP[ty.group(1)], "type": {"P": "buy", "S": "sell", "S (partial)": "sell_partial", "E": "exchange"}[r["type"]], "lo": r["lo"], "hi": r["hi"], **({"odd": 1} if iso(r["date"]) > iso(r["notified"]) else {})})
    live = set(f["doc"] for f in filings)
    trades = [t for t in trades if t["doc"] in live]
    trades.sort(key=lambda t: (t["date"], t["doc"]), reverse=True)
    json.dump({"updated": today.isoformat(), "source": "U.S. House of Representatives, Office of the Clerk (Periodic Transaction Reports)", "sourceUrl": "https://disclosures-clerk.house.gov/FinancialDisclosure", "docs": sorted(docs & live), "trades": trades}, open(OUT, "w"), separators=(",", ":"))
    print("trades", len(trades))
main()
