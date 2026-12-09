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

def resolve(u):
    """Google News links are wrappers; decode to the real article address when possible."""
    try:
        from googlenewsdecoder import gnewsdecoder
        r = gnewsdecoder(u, interval=1)
        if r.get("decoded_url") and (r.get("success") or r.get("status")): return r["decoded_url"]
        print("decode failed:", str(r)[:120])
    except Exception as e: print("resolve fail", str(e)[:80], file=sys.stderr)
    return u
def page_text(u, limit=1600):
    try:
        import trafilatura
        html = trafilatura.fetch_url(u)
        if not html: print("no html for", u[:80])
        txt = trafilatura.extract(html, include_comments=False, include_tables=False) if html else None
    except Exception as e: print("fetch fail", str(e)[:80], file=sys.stderr); return ""
    return re.sub(r"\s+", " ", txt or "").strip()[:limit]
def candidate_index():
    base = "." if os.path.exists("people.json") else "data"
    people = json.load(open(base + "/people.json")); idx = []
    for slug, p in people.items():
        nm = p["name"]; idx.append((nm, nm.split()[-1], p.get("party", "")))
    return idx

FEEDS = [("NPR", "https://feeds.npr.org/1014/rss.xml"), ("PBS NewsHour", "https://www.pbs.org/newshour/feeds/rss/politics"), ("Politico", "https://rss.politico.com/politics-news.xml"),
         ("Fox News", "https://moxie.foxnews.com/google-publisher/politics.xml"), ("CBS News", "https://www.cbsnews.com/latest/rss/politics"), ("ABC News", "https://abcnews.go.com/abcnews/politicsheadlines"),
         ("The Guardian", "https://www.theguardian.com/us-news/us-politics/rss"), ("New York Post", "https://nypost.com/politics/feed/"), ("Washington Examiner", "https://www.washingtonexaminer.com/feed"),
         ("The Hill", "https://thehill.com/homenews/feed/"), ("Newsweek", "https://www.newsweek.com/rss"), ("Deseret News", "https://www.deseret.com/feeds/politics.xml")]
def strip_html(x): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<!\[CDATA\[|\]\]>", "", x or ""))).strip()
def direct_items():
    """Items from outlets' own political feeds that name a 2028 candidate (title + their summary)."""
    idx = candidate_index(); out = []
    for outlet, u in FEEDS:
        try: root = ET.fromstring(http(u, timeout=25))
        except Exception as e: print("feed fail", outlet, str(e)[:60]); continue
        n = 0
        for it in root.iter("item"):
            title = strip_html(it.findtext("title")); desc = strip_html(it.findtext("description"))
            link = (it.findtext("link") or "").strip(); blob = title + " " + desc
            hit = next(((nm, party) for nm, last, party in idx if nm in blob or (len(last) > 4 and re.search(r"\b%s\b" % re.escape(last), blob))), None)
            if not hit or "2028" not in blob and not re.search(r"president|campaign|senate|governor|run for", blob, re.I): continue
            out.append({"title": title, "outlet": outlet, "url": link, "desc": desc, "party": hit[1]}); n += 1
            if n >= 4: break
    print("direct feed items:", len(out)); return out
