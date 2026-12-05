#!/usr/bin/env python3
"""Build data/vitals.json (America's Vital Signs) from FRED public CSVs.
Series are reduced to monthly points; inflation and wage growth are year-over-year % changes
computed here from the published index / level. Run daily."""
import csv, io, json, sys, urllib.request, datetime, collections
BASE = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
def get(sid):
    import time
    last = None
    for attempt in range(6):
        try:
            req = urllib.request.Request(BASE + sid, headers={"User-Agent": "Mozilla/5.0 (compatible; BallotBitesData/1.0)"})
            with urllib.request.urlopen(req, timeout=120) as r:
                rows = list(csv.reader(io.StringIO(r.read().decode())))[1:]
            break
        except Exception as e:
            last = e; time.sleep(5 * (attempt + 1))
    else:
        raise last
    return [(d, float(v)) for d, v in rows if v not in (".", "")]
def monthly(pts):
    m = collections.OrderedDict()
    for d, v in pts: m.setdefault(d[:7], []).append(v)
    return [(k, sum(v) / len(v)) for k, v in m.items()]
def yoy(pts):
    d = dict(pts); out = []
    for k, v in pts:
        y, mo = k.split("-"); p = d.get("%d-%s" % (int(y) - 1, mo))
        if p: out.append((k, (v / p - 1) * 100))
    return out
def latest_exact(pts): return pts[-1]
def ind(id_, pts, unit, dec, src_name, src_url, latest=None, since="1990-01"):
    s = [(k, round(v, 3)) for k, v in pts if k >= since]
    lt = latest or s[-1]
    yr = lt[0].split("-"); prev = dict(s).get("%d-%s" % (int(yr[0]) - 1, yr[1]))
    return {"id": id_, "unit": unit, "decimals": dec, "latest": {"date": lt[0], "value": round(lt[1], 3)},
            "yearAgo": prev, "source": src_name, "sourceUrl": src_url, "series": s}
cpi = get("CPIAUCSL"); gas = get("GASREGW"); hp = get("MSPUS"); mort = get("MORTGAGE30US"); wage = get("CES0500000003"); un = get("UNRATE")
gas_m = monthly(gas); mort_m = monthly(mort)
hp_m = [(d[:7], v) for d, v in hp]
out = {
 "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
 "indicators": [
  ind("inflation", yoy(monthly(cpi)), "%", 1, "U.S. Bureau of Labor Statistics (CPI-U, all items), via FRED", "https://fred.stlouisfed.org/series/CPIAUCSL", since="1960-01"),
  ind("gas", gas_m, "$", 2, "U.S. Energy Information Administration (regular gasoline, weekly U.S. average), via FRED", "https://fred.stlouisfed.org/series/GASREGW", latest=(gas[-1][0], gas[-1][1])),
  ind("housing", hp_m, "$", 0, "U.S. Census Bureau & HUD (median sales price of houses sold, quarterly), via FRED", "https://fred.stlouisfed.org/series/MSPUS", since="1963-01"),
  ind("mortgage", mort_m, "%", 2, "Freddie Mac (30-year fixed-rate average, weekly), via FRED", "https://fred.stlouisfed.org/series/MORTGAGE30US", latest=(mort[-1][0], mort[-1][1]), since="1971-01"),
  ind("wages", yoy(monthly(wage)), "%", 1, "U.S. Bureau of Labor Statistics (average hourly earnings, private employees), via FRED", "https://fred.stlouisfed.org/series/CES0500000003", since="2007-01"),
  ind("unemployment", monthly(un), "%", 1, "U.S. Bureau of Labor Statistics (unemployment rate), via FRED", "https://fred.stlouisfed.org/series/UNRATE", since="1948-01"),
 ]}
# keep exact daily date for weekly series
out["indicators"][1]["latest"]["date"] = gas[-1][0]; out["indicators"][3]["latest"]["date"] = mort[-1][0]
# year-ago for weekly series: value from ~52 weeks before
for i, s in ((1, gas), (3, mort)): out["indicators"][i]["yearAgo"] = round(s[-53][1], 3) if len(s) > 53 else None
dest = sys.argv[1] if len(sys.argv) > 1 else "data/vitals.json"
json.dump(out, open(dest, "w"), separators=(",", ":"))
for i in out["indicators"]: print(i["id"], i["latest"], i["yearAgo"], len(i["series"]))
