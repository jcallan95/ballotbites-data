import json,urllib.request
UA={"User-Agent":"Mozilla/5.0 (compatible; BallotBitesData/1.0)","accept":"application/json"}
j=json.load(urllib.request.urlopen(urllib.request.Request("https://api.elections.kalshi.com/trade-api/v2/markets?event_ticker=KXPRESSTATE-FL-28&limit=50",headers=UA),timeout=30))
for m in j["markets"]:
    print({k:m.get(k) for k in ("ticker","status","last_price_dollars","previous_price_dollars","yes_bid_dollars","yes_ask_dollars","no_bid_dollars","no_ask_dollars","volume_fp","open_interest_fp","yes_sub_title")})
j=json.load(urllib.request.urlopen(urllib.request.Request("https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXPRESSTATE&status=open&limit=1000",headers=UA),timeout=30))
z=[(m["ticker"],m["last_price_dollars"],m["yes_bid_dollars"],m["yes_ask_dollars"]) for m in j["markets"] if float(m["last_price_dollars"] or 0)==0]
print("zero-last",len(z),z[:12])
