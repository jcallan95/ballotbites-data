#!/usr/bin/env python3
"""Render a ~60 second vertical video of Today's Bite.
A news-host style spoken script (written from the checked article), a natural neural voice with word timing,
karaoke captions, name cards for the candidates being discussed, and the Ballot Bites mascot.
Usage: make_bite_video.py bites.json out.mp4 [--fake-tts]
Voice: Edge TTS (free neural voices, gives word timestamps). Falls back to Piper, then to --fake-tts stand-in audio."""
import asyncio, json, math, os, random, re, subprocess, sys, wave, datetime
import numpy as np
from PIL import Image, ImageDraw, ImageFont
W, H, FPS = 720, 1280, 24
NAVY, RED, CREAM, WHITE, SOFT = (8, 16, 63), (214, 20, 28), (253, 246, 231), (255, 255, 255), (236, 228, 208)
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = next(p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"] if os.path.exists(p))
def font(sz): return ImageFont.truetype(FONT, sz)
SR = 22050
EDGE_VOICE = os.environ.get("EDGE_VOICE", "en-US-AriaNeural")
sys.path.insert(0, HERE)

# ---------- voice ----------
def mp3_to_wav(src, dst):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", str(SR), dst], check=True)
def read_wav(path):
    w = wave.open(path, "rb"); sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768; w.close()
    if sr != SR: a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * SR / sr)), np.arange(len(a)), a)
    return a
def spread(words, dur):
    """Estimate word timings from letter counts when the voice gives none."""
    tot = sum(len(w) + 2 for w in words) or 1; t, out = 0.0, []
    for w in words:
        d = dur * (len(w) + 2) / tot; out.append((t, t + d, w)); t += d
    return out
