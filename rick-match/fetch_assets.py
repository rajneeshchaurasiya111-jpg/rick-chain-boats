"""Download CC0 assets from Poly Haven (glTF models + texture maps at 1k) into assets/<id>/.
Usage: python fetch_assets.py model:<id> ... tex:<id> ...   (res via --res 1k|2k)"""
import sys, os, json, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); A = os.path.join(HERE, "assets")
UA = {"User-Agent": "rick-match-study/1.0"}
res = sys.argv[sys.argv.index("--res") + 1] if "--res" in sys.argv else "1k"
def get(url, path=None):
    req = urllib.request.Request(url, headers=UA)
    data = urllib.request.urlopen(req, timeout=120).read()
    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "wb").write(data)
    return data
total = 0
for item in [a for a in sys.argv[1:] if ":" in a]:
    kind, aid = item.split(":", 1); d = os.path.join(A, aid)
    if os.path.exists(os.path.join(d, ".done")): print("have", aid); continue
    files = json.loads(get(f"https://api.polyhaven.com/files/{aid}"))
    if kind == "model":
        g = files["gltf"][res]["gltf"]
        get(g["url"], os.path.join(d, os.path.basename(g["url"]))); total += g.get("size", 0)
        for rel, inc in g.get("include", {}).items():
            get(inc["url"], os.path.join(d, rel)); total += inc.get("size", 0)
    else:
        for mp in ("Diffuse", "nor_gl", "Rough", "Displacement", "AO", "arm"):
            if mp in files and res in files[mp]:
                f = files[mp][res].get("jpg") or files[mp][res].get("png")
                get(f["url"], os.path.join(d, f"{mp}.jpg")); total += f.get("size", 0)
    open(os.path.join(d, ".done"), "w").write("ok"); print("got", aid)
print(f"downloaded {total / 1e6:.1f} MB")
