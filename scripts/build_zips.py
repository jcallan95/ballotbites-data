#!/usr/bin/env python3
"""Build zips/<first 3 digits>.json = {ZIP: [lat, lon]} from the Census Gazetteer ZCTA file (internal point of each ZIP area).
Usage: build_zips.py OUT_DIR  (needs access to www2.census.gov)"""
import sys, os, io, json, zipfile, urllib.request, collections
OUT = sys.argv[1] if len(sys.argv) > 1 else "zips"
URLS = ["https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip",
        "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/2023_Gaz_zcta_national.zip"]
raw = None
for u in URLS:
    try: raw = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "BallotBites-data/1.0"}), timeout=120).read(); print("got", u); break
    except Exception as e: print("failed", u, e)
if raw is None: sys.exit("gazetteer unreachable")
z = zipfile.ZipFile(io.BytesIO(raw)); txt = z.read(z.namelist()[0]).decode("utf-8", "replace").splitlines()
hdr = [h.strip() for h in txt[0].split("\t")]; gi, la, lo = hdr.index("GEOID"), hdr.index("INTPTLAT"), hdr.index("INTPTLONG")
by = collections.defaultdict(dict)
for line in txt[1:]:
    f = line.split("\t")
    if len(f) <= max(gi, la, lo): continue
    by[f[gi].strip()[:3]][f[gi].strip()] = [round(float(f[la]), 4), round(float(f[lo]), 4)]
os.makedirs(OUT, exist_ok=True)
for k, v in by.items(): json.dump(v, open("%s/%s.json" % (OUT, k), "w"), separators=(",", ":"))
print(len(by), "files,", sum(len(v) for v in by.values()), "ZIPs")