async def edge_segment(text, mp3):
    import edge_tts
    com = edge_tts.Communicate(text, EDGE_VOICE, rate="+4%", boundary="WordBoundary")
    marks = []
    with open(mp3, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary": marks.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return marks
def segment(text, base, fake):
    toks = text.split()
    if not fake:
        try:
            marks = asyncio.run(edge_segment(text, base + ".mp3"))
            mp3_to_wav(base + ".mp3", base + ".wav"); a = read_wav(base + ".wav")
            if marks and len(marks) >= len(toks) * 0.8:
                if len(marks) == len(toks): marks = [(m[0], m[1], toks[i]) for i, m in enumerate(marks)]   # keep original punctuation
                return a, marks
            return a, spread(toks, len(a) / SR)
        except Exception as e:
            print("edge-tts failed, falling back:", repr(e)[:200])
        try:
            model = os.path.join(os.environ.get("PIPER_DIR", "."), "en_US-lessac-medium.onnx")
            subprocess.run([sys.executable, "-m", "piper", "-m", model, "-f", base + ".wav"], input=text.encode(), check=True)
            a = read_wav(base + ".wav"); return a, spread(toks, len(a) / SR)
        except Exception as e:
            print("piper failed:", repr(e)[:200])
    dur = max(1, len(toks)) * 0.36; t = np.arange(int(SR * dur)) / SR
    env = (np.sin(2 * math.pi * 3.2 * t) > -0.2) * (0.5 + 0.5 * np.sin(2 * math.pi * 1.1 * t + len(text)))
    a = ((np.random.RandomState(len(text)).randn(len(t)) * 0.15 + np.sin(2 * math.pi * 140 * t) * 0.2) * env).astype(np.float32)
    return a, spread(toks, dur)

# ---------- people ----------
ALIASES = {"aoc": "ocasio-cortez"}
def load_people():
    for base in (".", "data"):
        if os.path.exists(base + "/people.json"): return json.load(open(base + "/people.json"))
    return {}
def people_in(text, people):
    low = text.lower(); found = []
    for slug, p in people.items():
        full = p["name"].lower(); last = full.split()[-1]
        if full in low or (len(last) >= 4 and re.search(r"\b" + re.escape(last) + r"\b", low)) or any(a in low.split() and v == last for a, v in ALIASES.items()):
            found.append(p)
    return found
def initials(n): return "".join(w[0] for w in n.split() if w[0].isalpha())[:2].upper()

# ---------- drawing ----------
def groups_of(words):
    """Break the word list into caption groups of up to 6 words, preferring punctuation, never ending on a weak word."""
    WEAK = {"a", "an", "the", "of", "for", "to", "and", "or", "in", "on", "at", "by", "with", "that", "as", "is", "are", "was", "were", "from", "about", "his", "her", "their", "its"}
    gs, cur = [], []
    for i, w in enumerate(words):
        cur.append(i); tok = w[2].lower().strip(".,;:!?\"'")
        end = w[2].endswith((".", "!", "?")) or (w[2].endswith((",", ";", ":")) and len(cur) >= 3) or (len(cur) >= 5 and tok not in WEAK) or len(cur) >= 7
        if end: gs.append(cur); cur = []
    if cur:
        if gs and len(cur) < 2: gs[-1] += cur
        else: gs.append(cur)
    return gs
def wrap_words(d, words, idxs, f, maxw):
    lines, cur, w = [], [], 0
    sp = d.textlength(" ", font=f)
    for i in idxs:
        tw = d.textlength(words[i][2], font=f)
        if cur and w + sp + tw > maxw: lines.append(cur); cur, w = [], 0
        cur.append((i, tw)); w += tw + (sp if len(cur) > 1 else 0)
    if cur: lines.append(cur)
    return lines
def wrap_text(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def main():
    src, out = sys.argv[1], sys.argv[2]; fake = "--fake-tts" in sys.argv
    art = json.load(open(src))["latest"]
    script = art.get("script")
    if not script and not fake and os.environ.get("ANTHROPIC_API_KEY"):
        import build_bite; script = build_bite.make_script(art)
    if not script: script = art["body"]
    people = load_people()
    tmp = out + ".work"; os.makedirs(tmp, exist_ok=True)
    pcm, words, seg_of = [np.zeros(int(SR * 0.5), np.float32)], [], []   # words: (start, end, text)
    t = 0.5
    for i, para in enumerate(script):
        a, marks = segment(para, "%s/p%02d" % (tmp, i), fake)
        for m in marks: words.append((t + m[0], t + m[1], m[2])); seg_of.append(i)
        pcm.append(a); gap = 0.35; pcm.append(np.zeros(int(SR * gap), np.float32)); t += len(a) / SR + gap
    pcm.append(np.zeros(int(SR * 1.0), np.float32)); audio = np.concatenate(pcm); total = len(audio) / SR
    wp = tmp + "/all.wav"; w = wave.open(wp, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(audio, -1, 1) * 32000).astype("<i2").tobytes()); w.close()
    n = int(total * FPS); hop = SR // FPS
    amp = np.array([np.sqrt(np.mean(audio[i * hop:(i + 1) * hop] ** 2)) if (i + 1) * hop <= len(audio) else 0 for i in range(n)])
    amp = amp / (np.percentile(amp, 95) + 1e-6); sm = np.convolve(np.clip(amp, 0, 1.2), np.ones(3) / 3, mode="same")
    groups = groups_of(words)
    # which candidates are being discussed in each caption group (cards persist until another is mentioned)
    cards_at, last = [], []
    for g in groups:
        f = people_in(" ".join(words[i][2] for i in g), people)
        if f: last = f[:2]
        cards_at.append(list(last))
    icon = Image.open(HERE + "/assets/icon.png").convert("RGBA").resize((300, 300), Image.LANCZOS)
    logo = Image.open(HERE + "/assets/logo.png").convert("RGBA"); logo = logo.resize((300, int(300 * logo.height / logo.width)), Image.LANCZOS)
    f_date, f_title, f_cap, f_name, f_sub, f_init = font(22), font(34), font(50), font(30), font(22), font(54)
    date = datetime.date.fromisoformat(art["date"]).strftime("%b %-d, %Y")
    d0 = ImageDraw.Draw(Image.new("RGB", (W, H)))
    title_lines = wrap_text(d0, art["title"], f_title, W - 90)[:3]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-i", wp,
        "-c:v", "libx264", "-preset", "medium", "-crf", "26", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "112k", "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    rnd = random.Random(7); blinks = sorted(rnd.uniform(1, total - 1) for _ in range(int(total / 3.5)))
    gi_of_time = lambda tt: next((k for k, g in enumerate(groups) if words[g[0]][0] - 0.05 <= tt < (words[groups[k + 1][0]][0] - 0.05 if k + 1 < len(groups) else total)), None)
    for fi in range(n):
        tt = fi / FPS; talk = sm[fi]
        img = Image.new("RGB", (W, H), CREAM); d = ImageDraw.Draw(img)
        # header band
        d.rectangle((0, 108, W, 114), fill=NAVY); img.paste(logo, (30, 112 // 2 - logo.height // 2), logo)
        d.rounded_rectangle((W - 250, 28, W - 30, 82), 27, fill=RED)
        tl = "TODAY’S BITE"; d.text((W - 140 - d.textlength(tl, font=f_date) / 2, 41), tl, font=f_date, fill=WHITE)
        # headline
        y = 138
        for ln in title_lines: d.text((40, y), ln, font=f_title, fill=NAVY); y += 44
        d.rectangle((40, y + 8, 120, y + 13), fill=RED)
        gk = gi_of_time(tt); cards = cards_at[gk] if gk is not None else []
        # stage (y 330 - 720): candidate cards or the mascot
        stage_top = 340
        if cards:
            cw = (W - 80 - (20 if len(cards) > 1 else 0)) // len(cards)
            for k, p in enumerate(cards):
                x0 = 40 + k * (cw + 20); d.rounded_rectangle((x0, stage_top, x0 + cw, stage_top + 330), 28, fill=WHITE, outline=NAVY, width=4)
                cx = x0 + cw // 2; d.ellipse((cx - 70, stage_top + 28, cx + 70, stage_top + 168), fill=NAVY)
                tw = d.textlength(initials(p["name"]), font=f_init); d.text((cx - tw / 2, stage_top + 70), initials(p["name"]), font=f_init, fill=WHITE)
                nl = wrap_text(d, p["name"], f_name, cw - 24); yy = stage_top + 190
                for ln in nl[:2]: d.text((cx - d.textlength(ln, font=f_name) / 2, yy), ln, font=f_name, fill=NAVY); yy += 36
                sub = " · ".join(x for x in (p.get("party", ""), p.get("state", "")) if x)
                for ln in wrap_text(d, sub, f_sub, cw - 24)[:2]: d.text((cx - d.textlength(ln, font=f_sub) / 2, yy + 6), ln, font=f_sub, fill=(90, 98, 140)); yy += 28
        else:
            bob = math.sin(tt * 2.2) * 6 - talk * 8; tilt = math.sin(tt * 1.3) * 2.5 + (talk - 0.4) * 1.5
            m = Image.new("RGBA", (300, 300), (0, 0, 0, 0)); m.alpha_composite(icon); md = ImageDraw.Draw(m); s = 300 / 512.0
            blink = any(0 <= tt - b < 0.14 for b in blinks)
            for ex in (188, 262):
                x, y2 = ex * s, 118 * s
                if blink: md.line((x - 10, y2, x + 10, y2), fill=NAVY, width=5)
                else: md.ellipse((x - 9, y2 - 12, x + 9, y2 + 12), fill=NAVY); md.ellipse((x - 3, y2 - 7, x + 3, y2 - 1), fill=WHITE)
            m = m.rotate(tilt, resample=Image.BICUBIC, center=(150, 150))
            d.ellipse((W // 2 - 90, stage_top + 318, W // 2 + 90, stage_top + 332), fill=SOFT)
            img.paste(m, (W // 2 - 150, int(stage_top + 10 + bob)), m)
            for k in range(7):   # little voice bars
                bh = 6 + (talk * 26) * (0.55 + 0.45 * math.sin(tt * 9 + k * 1.3)) ** 2
                d.rounded_rectangle((W // 2 - 70 + k * 22, stage_top + 345 - bh, W // 2 - 70 + k * 22 + 12, stage_top + 345), 5, fill=RED)
        # karaoke captions
        if gk is not None:
            idxs = groups[gk]; lines = wrap_words(d0, words, idxs, f_cap, W - 110)[:3]; sp = d0.textlength(" ", font=f_cap)
            hh = len(lines) * 68 + 30; top = 740
            d.rounded_rectangle((30, top, W - 30, top + hh), 28, fill=NAVY)
            yy = top + 15
            for ln in lines:
                tot = sum(x[1] for x in ln) + sp * (len(ln) - 1); x = W / 2 - tot / 2
                for i, tw in ln:
                    on = words[i][0] <= tt < words[i][1] + 0.04
                    if on: d.rounded_rectangle((x - 8, yy + 2, x + tw + 8, yy + 62), 14, fill=RED)
                    d.text((x, yy), words[i][2], font=f_cap, fill=WHITE if (on or words[i][0] <= tt) else (150, 158, 205)); x += tw + sp
                yy += 68
        d.text((W - 40 - d.textlength(date, font=f_date), 1170), date, font=f_date, fill=(90, 98, 140))
        d.rounded_rectangle((40, 1130, W - 40, 1138), 4, fill=SOFT); d.rounded_rectangle((40, 1130, 40 + (W - 80) * tt / total, 1138), 4, fill=RED)
        d.text((40, 1165), "ballotbites.com", font=font(28), fill=NAVY)
        d.text((40, 1210), "AI voice and animation. Sources and full story on the site.", font=font(20), fill=(90, 98, 140))
        ff.stdin.write(img.tobytes())
    ff.stdin.close(); ff.wait(); print("video", out, "%.1fs" % total, "words", len(words), "voice", "edge" if not fake else "fake")
if __name__ == "__main__": main()
