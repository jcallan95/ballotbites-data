import json, sys
sys.path.insert(0,'scripts')
import build_sports as b
for sl in ["fifa.friendly.w","fifa.friendly"]:
    j=b.get("https://site.api.espn.com/apis/site/v2/sports/soccer/%s/teams?limit=500"%sl) or {}
    ts=[t["team"] for s in j.get("sports",[]) for l in s.get("leagues",[]) for t in l.get("teams",[])]
    print(sl,"teams",len(ts))
    for t in ts:
        if t["displayName"].startswith("United States"):
            print(" found",t["id"],t["displayName"])
            for lg in ["fifa.friendly.w","fifa.friendly"]:
              s=b.get("https://site.api.espn.com/apis/site/v2/sports/soccer/%s/teams/%s/schedule"%(lg,t["id"])) or {}
              ev=s.get("events",[]); print("  sched",lg,len(ev),[(e["date"][:10],e["name"],[c.get("score",{}).get("displayValue") if isinstance(c.get("score"),dict) else c.get("score") for c in e["competitions"][0]["competitors"]],e.get("seasonType",{}).get("name")) for e in ev][-6:])
