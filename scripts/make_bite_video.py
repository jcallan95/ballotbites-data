#!/usr/bin/env python3
"""Render a ~60 second vertical video of Today's Bite: the Ballot Bites mascot reads the article, with captions.
Usage: make_bite_video.py bites.json out.mp4 [--fake-tts]
Voice: Piper (free, offline neural TTS). --fake-tts makes stand-in audio so the visuals can be tested without it."""
import json, os, re, subprocess, sys, wave, math, random, datetime
import numpy as np
from PIL import Image, ImageDraw, ImageFont
W, H, FPS = 720, 1280, 24
NAVY, RED, CREAM, WHITE = (8, 16, 63), (214, 20, 28), (253, 246, 231), (255, 255, 255)
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = next(p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"] if os.path.exists(p))
def font(sz): return ImageFont.truetype(FONT, sz)
VOICE = os.environ.get("PIPER_VOICE", "en_US-lessac-medium")
SR = 22050

def sentences(art):
    parts = [art["title"].rstrip(".") + "."] + art["body"]
    out = []
    for p in parts:
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", p.strip()):
            if s: out.append(s.strip())
    return out
def speak(text, path, fake):
    if fake:
        n = max(1, len(text.split())); dur = n * 0.36; t = np.arange(int(SR * dur)) / SR
        env = (np.sin(2 * math.pi * 3.2 * t) > -0.2) * (0.5 + 0.5 * np.sin(2 * math.pi * 1.1 * t + len(text)))
        x = (np.random.RandomState(len(text)).randn(len(t)) * 0.15 + np.sin(2 * math.pi * 140 * t) * 0.2) * env
        w = wave.open(path, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x, -1, 1) * 20000).astype("<i2").tobytes()); w.close(); return
    model = os.path.join(os.environ.get("PIPER_DIR", "."), VOICE + ".onnx")
    subprocess.run([sys.executable, "-m", "piper", "-m", model, "-f", path, "--length-scale", "1.0"], input=text.encode(), check=True)
def read_wav(path):
    w = wave.open(path, "rb"); sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768; w.close(); return sr, a

WEAK = {'a','an','the','of','for','to','and','or','in','on','at','by','with','that','as','is','are','was','were','from','about','his','her','their','its'}
def chunks(sentence, t0, dur):
    words = sentence.split(); groups, cur = [], []
    for w in words:
        cur.append(w)
        if (len(cur) >= 5 and w.lower().strip('.,;:') not in WEAK) or len(cur) >= 7 or (w.endswith((",", ";", ":")) and len(cur) >= 3): groups.append(cur); cur = []
    if cur:
        if groups and len(cur) < 2: groups[-1] += cur
        else: groups.append(cur)
    tot = sum(len(" ".join(g)) for g in groups) or 1; out, t = [], t0
    for g in groups:
        d = dur * len(" ".join(g)) / tot; out.append((t, t + d, " ".join(g))); t += d
    return out
