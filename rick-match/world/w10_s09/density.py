import sys, numpy as np, glob
from PIL import Image
def stats(p):
    im = Image.open(p).convert('RGB').resize((540, 960)); a = np.asarray(im, np.float32) / 255
    L = a @ [0.2126, 0.7152, 0.0722]
    gx = np.abs(np.diff(L, axis=1))[:-1]; gy = np.abs(np.diff(L, axis=0))[:, :-1]; g = gx + gy
    hsv = np.asarray(im.convert('HSV'), np.float32) / 255
    H = L.shape[0]
    reg = {'top40': slice(0, int(.4*H)), 'mid': slice(int(.4*H), int(.75*H)), 'bot25': slice(int(.75*H), H)}
    edge = {k: float((g[v] > 0.04).mean()) for k, v in reg.items()}
    return edge, float(L.mean()), float(np.percentile(L, 95) - np.percentile(L, 5)), float(hsv[..., 1].mean())
for name, pat in [('ref', sys.argv[1]), ('ours', sys.argv[2])]:
    fs = sorted(glob.glob(pat)); R = [stats(f) for f in fs]
    e = {k: np.mean([r[0][k] for r in R]) for k in R[0][0]}
    print(name, len(fs), 'edge-density', {k: round(v, 3) for k, v in e.items()}, 'lum %.2f' % np.mean([r[1] for r in R]), 'range %.2f' % np.mean([r[2] for r in R]), 'sat %.2f' % np.mean([r[3] for r in R]))
