"""w10 (user 2026-11-27: "the flicker is back"): denoiser shimmer metric. check_clip.py only tracks mean brightness, which
hides per-pixel boil. Here: temporal high-pass |f_t - (f_{t-1}+f_{t+1})/2| per pixel (smooth camera motion cancels, noise
that changes every frame does not), averaged over a grid of regions; prints the worst regions and the frame mean (x1000).
python shimmer.py DIR [DIR2 ...]   PASS if the 95th-percentile region < LIMIT (default 6.0)"""
import sys, os, glob
import numpy as np
from PIL import Image
LIMIT = float(os.environ.get("SHIMMER_LIMIT", "6.0"))
BG_LIMIT = float(os.environ.get("SHIMMER_BG_LIMIT", "5.0"))   # the GATE: flat-area p99 (x1000; one 8-bit level = 3.92)
fails = 0
for D in sys.argv[1:]:
    fs = sorted(glob.glob(os.path.join(D, "f_*.png")))
    L = [np.asarray(Image.open(p).convert("L").resize((270, 480)), np.float32) / 255 for p in fs]
    hp = np.stack([np.abs(L[i] - (L[i - 1] + L[i + 1]) / 2) for i in range(1, len(L) - 1)]).mean(0) * 1000
    g = hp[: 480 // 8 * 8, : 270 // 9 * 9].reshape(8, 60, 9, 30).mean((1, 3))
    p95 = np.percentile(g, 95)
    print(f"{os.path.basename(D.rstrip('/')):16s} mean {hp.mean():5.2f}  p95 region {p95:5.2f}  worst {g.max():5.2f} at row {np.unravel_index(g.argmax(), g.shape)}  (info only: includes real character motion)")
    print("   rows (top->bottom) mean:", " ".join(f"{v:4.1f}" for v in g.mean(1)), "  (whole frame includes real character motion)")
    # THE GATE: noise only where the image is flat in 3 frames running (motion cannot change a flat area; boil can)
    fl = []
    for i in range(1, len(L) - 1):
        gm = np.maximum.reduce([np.hypot(*np.gradient(L[j])) for j in (i - 1, i, i + 1)]) * 1000
        fl.append((np.abs(L[i] - (L[i - 1] + L[i + 1]) / 2) * 1000)[gm < 15])
    fl = np.concatenate(fl); fp = np.percentile(fl, 99)
    print(f"   FLAT-AREA noise p99 {fp:5.2f} (limit {BG_LIMIT}; v4 3.92, boiling c5 15.69)  {'PASS' if fp < BG_LIMIT else 'FAIL: noise boil'}"); fails += fp >= BG_LIMIT
sys.exit(1 if fails else 0)
