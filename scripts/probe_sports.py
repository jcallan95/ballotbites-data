import json, sys, datetime
sys.path.insert(0,'scripts')
import build_sports as b
for sl in ["fifa.friendly.w","fifa.friendly","fifa.shebelieves","concacaf.w.gold"]:
  for d in ["20261204","20261205","20261206"]:
    j=b.get("https://site.api.espn.com/apis/site/v2/sports/soccer/%s/scoreboard?dates=%s"%(sl,d)) or {}
    ev=j.get("events",[]); print(sl,d,len(ev),[e["name"] for e in ev if "Mexico" in e["name"] or "United" in e["name"]])
    if len(ev)>=100: print("  AT LIMIT")
j=b.get("https://site.api.espn.com/apis/site/v2/sports/soccer/fifa.friendly.w/scoreboard?dates=20261205&limit=500") or {}
print("limit500",len(j.get("events",[])),[e["name"] for e in j.get("events",[]) if "Mexico" in e["name"] or "United" in e["name"]])
