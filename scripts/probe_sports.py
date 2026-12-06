import json, urllib.request, datetime, sys
UA={"User-Agent":"Mozilla/5.0 (compatible; BallotBitesData/1.0)"}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30) as r: return json.load(r)
    except Exception as e: return {"_err":str(e)}
sports=["soccer","hockey","basketball","baseball","rugby","volleyball","tennis","golf","racing","mma","boxing","cricket","lacrosse","field-hockey","water-polo","rugby-league","softball","olympics"]
KEY=("olympic","world","fifa","concacaf","nations","friendly","fiba","iihf","usa","u.s.","national","she believes","gold cup","davis","billie","ryder","presidents","solheim","pan am","wbc","classic")
out={}
for sp in sports:
    d=get("https://sports.core.api.espn.com/v2/sports/%s/leagues?limit=500"%sp)
    if "_err" in d: print(sp,"ERR",d["_err"]);continue
    items=d.get("items",[]); print(sp,"leagues:",len(items))
    for it in items:
        ref=it.get("$ref","")
        slug=ref.split("/leagues/")[-1].split("?")[0]
        if any(k in slug.lower() for k in ("fifa","concacaf","olympic","world","friendly","nations","usa","fiba","iihf","wbc","intl","international","gold","cup","she")):
            out.setdefault(sp,[]).append(slug)
print(json.dumps(out,indent=0))
# scan scoreboards for USA in a window
today=datetime.date.today()
rng="%s-%s"%((today-datetime.timedelta(days=3)).strftime("%Y%m%d"),(today+datetime.timedelta(days=8)).strftime("%Y%m%d"))
for sp,slugs in out.items():
    for sl in slugs:
        d=get("https://site.api.espn.com/apis/site/v2/sports/%s/%s/scoreboard?dates=%s&limit=300"%(sp,sl,rng))
        ev=d.get("events",[]) if isinstance(d,dict) else []
        us=[e for e in ev if any(("USA" in (c["team"].get("abbreviation","")+c["team"].get("displayName","")) or "United States" in c["team"].get("displayName","")) for comp in e.get("competitions",[]) for c in comp.get("competitors",[]) if "team" in c)]
        if ev: print("SB",sp,sl,len(ev),"usa:",len(us),[e.get("shortName") for e in us][:5])
