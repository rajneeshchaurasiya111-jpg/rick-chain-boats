"""Light numbers, ours vs his frame (the 'measure, don't ask' table).
python light_metrics.py REF.png OURS.png [OURS2.png ...]
Per region (top 40%, middle, bottom 25%) and whole frame:
  lum    mean luminance 0-1
  shad   % of pixels darker than 0.12 luminance (shadow area)
  hi     % of pixels above 0.92 (burnt)
  sat    mean HSV saturation
  con    luminance std (contrast)
  warm   mean (R-B) (warm vs blue cast)
  centre/edge  luminance of centre 40% box divided by the outer ring (stage-light falloff)
"""
import sys
import numpy as np
from PIL import Image


def load(p, size=(540, 960)):
    return np.asarray(Image.open(p).convert("RGB").resize(size, Image.BILINEAR), np.float32) / 255.0


def stats(a):
    L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    S = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0)
    return dict(lum=L.mean(), shad=100 * (L < 0.12).mean(), hi=100 * (L > 0.92).mean(), sat=S.mean(), con=L.std(), warm=(a[..., 0] - a[..., 2]).mean())


def run(p):
    a = load(p); h, w = a.shape[:2]
    regs = {"all": a, "top40": a[: int(h * .4)], "mid": a[int(h * .4): int(h * .75)], "bot25": a[int(h * .75):]}
    out = {k: stats(v) for k, v in regs.items()}
    L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
    m = np.zeros_like(L, bool); m[int(h * .3): int(h * .7), int(w * .3): int(w * .7)] = True
    out["all"]["c/e"] = L[m].mean() / max(L[~m].mean(), 1e-4)
    return out


ref = run(sys.argv[1])
cols = ["lum", "shad", "hi", "sat", "con", "warm"]
print(f"{'file':28s} {'reg':6s} " + " ".join(f"{c:>6s}" for c in cols) + "   c/e")
for p in sys.argv[1:]:
    r = run(p); nm = p.replace("\\", "/").split("/")[-1][:28]
    for reg in ("all", "top40", "mid", "bot25"):
        s = r[reg]
        line = f"{nm if reg == 'all' else '':28s} {reg:6s} " + " ".join(f"{s[c]:6.3f}" if c not in ("shad", "hi") else f"{s[c]:6.1f}" for c in cols)
        if reg == "all": line += f"  {s['c/e']:.2f}"
        print(line)
