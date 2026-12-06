#!/usr/bin/env python3
"""Write one 'Today's Bite' article per day (published ~3 AM Eastern) to bites.json.
Facts come only from the headlines/sources gathered here; the model may not add outside facts.
A second pass checks neutrality and unsupported claims. If anything fails, the previous Bite stays up.
Needs ANTHROPIC_API_KEY. Usage: build_bite.py bites.json"""
import json, os, re, sys, datetime, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
UA = {"User-Agent": "Mozilla/5.0 (compatible; BallotBitesData/1.0)"}
MODEL = os.environ.get("BITE_MODEL", "claude-sonnet-5-5")
QUERIES = ["2028 presidential election", "2028 presidential campaign announcement", "2028 election poll OR primary calendar OR filing"]
def http(u, data=None, headers=None, timeout=40):
    req = urllib.request.Request(u, data=data, headers=headers or UA)
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()
def headlines():
    seen, out = set(), []
    for q in QUERIES:
        u = "https://news.google.com/rss/search?q=%s+when:2d&hl=en-US&gl=US&ceid=US:en" % urllib.parse.quote_plus(q)
        try: root = ET.fromstring(http(u))
        except Exception as e: print("rss fail", q, e, file=sys.stderr); continue
        for it in root.iter("item"):
            t = (it.findtext("title") or "").strip(); link = (it.findtext("link") or "").strip()
            src = (it.findtext("source") or "").strip()
            title = re.sub(r"\s+-\s+" + re.escape(src) + r"$", "", t) if src else t
            k = re.sub(r"\W+", "", title.lower())[:60]
            if not title or k in seen: continue
            seen.add(k); out.append({"title": title, "outlet": src or "News", "url": link})
    return out[:30]
def claude(system, user, max_tokens=1500):
    body = json.dumps({"model": MODEL, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}).encode()
    r = json.loads(http("https://api.anthropic.com/v1/messages", body, {"content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, 120))
    return "".join(b.get("text", "") for b in r["content"] if b["type"] == "text")
def jparse(s):
    m = re.search(r"\{.*\}", s, re.S); return json.loads(m.group(0)) if m else None
WRITE = """You write "Today's Bite", a 60-second daily news item about the 2028 U.S. presidential election for Ballot Bites, a strictly neutral, nonpartisan site.
Rules:
- Use ONLY facts stated in the numbered headlines provided. Add no outside facts, numbers, dates, quotes or background. If a headline only says something happened, say only that.
- Attribute news to its outlet ("according to X", "X reported").
- Neutral wording: no adjectives that praise or criticize, no framing that favors a party or candidate, no predictions, no horse-race spin. Give equal, plain treatment to every party and candidate.
- 150 to 210 words total, 3 or 4 short paragraphs, plain 8th-grade English.
- Pick the most significant, concrete 2028-election developments. If fewer than 2 headlines are about the 2028 election itself, or they are only opinion or speculation, return {"skip": true}.
Return JSON only: {"title": "...", "body": ["paragraph", ...], "used": [numbers of the headlines you relied on]}"""
CHECK = """You are a strict neutrality and accuracy checker. Given numbered headlines and a draft article, answer whether EVERY factual claim in the draft is stated in the headlines, and whether the wording is free of partisan slant, loaded words, speculation or predictions.
Return JSON only: {"ok": true|false, "issues": "short reason"}"""
def main(fn):
    et = datetime.datetime.now(ZoneInfo("America/New_York")); today = et.strftime("%Y-%m-%d")
    cur = json.load(open(fn)) if os.path.exists(fn) else {"archive": []}
    if not os.environ.get("FORCE"):
        if et.hour < 3: print("before 3 AM ET, waiting"); return
        if (cur.get("latest") or {}).get("date") == today: print("already published"); return
    if not os.environ.get("ANTHROPIC_API_KEY"): print("no ANTHROPIC_API_KEY set; keeping the previous Bite"); return
    hl = headlines(); print("headlines", len(hl))
    if len(hl) < 3: print("not enough headlines"); return
    block = "\n".join("%d. %s (%s)" % (i + 1, h["title"], h["outlet"]) for i, h in enumerate(hl))
    d = jparse(claude(WRITE, "Today is %s.\nHeadlines:\n%s" % (today, block)))
    if not d or d.get("skip"): print("model skipped:", d); return
    words = sum(len(p.split()) for p in d["body"])
    if not (120 <= words <= 240) or not d.get("title"): print("bad length", words); return
    chk = jparse(claude(CHECK, "Headlines:\n%s\n\nDraft title: %s\nDraft:\n%s" % (block, d["title"], "\n".join(d["body"])), 400))
    if not chk or not chk.get("ok"): print("check failed:", chk); return
    used = [i for i in d.get("used", []) if isinstance(i, int) and 1 <= i <= len(hl)] or []
    if not used: print("no sources cited"); return
    art = {"date": today, "title": d["title"].strip(), "body": [p.strip() for p in d["body"]],
           "sources": [{"name": "%s: %s" % (hl[i - 1]["outlet"], hl[i - 1]["title"][:90]), "url": hl[i - 1]["url"]} for i in used[:6]]}
    arch = [a for a in cur.get("archive", []) if a["date"] != today]
    out = {"updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "latest": art, "archive": ([art] + arch)[:30]}
    json.dump(out, open(fn, "w"), indent=1); print("published", art["title"], words, "words")
if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else "data/bites.json")