def wrap(draw, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=f) <= maxw: cur = trial
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def main():
    src, out = sys.argv[1], sys.argv[2]; fake = "--fake-tts" in sys.argv
    art = json.load(open(src))["latest"]; sents = sentences(art)
    tmp = out + ".work"; os.makedirs(tmp, exist_ok=True)
    pcm, caps, t = [], [], 0.6; pcm.append(np.zeros(int(SR * 0.6), np.float32))
    for i, s in enumerate(sents):
        p = "%s/s%02d.wav" % (tmp, i); speak(s, p, fake); sr, a = read_wav(p)
        if sr != SR: a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * SR / sr)), np.arange(len(a)), a)
        d = len(a) / SR; caps += chunks(s, t, d); pcm.append(a); gap = 0.3 if i else 0.45; pcm.append(np.zeros(int(SR * gap), np.float32)); t += d + gap
    pcm.append(np.zeros(int(SR * 1.2), np.float32)); audio = np.concatenate(pcm); total = len(audio) / SR
    wp = tmp + "/all.wav"; w = wave.open(wp, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(audio, -1, 1) * 32000).astype("<i2").tobytes()); w.close()
    n = int(total * FPS); hop = SR // FPS
    amp = np.array([np.sqrt(np.mean(audio[i * hop:(i + 1) * hop] ** 2)) if (i + 1) * hop <= len(audio) else 0 for i in range(n)])
    amp = amp / (np.percentile(amp, 95) + 1e-6); sm = np.convolve(np.clip(amp, 0, 1.2), np.ones(3) / 3, mode="same")
    icon = Image.open(HERE + "/assets/icon.png").convert("RGBA").resize((380, 380), Image.LANCZOS)
    s = 380 / 512.0
    f_small, f_title, f_cap, f_tag = font(22), font(36), font(54), font(26)
    date = datetime.date.fromisoformat(art["date"]).strftime("%b %-d, %Y")
    d0 = ImageDraw.Draw(Image.new("RGB", (W, H)))
    tl = wrap(d0, art["title"], f_title, W - 90)[:4]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-i", wp,
        "-c:v", "libx264", "-preset", "medium", "-crf", "27", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    rnd = random.Random(7); blink_at = sorted(rnd.uniform(1, total - 1) for _ in range(int(total / 3.5)))
    for fi in range(n):
        tt = fi / FPS; talk = sm[fi]
        img = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(img)
        # header
        d.rounded_rectangle((40, 40, 330, 92), 26, fill=RED); d.text((64, 50), "BALLOT BITES", font=f_tag, fill=WHITE)
        d.text((350, 54), "Today’s Bite · " + date, font=f_small, fill=CREAM)
        # mascot: bobs and tilts with the voice
        bob = math.sin(tt * 2.2) * 6 - talk * 10; tilt = math.sin(tt * 1.3) * 2.5 + (talk - 0.4) * 1.5
        m = Image.new("RGBA", (380, 380), (0, 0, 0, 0)); m.alpha_composite(icon); md = ImageDraw.Draw(m)
        blink = any(0 <= tt - b < 0.14 for b in blink_at)
        for ex in (188, 262):
            ey = 118; x, y = ex * s, ey * s
            if blink: md.line((x - 12, y, x + 12, y), fill=NAVY, width=6)
            else: md.ellipse((x - 11, y - 14, x + 11, y + 14), fill=NAVY); md.ellipse((x - 4, y - 8, x + 3, y - 1), fill=WHITE)
        mx, my = 258 * s, 362 * s; mh = 4 + min(talk, 1.1) * 22; mw = 22 + min(talk, 1.1) * 10
        md.ellipse((mx - mw, my - mh / 2, mx + mw, my + mh / 2), fill=NAVY if mh < 9 else (120, 20, 30), outline=NAVY, width=4)
        m = m.rotate(tilt, resample=Image.BICUBIC, center=(190, 190))
        shadow_w = 220 - int(bob * -2)
        d.ellipse((W // 2 - shadow_w // 2, 520, W // 2 + shadow_w // 2, 540), fill=(5, 10, 40))
        d.ellipse((W // 2 - 205, int(115 + bob) - 5, W // 2 + 205, int(115 + bob) + 405), fill=(30, 44, 110))
        img.paste(m, (W // 2 - 190, int(120 + bob)), m)
        # headline
        y = 560
        for ln in tl: d.text((45, y), ln, font=f_title, fill=CREAM); y += 46
        # caption card
        cur = next((c for c in caps if c[0] <= tt < c[1]), None)
        if cur:
            lines = wrap(d, cur[2], f_cap, W - 120)[:3]; hh = len(lines) * 66 + 36; top = 800
            d.rounded_rectangle((40, top, W - 40, top + hh), 30, fill=CREAM)
            yy = top + 18
            for ln in lines: d.text((W // 2 - d.textlength(ln, font=f_cap) / 2, yy), ln, font=f_cap, fill=NAVY); yy += 66
        # progress + footer
        d.rounded_rectangle((40, 1120, W - 40, 1130), 5, fill=(40, 52, 110)); d.rounded_rectangle((40, 1120, 40 + (W - 80) * tt / total, 1130), 5, fill=RED)
        d.text((40, 1160), "ballotbites.com", font=f_tag, fill=WHITE)
        d.text((40, 1205), "AI voice and animation. Sources on the site.", font=f_small, fill=(190, 198, 230))
        ff.stdin.write(img.tobytes())
    ff.stdin.close(); ff.wait(); print("video", out, "%.1fs" % total, "words", sum(len(s.split()) for s in sents))
if __name__ == "__main__": main()