def enrich(hl, want=9):
    """Pick stories that name a 2028 candidate, alternate parties, and pull the article text for each."""
    idx = candidate_index(); picked = {"Democratic": [], "Republican": [], "Other": []}
    for h in direct_items():
        picked.get(h["party"], picked["Other"]).append(h)
    for h in hl:
        for nm, last, party in idx:
            if nm in h["title"] or (len(last) > 4 and re.search(r"\b%s\b" % re.escape(last), h["title"])):
                picked.get(party, picked["Other"]).append(h); break
    order, i = [], 0
    pools = [picked["Democratic"], picked["Republican"], picked["Other"]]
    while len(order) < want * 3 and any(pools):
        for p in pools:
            if p: order.append(p.pop(0))
        i += 1
    out = []
    for h in order:
        if len(out) >= want: break
        real = h["url"] if h.get("desc") is not None else resolve(h["url"]); txt = page_text(real)
        if len(txt) < 350 and h.get("desc") and len(h["desc"]) >= 120: txt = h["desc"]
        print("story:", h["outlet"], "|", urllib.parse.urlparse(real).netloc, "| chars", len(txt))
        if len(txt) < 120: continue
        out.append({"title": h["title"], "outlet": h["outlet"], "url": real, "text": txt})
    print("stories with article text:", len(out), "of", len(order))
    return out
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
WRITE = """You are the lead writer of "Today's Bite", the daily 60-second read on the 2028 presidential field for Ballot Bites, a strictly nonpartisan site. Voice: a sharp, witty news-brief writer (think a great morning newsletter): vivid, fast, specific, and the kind of item people forward. All the energy must come from the FACTS, never from spin.
Material: numbered stories, each with outlet, headline and an excerpt of the article. Use ONLY facts in them. Never add outside facts, numbers, dates or quotes.
Make it exciting and informative:
- Open with a hook sentence built on the single most concrete, surprising or consequential fact (a number, a quote, a reversal, a place, a date). No throat-clearing. Do not open with a question unless the article answers it.
- Give real detail: who did what, where, when, how much, what exactly was said (short direct quotes, always attributed to the speaker and the outlet). Show the stakes using what the reporting itself says is at stake.
- Use contrast and momentum between the facts (before and after, what changed), not adjectives. Vary sentence length. Short paragraphs. Plain English.
- If candidates of both parties have substantive stories, cover both with the same weight, depth and tone. If only one party has real news, cover that and do not pad.
- End with one "What to watch" line only if a story reports something upcoming (a date, vote, event, deadline).
Never do any of these:
- No commentary about the sources or what is unknown: never write that a headline "gives no details", "we will leave it there", "we won't guess", "details were not reported" or similar. If a story lacks detail, drop it completely.
- No praise, criticism, predictions, odds-talk, or guesses about motives. Never imply someone is bluffing, hiding, dodging, struggling, surging or winning. No loaded verbs (slams, blasts, rips, dodges, sidesteps); use said, announced, argued, voted, visited.
- Do not use nicknames or abbreviations for people (write the full name first, then the last name).
Length: 170 to 230 words, 4 or 5 short paragraphs. Title: 14 words or fewer, the most surprising concrete fact as a short punchy line, like \"AOC picks the Senate, days after Schumer says he's out\" or \"Ro Khanna will decide on 2028 over Christmas\" (a vivid detail beats a generic label; no verbs like 'chose' or 'announces' when a more specific fact exists); never include "Today's Bite"; no clickbait that the article does not pay off. If fewer than 2 stories have real substance about named candidates, return {"skip": true}.
Return JSON only: {"title": "...", "body": ["paragraph", ...], "used": [numbers of the stories you relied on]}"""
CHECK = """You are a strict editor checking a draft against its numbered source stories (headline plus article excerpt). Approve ONLY if all are true: every factual claim, number, date and quote in the title and body is supported by the sources; quotes are attributed to the right speaker; the text is neutral (no praise, criticism, prediction, motive-guessing, loaded verbs, or implied winners and losers) and treats candidates of different parties the same way; there is NO commentary about the sources or missing information (for example "the headline gives no details", "we will leave it there", "we won't guess"); the title is specific and honest to the body. Also reject if the piece is vague or generic (fewer than four concrete specifics such as names, numbers, places, dates or quotes) or reads like a list of links.
Return JSON only: {"ok": true|false, "issues": "short, specific reasons the writer can fix"}"""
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
    st = enrich(hl)
    if len(st) < 2: print("not enough readable stories"); return None
    block = "\n\n".join("%d. [%s] %s\nExcerpt: %s" % (i + 1, h["outlet"], h["title"], h["text"]) for i, h in enumerate(st))
    issues, d = "", None
    for attempt in range(3):
        msg = "Today is %s.\nStories:\n%s" % (today, block)
        if issues and d: msg += "\n\nYour previous draft was rejected by the editor: %s\nPrevious draft:\n%s\n%s\nWrite a better version that fixes every issue." % (issues, d.get("title"), "\n".join(d.get("body", [])))
        d = ask(WRITE, msg, 5000)
        if not d or d.get("skip"): print("model skipped:", d); return None
        words = sum(len(p.split()) for p in d.get("body", []))
        if not (150 <= words <= 280) or not d.get("title"): issues = "length was %d words; need 170 to 230" % words; print(issues); continue
        chk = ask(CHECK, "Stories:\n%s\n\nDraft title: %s\nDraft:\n%s" % (block, d["title"], "\n".join(d["body"])), 2000)
        if chk and chk.get("ok"): break
        issues = (chk or {}).get("issues") or "check failed"; print("check failed (attempt %d):" % (attempt + 1), issues); d = d
    else: return None
    used = [i for i in d.get("used", []) if isinstance(i, int) and 1 <= i <= len(st)] or []
    if not used: print("no sources cited"); return None
    return {"date": today, "title": re.sub(r"^\s*today.s bite\s*[:\-\u2013]\s*", "", d["title"], flags=re.I).strip(), "body": [p.strip() for p in d["body"]],
            "sources": [{"name": "%s: %s" % (st[i - 1]["outlet"], st[i - 1]["title"][:90]), "url": st[i - 1]["url"]} for i in used[:6]]}
if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else "data/bites.json")
