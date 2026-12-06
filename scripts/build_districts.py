#!/usr/bin/env python3
"""Build per-state congressional district maps (simplified SVG paths) from the Census Bureau cartographic boundary file.
Usage: build_districts.py OUT_DIR   (needs geopandas, shapely; run on a machine that can reach www2.census.gov)
Writes OUT_DIR/<ST>.json  {code, w, h, proj:{minLon,maxLat,k}, districts:[{n, d}]}  and OUT_DIR/index.json (state bounding boxes)."""
import sys, os, json, math, io, urllib.request, zipfile, tempfile
import geopandas as gpd
from shapely.geometry import Polygon, MultiPolygon
OUT = sys.argv[1] if len(sys.argv) > 1 else "districts"
URLS = ["https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_cd119_500k.zip",
        "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_cd118_500k.zip"]
FIPS = {"01":"AL","02":"AK","04":"AZ","05":"AR","06":"CA","08":"CO","09":"CT","10":"DE","11":"DC","12":"FL","13":"GA","15":"HI","16":"ID","17":"IL","18":"IN","19":"IA","20":"KS","21":"KY","22":"LA","23":"ME","24":"MD","25":"MA","26":"MI","27":"MN","28":"MS","29":"MO","30":"MT","31":"NE","32":"NV","33":"NH","34":"NJ","35":"NM","36":"NY","37":"NC","38":"ND","39":"OH","40":"OK","41":"OR","42":"PA","44":"RI","45":"SC","46":"SD","47":"TN","48":"TX","49":"UT","50":"VT","51":"VA","53":"WA","54":"WV","55":"WI","56":"WY"}
data = None
for u in URLS:
    try:
        print("fetching", u); data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "BallotBites-data/1.0"}), timeout=180).read(); src = u; break
    except Exception as e: print("failed", e)
if data is None: sys.exit("no census file reachable")
tmp = tempfile.mkdtemp(); open(tmp + "/cd.zip", "wb").write(data)
g = gpd.read_file("zip://" + tmp + "/cd.zip")
print(src, len(g), list(g.columns))
cdcol = [c for c in g.columns if c.startswith("CD") and c.endswith("FP")][0]
os.makedirs(OUT, exist_ok=True)
index = {}
def shift(geom, ak):
    if not ak: return geom
    from shapely.ops import transform
    return transform(lambda x, y, z=None: ((x - 360) if x > 0 else x, y), geom)
for fp, st in FIPS.items():
    sub = g[g["STATEFP"] == fp]
    if sub.empty: print("missing", st); continue
    ak = st == "AK"; geoms = [shift(x, ak) for x in sub.geometry]
    minx = min(x.bounds[0] for x in geoms); maxx = max(x.bounds[2] for x in geoms); miny = min(x.bounds[1] for x in geoms); maxy = max(x.bounds[3] for x in geoms)
    k = math.cos(math.radians((miny + maxy) / 2)); wdeg = (maxx - minx) * k; hdeg = maxy - miny
    scale = 1000.0 / max(wdeg, hdeg); W = round(wdeg * scale); H = round(hdeg * scale); tol = max(wdeg, hdeg) * 0.002
    def pt(x, y): return (round((x - minx) * k * scale), round((maxy - y) * scale))
    ds = []
    for geom, num in zip(geoms, sub[cdcol]):
        g2 = geom.simplify(tol, preserve_topology=True); polys = list(g2.geoms) if isinstance(g2, MultiPolygon) else [g2]; parts = []
        for p in polys:
            if p.is_empty or p.area * scale * scale * k < 4: continue
            for ring in [p.exterior] + list(p.interiors):
                pts = []
                for x, y in ring.coords:
                    q = pt(x, y)
                    if not pts or pts[-1] != q: pts.append(q)
                if len(pts) >= 3: parts.append("M" + "L".join("%d %d" % q for q in pts) + "Z")
        ds.append({"n": int(num) if str(num).isdigit() else 0, "d": "".join(parts)})
    ds.sort(key=lambda x: x["n"])
    json.dump({"code": st, "w": W, "h": H, "proj": {"minLon": minx, "maxLat": maxy, "k": k, "scale": scale, "ak": ak}, "districts": ds}, open("%s/%s.json" % (OUT, st), "w"), separators=(",", ":"))
    index[st] = [minx, miny, maxx, maxy]
    print(st, len(ds), "districts", os.path.getsize("%s/%s.json" % (OUT, st)), "bytes")
json.dump({"source": src, "states": index}, open(OUT + "/index.json", "w"), separators=(",", ":"))
