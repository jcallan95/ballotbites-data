#!/usr/bin/env python3
"""Build data/officials.json (current members of Congress, governors, Cabinet).
Sources: unitedstates/congress-legislators (public domain), Wikipedia's list of governors (NGA roster), whitehouse.gov Cabinet page.
Usage: build_officials.py [out.json]   (needs PyYAML)"""
import time, re, sys, json, html, datetime, urllib.request, urllib.parse
import yaml
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/officials.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; BallotBitesData/1.0)"}
def get(url, tries=3):
    ua = {"User-Agent": "BallotBites-data/1.0"} if "wikipedia" in url else UA
    for i in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(15 * (i + 1))
    raise err
PARTY = {"Democrat": "Democratic", "Republican": "Republican", "Independent": "Independent", "Libertarian": "Libertarian"}
def congress():
    ys = yaml.safe_load(get("https://raw.githubusercontent.com/unitedstates/congress-legislators/main/legislators-current.yaml"))
    out = []
    for p in ys:
        terms = p["terms"]; cur = terms[-1]
        same = [t for t in terms if t["type"] == cur["type"]]
        first_any = min(t["start"] for t in terms); first_chamber = min(t["start"] for t in same)
        n = p["name"]
        out.append({"id": p["id"]["bioguide"], "name": n.get("official_full") or (n["first"] + " " + n["last"]), "last": n["last"], "party": PARTY.get(cur.get("party"), cur.get("party")),
                    "chamber": "senate" if cur["type"] == "sen" else "house", "state": cur["state"], "district": cur.get("district") if cur["type"] == "rep" else None,
                    "class": cur.get("class"), "termStart": str(cur["start"]), "termEnd": str(cur["end"]), "sinceChamber": str(first_chamber), "sinceCongress": str(first_any), "url": cur.get("url", "")})
    return out
STATES = {"Alabama":"AL","Alaska":"AK","Arizona":"AZ","Arkansas":"AR","California":"CA","Colorado":"CO","Connecticut":"CT","Delaware":"DE","Florida":"FL","Georgia":"GA","Hawaii":"HI","Idaho":"ID","Illinois":"IL","Indiana":"IN","Iowa":"IA","Kansas":"KS","Kentucky":"KY","Louisiana":"LA","Maine":"ME","Maryland":"MD","Massachusetts":"MA","Michigan":"MI","Minnesota":"MN","Mississippi":"MS","Missouri":"MO","Montana":"MT","Nebraska":"NE","Nevada":"NV","New Hampshire":"NH","New Jersey":"NJ","New Mexico":"NM","New York":"NY","North Carolina":"NC","North Dakota":"ND","Ohio":"OH","Oklahoma":"OK","Oregon":"OR","Pennsylvania":"PA","Rhode Island":"RI","South Carolina":"SC","South Dakota":"SD","Tennessee":"TN","Texas":"TX","Utah":"UT","Vermont":"VT","Virginia":"VA","Washington":"WA","West Virginia":"WV","Wisconsin":"WI","Wyoming":"WY"}
def clean(s):
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{sortname\|([^|}]*)\|([^|}]*)[^}]*\}\}", r"\1 \2", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    return re.sub(r"\s+", " ", html.unescape(s.replace("<hr />", "; "))).strip()
def governors():
    import os
    if os.environ.get("GOV_WT"): w = open(os.environ["GOV_WT"]).read()
    else: w = json.loads(get("https://en.wikipedia.org/w/api.php?action=parse&page=List_of_current_United_States_governors&prop=wikitext&format=json"))["parse"]["wikitext"]["*"]
    w = w[w.index('{| class="wikitable sortable'):]
    out = []
    for row in w.split("\n|-")[1:]:
        m = re.search(r"\[\[Governor of ([A-Za-z ]+)\|", row)
        if not m or m.group(1) not in STATES: continue
        lines = [l for l in row.split("\n")]
        name = None; party = None; start = None; end = None
        for k, l in enumerate(lines):
            if l.startswith("! scope=\"row\"") and name is None: name = clean(re.sub(r"^! scope=\"row\" \| ?", "", l))
            if "{{party color|" in l and party is None:
                pc = re.search(r"party color\|([A-Za-z]+)", l); party = None if not pc else ("Democratic" if pc.group(1).startswith(("Democratic", "Minnesota")) else "Republican" if pc.group(1).startswith("Republican") else "Independent" if pc.group(1).startswith("Independent") else pc.group(1))
            dm = re.search(r"\{\{dts\|(\d{4})\|(\d{1,2})\|(\d{1,2})", l)
            if dm and start is None:
                start = "%s-%02d-%02d" % (dm.group(1), int(dm.group(2)), int(dm.group(3)))
                nxt = lines[k + 1] if k + 1 < len(lines) else ""
                end = re.sub(r"\{\{refn.*", "", clean(nxt.lstrip("|"))).strip() if nxt.startswith("|") and "<ref" not in nxt[:6] else None
        out.append({"state": STATES[m.group(1)], "name": name, "party": party, "termStart": start, "termEnd": end})
    return out
def cabinet():
    h = get("https://www.whitehouse.gov/administration/cabinet/")
    out = []
    tag = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
    for n, t in re.findall(r'<h2 class="wp-block-heading[^>]*>(.*?)</h2>\s*<hr[^>]*/>\s*<h3[^>]*>(.*?)</h3>', h, re.S):
        out.append({"name": tag(n), "title": tag(t)})
    vp = re.search(r"Vice President ([A-Z][A-Za-z.]+(?: [A-Z][A-Za-z.]+)*)", re.sub(r"<[^>]+>", "\n", h))
    if vp and out and not any(c["title"] == "Vice President" for c in out): out.insert(0, {"name": vp.group(1).strip(), "title": "Vice President"})
    return out
res = {"updated": datetime.date.today().isoformat()}
for k, f in (("congress", congress), ("governors", governors), ("cabinet", cabinet)):
    try: res[k] = f()
    except Exception as e:
        print(k, "failed:", e)
        try: res[k] = json.load(open(OUT)).get(k, [])
        except Exception: res[k] = []
res["sources"] = {"congress": "https://github.com/unitedstates/congress-legislators", "governors": "https://www.nga.org/governors/", "cabinet": "https://www.whitehouse.gov/administration/cabinet/"}
json.dump(res, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
print({k: len(v) for k, v in res.items() if isinstance(v, list)})
