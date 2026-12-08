#!/usr/bin/env python3
"""Write one 'Today's Bite' article per day (published ~3 AM Eastern) to bites.json.
Facts come only from the headlines/sources gathered here; the model may not add outside facts.
A second pass checks neutrality and unsupported claims. If anything fails, the previous Bite stays up.
Needs ANTHROPIC_API_KEY. Usage: build_bite.py bites.json"""
import json, os, re, sys, datetime, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
UA = {"User-Agent": "Mozilla/5.0 (compatible; BallotBitesData/1.0)"}
MODEL = os.environ.get("BITE_MODEL", "claude-sonnet-5-5")
QUERIES = ["2028 Democratic presidential candidates", "2028 Republican presidential candidates", "2028 presidential run announcement OR campaign OR exploratory committee"]
CATS = {"economy": "the economy", "healthcare": "health care", "immigration": "immigration", "foreign-policy": "foreign policy", "education": "education",
        "public-safety": "public safety", "energy-climate": "energy and climate", "social-issues": "social issues", "ai-technology": "AI and technology", "democracy": "democracy and elections"}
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
def claude(system, user, max_tokens=4000):
    body = json.dumps({"model": MODEL, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}).encode()
    r = json.loads(http("https://api.anthropic.com/v1/messages", body, {"content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, 120))
    txt = "".join(b.get("text", "") for b in r["content"] if b["type"] == "text")
    if not txt: print("empty reply: stop_reason=%s types=%s usage=%s" % (r.get("stop_reason"), [b["type"] for b in r["content"]], r.get("usage")))
    return txt
def jparse(s):
    m = re.search(r"\{.*\}", s, re.S)
    try: return json.loads(m.group(0)) if m else None
    except Exception: return None
def ask(system, user, max_tokens=4000):
    for _ in range(2):
        raw = claude(system, user, max_tokens); d = jparse(raw)
        if d is not None: return d
        print("unparseable reply:", raw[:400].replace("\n", " "))
    return None
WRITE = """You write "Today's Bite", a 60-second daily item about the people who may run for president in 2028, for Ballot Bites, a strictly neutral, nonpartisan site. It has a light, conversational voice: short sentences, a hook in the first line, a little wit. The spice is in the voice, never in the facts.
Focus on candidates and possible candidates: what they did, announced or said, as reported. Do not write about how elections work.
Facts:
- Use ONLY facts stated in the numbered headlines provided. Add no outside facts, numbers, dates, quotes or background. If a headline only says something happened, say only that.
- Attribute news to its outlet ("according to X", "X reported").
Fairness:
- No praise, criticism, predictions, or guesses about motives or what someone "really" wants. Never suggest anyone is bluffing, hiding, dodging, struggling or winning. Give candidates of different parties the same plain treatment; a headline you would not write about a candidate of the other party is not allowed.
- Do not repeat loaded or emotional verbs from headlines (dodges, slams, sidesteps, blasts, rips). Use plain verbs (said, declined to say, announced, visited). Put any quoted phrase in quotation marks and attribute it.
Headline (title):
- 14 words or fewer, punchy and curious, built on something that actually happened. Do not include the words "Today's Bite". Examples of the style: "AOC says she is weighing a Senate run. Here's what's been reported." / "DeSantis was asked about 2028. His answer was about Congress."
- A headline may ask a question only if the article answers it from the headlines. If the honest answer is "not known yet", the article says so plainly.
Body:
- 150 to 210 words total, 3 or 4 short paragraphs, plain 8th-grade English. End with one short "What to watch" sentence that names only something already reported as upcoming (otherwise leave it out). Do not end with a sentence about the sources.
- Pick the most significant, concrete developments about named candidates. If fewer than 2 headlines are about named 2028 candidates, or they are only opinion or speculation, return {"skip": true}.
Return JSON only: {"title": "...", "body": ["paragraph", ...], "used": [numbers of the headlines you relied on]}"""
CHECK = """You are a strict neutrality and accuracy checker. Given numbered headlines and a draft (title and body), decide whether to approve it. Reject if ANY of these is true: a factual claim in the title or body is not stated in the headlines; the title or body implies a motive, bluff, secret plan, weakness or strength; it makes a prediction; the wording is loaded or favors or mocks a party or candidate; the title would read as unfair if applied to a candidate of the opposite party; a question in the title is not answered by the article.
Return JSON only: {"ok": true|false, "issues": "short reason"}"""
SCRIPT = """You write the spoken script for a 60-second vertical video of "Today's Bite" for Ballot Bites, a strictly neutral, nonpartisan site. A friendly news host reads it aloud.
Tell the STORY of the article, do not recite its sources. Open with a hook line that states what happened (a plain statement or a question the article answers). Then say what happened, who is involved, and what it means for the 2028 race, using only facts in the article. Close with one short "what to watch" line only if the article has one.
Rules:
- Use ONLY facts stated in the article. Add nothing. No predictions, no guesses about motives, no praise or criticism, no loaded verbs. Same plain tone for every party and candidate.
- Mention an outlet by name at most twice, only where it matters ("PBS reported"). Never read headlines word for word.
- Written to be heard: short sentences, contractions, no lists, no URLs, no parentheses. Write 2028 as digits. Use each candidate's full name on first mention and last name after. Do not use abbreviations or nicknames like AOC.
- 120 to 150 words total, in 3 to 5 short paragraphs.
Return JSON only: {"script": ["paragraph", ...]}"""
def make_script(art):
    text = art["title"] + "\n\n" + "\n\n".join(art["body"])
    d = ask(SCRIPT, "Article:\n" + text)
    if not d or not d.get("script"): return None
    words = sum(len(p.split()) for p in d["script"])
    if not (90 <= words <= 190): print("script length", words); return None
    chk = ask(CHECK, "Source article (treat as the only headlines):\n%s\n\nDraft title: %s\nDraft:\n%s" % (text, art["title"], "\n".join(d["script"])), 2000)
    if not chk or not chk.get("ok"): print("script check failed:", chk); return None
    return [p.strip() for p in d["script"]]
def spotlight(today):
    """Daily candidate profile built only from the site's own sourced data. Rotates through every profiled candidate."""
    base = "." if os.path.exists("people.json") else "data"
    people = json.load(open(base + "/people.json"))
    slugs = sorted(f[:-5] for f in os.listdir(base + "/profiles") if f.endswith(".json") and not f.startswith("_") and f[:-5] in people)
    day = datetime.date.fromisoformat(today).toordinal()
    slug = slugs[day % len(slugs)]; pr = json.load(open("%s/profiles/%s.json" % (base, slug)))["categories"]; who = people[slug]
    cats = sorted(c for c, v in pr.items() if v.get("summary") and c in CATS)
    pick = [cats[(day // len(slugs) * 2 + i) % len(cats)] for i in range(2)] if len(cats) > 1 else cats[:1]
    body = [who["bite"]]; sources = []
    for c in dict.fromkeys(pick):
        body.append("On %s: %s" % (CATS[c], pr[c]["summary"]))
        for k in ("votes", "policy", "statements", "position"):
            if pr[c].get(k) and pr[c][k][0].get("source", {}).get("url"):
                sr = pr[c][k][0]["source"]; sources.append({"name": "%s: %s" % (sr.get("publisher", ""), sr.get("title", "")[:80]), "url": sr["url"]}); break
    return {"date": today, "title": "Candidate spotlight: " + who["name"], "body": body, "sources": sources}
def publish(fn, cur, art):
    arch = [a for a in cur.get("archive", []) if a["date"] != art["date"]]
    out = {"updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "latest": art, "archive": ([art] + arch)[:30]}
    json.dump(out, open(fn, "w"), indent=1); print("published", art["title"])
def main(fn):
    et = datetime.datetime.now(ZoneInfo("America/New_York")); today = et.strftime("%Y-%m-%d")
    cur = json.load(open(fn)) if os.path.exists(fn) else {"archive": []}
    if not os.environ.get("FORCE"):
        if et.hour < 3: print("before 3 AM ET, waiting"); return
        if (cur.get("latest") or {}).get("date") == today: print("already published"); return
    news = news_bite(today) if os.environ.get("ANTHROPIC_API_KEY") else None
    if not news: print("no news Bite today; using the candidate spotlight")
    art = news or spotlight(today)
    if news and os.environ.get('ANTHROPIC_API_KEY'): art['script'] = make_script(art)
    publish(fn, cur, art)
def news_bite(today):
    hl = headlines(); print("headlines", len(hl))
    if len(hl) < 3: print("not enough headlines"); return None
    block = "\n".join("%d. %s (%s)" % (i + 1, h["title"], h["outlet"]) for i, h in enumerate(hl))
    d = ask(WRITE, "Today is %s.\nHeadlines:\n%s" % (today, block))
    if not d or d.get("skip"): print("model skipped:", d); return None
    words = sum(len(p.split()) for p in d["body"])
    if not (120 <= words <= 240) or not d.get("title"): print("bad length", words); return None
    chk = ask(CHECK, "Headlines:\n%s\n\nDraft title: %s\nDraft:\n%s" % (block, d["title"], "\n".join(d["body"])), 2000)
    if not chk or not chk.get("ok"): print("check failed:", chk); return None
    used = [i for i in d.get("used", []) if isinstance(i, int) and 1 <= i <= len(hl)] or []
    if not used: print("no sources cited"); return None
    return {"date": today, "title": re.sub(r"^\s*today.s bite\s*[:\-\u2013]\s*", "", d["title"], flags=re.I).strip(), "body": [p.strip() for p in d["body"]],
            "sources": [{"name": "%s: %s" % (hl[i - 1]["outlet"], hl[i - 1]["title"][:90]), "url": hl[i - 1]["url"]} for i in used[:6]]}
if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else "data/bites.json")
