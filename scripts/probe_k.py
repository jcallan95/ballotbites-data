import json,urllib.request
UA={"User-Agent":"Mozilla/5.0 (compatible; BallotBitesData/1.0)","accept":"application/json"}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30) as r: return json.load(r)
    except Exception as e: return {"_err":str(e)}
B="https://api.elections.kalshi.com/trade-api/v2/"
j=get(B+"markets?event_ticker=KXPRESSTATE-AR-28&limit=50"); print("AR",json.dumps(j)[:2500])
j=get(B+"events?series_ticker=KXPRESSTATE&limit=200&status=open"); ev=j.get("events",[]); print("events",len(ev),j.get("_err"),[e["event_ticker"] for e in ev][:70])
j=get(B+"markets?series_ticker=KXPRESSTATE&limit=1000&status=open"); ms=j.get("markets",[]); print("markets",len(ms),j.get("cursor"),j.get("_err"))
import collections; print(collections.Counter(m["event_ticker"] for m in ms).most_common(8)); print([ (m["event_ticker"],m["yes_sub_title"]) for m in ms if m["event_ticker"].split("-")[1] in ("ME","NE") or m["event_ticker"].count("-")>2][:12])
