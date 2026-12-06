import json, urllib.request, datetime
UA={"User-Agent":"Mozilla/5.0 (compatible; BallotBitesData/1.0)"}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30) as r: return json.load(r)
    except Exception as e: return {"_err":str(e)}
t=datetime.date.today()
for d in ["%s"%(t-datetime.timedelta(days=1)).strftime("%Y%m%d"), "%s-%s"%((t-datetime.timedelta(days=1)).strftime("%Y%m%d"),(t+datetime.timedelta(days=7)).strftime("%Y%m%d"))]:
  for sl in ["fifa.friendly.w","fifa.friendly","concacaf.w.gold"]:
    u="https://site.api.espn.com/apis/site/v2/sports/soccer/%s/scoreboard?dates=%s"%(sl,d)
    j=get(u); print("URL",u); print(" keys",list(j)[:8],"err",j.get("_err"),"events",[(e["shortName"],e["date"],e["status"]["type"]["state"]) for e in j.get("events",[])][:6])
j=get("https://site.api.espn.com/apis/site/v2/sports/soccer/fifa.friendly.w/scoreboard?dates=%s"%(t-datetime.timedelta(days=1)).strftime("%Y%m%d"))
if j.get("events"): print(json.dumps(j["events"][0])[:2500])
