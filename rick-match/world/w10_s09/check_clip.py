"""w10 anim QA (system python): frame-to-frame brightness stability + motion smoothness for a rendered S09 sequence.
python check_clip.py DIR  -> prints per-region luminance drift (flicker) and per-frame motion energy (choppiness)."""
import sys, os, glob
import numpy as np
from PIL import Image
D = sys.argv[1]
fs = sorted(glob.glob(os.path.join(D, "f_*.png")))
if not fs: sys.exit("no frames")
def lum(p):
    a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32) / 255.0
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
L = [lum(p) for p in fs]; H, W = L[0].shape
# static-ish regions (fractions of the frame): far background top strip, bottom-left ground, bottom-right ground, whole frame
R = {"top": (0.0, 0.15, 0.0, 1.0), "botL": (0.85, 1.0, 0.0, 0.25), "botR": (0.85, 1.0, 0.75, 1.0), "all": (0, 1, 0, 1)}
print(f"{len(fs)} frames {W}x{H}")
for k, (y0, y1, x0, x1) in R.items():
    m = np.array([l[int(y0*H):int(y1*H), int(x0*W):int(x1*W)].mean() for l in L])
    d = np.abs(np.diff(m))
    print(f"lum {k:5s} mean {m.mean():.4f} range {m.max()-m.min():.4f} step max {d.max():.4f} step mean {d.mean():.4f}")
# motion energy: mean abs diff between consecutive frames; choppy = spikes / zeros (held frames) in this series
e = np.array([np.abs(L[i+1] - L[i]).mean() for i in range(len(L) - 1)])
print("motion mean %.4f min %.4f max %.4f  held(<10%% of mean) %d  spikes(>2.5x median) %d" % (
    e.mean(), e.min(), e.max(), int((e < 0.1 * e.mean()).sum()), int((e > 2.5 * np.median(e)).sum())))
print("motion series", " ".join(f"{v*1000:.1f}" for v in e))
