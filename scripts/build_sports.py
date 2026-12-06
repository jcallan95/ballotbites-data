#!/usr/bin/env python3
"""Build sports.json: games involving USA national teams (yesterday's results, today and the next week).
Source: ESPN public scoreboard JSON, one request per league per day. Only national teams named
"United States"/"USA" are kept; club and college leagues are skipped. Run every few hours."""
import json, sys, re, time, datetime, urllib.request, concurrent.futures as cf
UA = {"User-Agent": "Mozilla/5.0 (compatible; BallotBitesData/1.0)"}
SPORTS = {"soccer": "Soccer", "hockey": "Hockey", "basketball": "Basketball", "baseball": "Baseball", "rugby": "Rugby",
          "volleyball": "Volleyball", "lacrosse": "Lacrosse", "field-hockey": "Field hockey", "water-polo": "Water polo",
          "rugby-league": "Rugby league", "golf": "Golf", "tennis": "Tennis", "cricket": "Cricket", "mma": "MMA",
          "softball": "Softball", "olympics": "Olympics", "racing": "Racing"}
# soccer: national-team competitions only (skip domestic leagues and club cups)
SOCCER_SKIP = re.compile(r"(champions|leagues\.cup|cwc|intercontinental|club\.|central\.american|^usa\.|^eng\.|^esp\.|^ita\.|^fra\.|^ger\.|^ned\.|^ksa\.|^chi\.|super_?cup|^uefa\.(?!nations)|^afc\.cup|^caf\.|^campeones|nonfifa|pinatar|emirates|world_challenge|arnold|gulf_cup|\.ncaa\.)")
NON_SOCCER_SKIP = re.compile(r"(^nba|^wnba|^mlb|^nhl|^nfl|ncaa|college|^pga|^lpga|^ufc|g-league|summer|^mlb|nascar|indy|f1|formula|^atp|^wta)")
USA = re.compile(r"^(USA|United States)(\s|$)")
def get(u, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r: return json.load(r)
        except Exception as e:
            err = e
            if "400" in str(e) or "404" in str(e): return None
            time.sleep(2 * (i + 1))
    print("fail", u, err, file=sys.stderr); return None
def leagues():
    out = []
    for sp in SPORTS:
        d = get("https://sports.core.api.espn.com/v2/sports/%s/leagues?limit=500" % sp)
        if not d: continue
        for it in d.get("items", []):
            sl = it.get("$ref", "").split("/leagues/")[-1].split("?")[0]
            if not sl: continue
            if sp == "soccer":
                if SOCCER_SKIP.search(sl) or not re.match(r"(fifa|concacaf|uefa\.nations)", sl): continue
            elif NON_SOCCER_SKIP.search(sl): continue
            out.append((sp, sl))
    return out
def usa_team(c):
    t = c.get("team") or {}
    return bool(USA.match(t.get("displayName", "") or "")) or (t.get("abbreviation") == "USA")
def main(outfn):
    today = datetime.datetime.now(datetime.timezone.utc).date()
    days = [(today + datetime.timedelta(days=n)).strftime("%Y%m%d") for n in range(-2, 10)]
    lg = leagues(); print("leagues", len(lg))
    jobs = [(sp, sl, d) for sp, sl in lg for d in days]
    games = {}
    def run(j):
        sp, sl, d = j
        return j, get("https://site.api.espn.com/apis/site/v2/sports/%s/%s/scoreboard?dates=%s" % (sp, sl, d))
    with cf.ThreadPoolExecutor(8) as ex:
        for (sp, sl, d), data in ex.map(run, jobs):
            if not data: continue
            lname = ((data.get("leagues") or [{}])[0]).get("name") or sl
            for e in data.get("events", []):
                for comp in e.get("competitions", [])[:1]:
                    cs = comp.get("competitors", [])
                    if not any(usa_team(c) for c in cs): continue
                    st = (comp.get("status") or e.get("status") or {}).get("type", {})
                    def side(c):
                        t = c.get("team") or {}
                        return {"name": t.get("displayName", ""), "abbr": t.get("abbreviation", ""), "score": c.get("score") if c.get("score") not in (None, "") else None,
                                "winner": bool(c.get("winner")), "usa": usa_team(c)}
                    cs = sorted(cs, key=lambda c: 0 if c.get("homeAway") == "away" else 1)
                    link = ""
                    for l in e.get("links", []):
                        if "summary" in (l.get("rel") or []) or "gamecast" in (l.get("rel") or []): link = l.get("href", ""); break
                    games[e["id"]] = {"id": e["id"], "sport": SPORTS[sp], "league": lname, "note": comp.get("altGameNote") or "",
                        "start": e.get("date"), "state": st.get("state", "pre"), "status": st.get("shortDetail") or st.get("description") or "",
                        "teams": [side(c) for c in cs], "venue": ((comp.get("venue") or {}).get("fullName") or ""),
                        "city": ((comp.get("venue") or {}).get("address") or {}).get("city", ""),
                        "tv": ", ".join(sorted({b.get("names", [""])[0] if isinstance(b.get("names"), list) and b.get("names") else "" for b in comp.get("geoBroadcasts", []) if b} - {""})) or "",
                        "url": link}
    gl = sorted(games.values(), key=lambda g: g["start"] or "")
    out = {"updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": "ESPN", "sourceUrl": "https://www.espn.com/", "games": gl}
    if not gl: print("no USA games found in window")
    json.dump(out, open(outfn, "w"), indent=1)
    print("games", len(gl), [(g["sport"], g["start"][:10], " v ".join(t["abbr"] for t in g["teams"])) for g in gl][:30])
if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else "data/sports.json")
