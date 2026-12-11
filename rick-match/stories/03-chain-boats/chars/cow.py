"""01 salted cows: a painted longhorn card, drawn the way his horses/goat are (ref ks_01 12-14 s: flat vector card,
thick brush ink, gradient coat lighter on the back, a pale back-light streak, white socks, dark hooves, big round eyes).
Every look is a parameter so the same drawing animates frame by frame:
  view   'side' (facing +x) | 'front'
  bloat  0 skinny-normal .. 1 barrel (the water belly)      skinny 0..1 ribs + hip bones + tucked belly
  legs   4 angles (rad) far-front, far-back, near-front, near-back; + forward      tail  angle (0 hangs, 1.4 straight up)
  head   tilt (rad), mouth 'shut'|'open'|'bellow'|'drink'|'lick', eyes 'open'|'lid'|'wide'|'shut'|'shock', look (-1..1)
  coat   seed picks colours, patches, horn span
Units: 1 = U px. Side body centre at (0, 0), body ~4.4 long.
python -I cow.py out.png   -> a sheet of variants"""
import os, sys, math, random
import numpy as np
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "kit2")))
from vec import Canvas, smooth, ellipse, INK, mix
from rick10 import Pen

COATS = [  # base, dark (belly/shade), patch colour, socks?, nose
    ("#b8642e", "#6e3416", "#f4ead8", True, "#e8a0a0"),    # red-brown with white patches
    ("#e9dcc0", "#a89070", "#7a4a26", False, "#e8b0a8"),   # cream with brown patches
    ("#3a3036", "#141016", "#f2ece2", True, "#d89898"),    # black with white
    ("#c8883e", "#7a4a1c", "#5a3418", False, "#e4a49c"),   # tan brindle
    ("#9a4a2a", "#4e2010", "#d8b890", True, "#e0a0a0"),    # dark red, sandy patches
    ("#ddc9a4", "#8a7454", "#b8642e", True, "#eab0a8"),    # pale dun with red
]
HORN = ("#f6ecd4", "#c8b48a", "#3a2c22")


def coat(seed):
    r = random.Random(seed); c = COATS[seed % len(COATS)]
    patches = []
    for _ in range(r.randint(2, 4)):
        patches.append((r.uniform(-1.8, 1.6), r.uniform(-0.6, 0.5), r.uniform(0.35, 0.75), r.uniform(0.3, 0.55), r.uniform(0, 3.1), r.random()))
    return dict(base=c[0], dark=c[1], patch=c[2], socks=c[3], nose=c[4], patches=patches, horn=r.uniform(1.6, 2.4), hornup=r.uniform(0.15, 0.55),
                blaze=r.random() < 0.5, r=r)


def tube(pn, pts, w0, w1, fill, lw=0.085, clip=None):
    """a tapered limb along a polyline (side outline), returns its mask"""
    P = np.array(smooth(pts, closed=False, n=10), float)
    T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9; N = np.stack([-T[:, 1], T[:, 0]], 1)
    u = np.linspace(0, 1, len(P)); w = (w0 + (w1 - w0) * u)[:, None]
    w = w * (1 + 0.12 * np.sin(u * math.pi)[:, None])   # a little muscle swell in the middle
    poly = [tuple(q) for q in np.vstack([P + N * w, (P - N * w)[::-1]])]
    return pn.shape(poly, fill, lw=lw, n=0, clip=clip)


def leg(pn, hip, ang, length, w, c, far=False, bend=0.25):
    """hip -> knee -> hoof; ang swings the whole leg (+ forward). Far legs are darker."""
    base = mix(c["base"], "#000000", 0.32) if far else c["base"]
    dark = mix(c["dark"], "#000000", 0.3) if far else c["dark"]
    hx, hy = hip
    kx, ky = hx + math.sin(ang) * length * 0.5, hy + math.cos(ang) * length * 0.5
    fx, fy = kx + math.sin(ang - bend * (1 if ang > 0 else 0.4)) * length * 0.5, ky + math.cos(ang - bend * 0.5) * length * 0.5
    m = tube(pn, [(hx, hy - 0.2), (kx, ky), (fx, fy)], w, w * 0.6, pn.grad(base, dark, (hx - 0.3, hy), (hx + 0.3, hy + 0.2)))
    if c["socks"]:
        pn.blob([(fx - 0.5, fy - 0.42), (fx + 0.5, fy - 0.38), (fx + 0.5, fy + 0.2), (fx - 0.5, fy + 0.2)],
                mix("#f4ece0", "#000000", 0.3 if far else 0.0), clip=m, n=0)
        pn.line([(fx - w * 0.6, fy - 0.4), (fx, fy - 0.36), (fx + w * 0.6, fy - 0.39)], 0.03, INK, clip=m, opacity=0.6)
    # hoof: a dark cloven wedge
    hw = w * 0.62
    pn.shape([(fx - hw, fy - 0.06), (fx + hw, fy - 0.07), (fx + hw * 1.15, fy + 0.16), (fx - hw * 1.1, fy + 0.16)], pn.grad("#4a3a34", "#1a1418", (fx, fy - 0.05), (fx, fy + 0.16)), lw=0.05, n=0)
    pn.line([(fx + 0.01, fy - 0.02), (fx + 0.02, fy + 0.15)], 0.025, "#0a0808")
    pn.line([(fx - hw * 0.6, fy - 0.03), (fx + hw * 0.3, fy - 0.04)], 0.02, "#8a7a74", opacity=0.7)
    return (fx, fy)


def horns(pn, x, y, span, up, c, rot=0.0, flip=1):
    """longhorn sweep: thick cream root, curving out and up, dark tips"""
    for sd in (-1, 1):
        pts = [(x + sd * 0.15, y), (x + sd * span * 0.35, y + 0.02), (x + sd * span * 0.7, y - up * 0.4), (x + sd * span, y - up)]
        P = np.array(smooth(pts, closed=False, n=12), float)
        T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9; N = np.stack([-T[:, 1], T[:, 0]], 1)
        u = np.linspace(0, 1, len(P)); w = (0.13 * (1 - u) ** 0.8 + 0.012)[:, None]
        poly = [tuple(q) for q in np.vstack([P + N * w, (P - N * w)[::-1]])]
        m = pn.shape(poly, pn.grad(HORN[0], HORN[1], (x, y - 0.1), (x, y + 0.12)), lw=0.045, n=0)
        tip = [tuple(q) for q in np.vstack([(P + N * w)[-9:], (P - N * w)[::-1][:9]])]
        pn.blob(tip, HORN[2], clip=m, n=0)
        pn.line([tuple(q) for q in (P - N * w * 0.3)[2:-6]], 0.018, "#ffffff", clip=m, opacity=0.7)
        for k in range(3):   # growth rings at the root
            q = P[2 + k * 2]; nn = N[2 + k * 2]
            pn.line([tuple(q + nn * 0.12), tuple(q - nn * 0.12)], 0.012, "#a8946a", clip=m, opacity=0.8)


def big_eye(pn, x, y, r, eyes, look, clip=None, side=1):
    """his animal eye: a white disc, thick ink, a big black pupil; lids for moods"""
    if eyes == "shut":
        pn.line([(x - r, y), (x, y + r * 0.35), (x + r, y)], 0.06); return
    m = pn.ell(x, y, r, r * 1.08, "#ffffff", lw=0.055)
    pr = {"wide": 0.32, "shock": 0.2}.get(eyes, 0.48)
    pn.eblob(x + look * r * 0.35, y + r * 0.08, r * pr, r * pr * 1.1, INK, clip=m)
    pn.eblob(x + look * r * 0.35 - r * 0.15, y - r * 0.12, r * 0.13, r * 0.13, "#ffffff", clip=m)
    if eyes == "lid":   # sleepy / smug: the top half lidded in coat colour
        pn.blob([(x - r * 1.2, y - r * 1.3), (x + r * 1.2, y - r * 1.3), (x + r * 1.2, y - r * 0.05), (x - r * 1.2, y + r * 0.1)], pn.cv_lidcol, clip=m, n=0)
        pn.line([(x - r * 1.05, y + r * 0.08), (x, y - r * 0.06), (x + r * 1.05, y - r * 0.04)], 0.055)
    if eyes == "shock":
        for a in (-0.9, -0.3, 0.3):   # little shock lines above
            pn.line([(x + math.sin(a) * r * 1.4, y - math.cos(a) * r * 1.4), (x + math.sin(a) * r * 1.9, y - math.cos(a) * r * 1.9)], 0.04)


def head_side(pn, c, hx, hy, tilt, mouth, eyes, look):
    """a long cow head pointing right-down, big eye high on the face, ear back, horns on the poll"""
    ca, sa = math.cos(tilt), math.sin(tilt)
    def T(u, v): return (hx + u * ca - v * sa, hy + u * sa + v * ca)
    pn.cv_lidcol = c["base"]
    # ear (behind the horn)
    em = pn.shape([T(-0.35, -0.35), T(-0.95, -0.55), T(-1.2, -0.42), T(-0.9, -0.22), T(-0.35, -0.12)], pn.grad(c["base"], c["dark"], T(-0.4, -0.3), T(-1.1, -0.4)), lw=0.05)
    pn.blob([T(-0.45, -0.28), T(-0.95, -0.44), T(-0.85, -0.3), T(-0.45, -0.2)], "#e8a4a0", clip=em, opacity=0.8)
    horns(pn, *T(-0.15, -0.5), c["horn"], c["hornup"], c, flip=1)
    sk = [T(-0.55, -0.5), T(0.1, -0.62), T(0.7, -0.45), T(1.25, -0.2), T(1.55, 0.15), T(1.6, 0.5), T(1.3, 0.72), T(0.7, 0.62), T(0.1, 0.55), T(-0.5, 0.42), T(-0.7, 0.0)]
    m = pn.shape(sk, pn.grad(mix(c["base"], "#fff2d8", 0.18), c["dark"], T(0.0, -0.5), T(0.3, 0.7)), lw=0.08, n=20)
    if c["blaze"]:
        pn.blob([T(-0.2, -0.55), T(0.35, -0.52), T(1.0, -0.22), T(1.3, 0.12), T(0.9, 0.05), T(0.3, -0.25)], c["patch"], clip=m, n=16)
    # muzzle: pink, round, nostril
    mm = pn.shape([T(1.0, 0.0), T(1.45, -0.05), T(1.68, 0.25), T(1.62, 0.6), T(1.3, 0.75), T(0.95, 0.6), T(0.85, 0.3)], pn.grad(c["nose"], mix(c["nose"], "#6a2a2a", 0.35), T(1.2, 0.0), T(1.3, 0.7)), lw=0.055, n=16, clip=None)
    pn.eblob(*T(1.42, 0.2), 0.1, 0.06, "#3a1a1e", rot=tilt + 0.6)
    pn.eblob(*T(1.25, 0.05), 0.15, 0.05, "#ffffff", clip=mm, opacity=0.45, rot=tilt)
    # mouth
    if mouth == "shut":
        pn.line([T(0.95, 0.58), T(1.2, 0.62), T(1.45, 0.66)], 0.04)
    elif mouth in ("open", "bellow", "drink", "lick"):
        op = {"open": 0.16, "bellow": 0.3, "drink": 0.12, "lick": 0.18}[mouth]
        om = pn.shape([T(0.75, 0.55), T(1.2, 0.6), T(1.55, 0.62), T(1.45, 0.62 + op), T(1.0, 0.6 + op * 1.1), T(0.75, 0.62)], "#5a1a22", lw=0.05, n=14)
        if mouth in ("lick", "drink", "bellow"):
            L = {"lick": 0.9, "drink": 0.45, "bellow": 0.25}[mouth]
            tg = [T(1.1, 0.66), T(1.4, 0.68), T(1.4 + L * 0.5, 0.72 + L * 0.35), T(1.45 + L * 0.55, 0.9 + L * 0.5), T(1.3 + L * 0.45, 0.98 + L * 0.5), T(1.2, 0.85)]
            tm = pn.shape(tg, pn.grad("#f28a9a", "#c8505e", T(1.2, 0.7), T(1.5, 1.0 + L * 0.4)), lw=0.045, n=16)
            pn.line([T(1.25, 0.72), T(1.3 + L * 0.3, 0.85 + L * 0.3)], 0.02, "#a83a4a", clip=tm, opacity=0.7)
            pn.eblob(*T(1.3 + L * 0.3, 0.8 + L * 0.3), 0.06, 0.03, "#ffd0d8", clip=tm, opacity=0.8)
    # eye high on the face, brow ridge
    ex, ey = T(0.3, -0.18)
    big_eye(pn, ex, ey, 0.24, eyes, look)
    if eyes in ("wide", "shock"):
        pn.line([T(0.05, -0.5), T(0.3, -0.58), T(0.55, -0.5)], 0.05)
    else:
        pn.line([T(0.02, -0.44), T(0.3, -0.48), T(0.58, -0.42)], 0.045)
    # forelock tuft
    pn.shape([T(-0.4, -0.55), T(-0.1, -0.72), T(0.05, -0.6), T(0.2, -0.75), T(0.25, -0.5), T(-0.2, -0.42)], c["dark"], lw=0.04, n=10)
    return m


def cow_side(cv, ox, oy, U, seed=0, bloat=0.0, skinny=0.0, legs=(0.15, -0.1, -0.1, 0.2), tail=0.0, tilt=0.35,
             mouth="shut", eyes="open", look=0.3, breathe=0.0):
    pn = Pen(cv, ox, oy, U); c = coat(seed)
    b, s = bloat, skinny * (1 - bloat)
    belly = 0.78 + 0.85 * b - 0.18 * s
    bw = 0.25 * b   # belly pushes out front and back
    # all four legs sit behind the body (the belly hides their tops, like his horse); the far pair darker
    hipF, hipB = (1.3, 0.1), (-1.5, 0.1)
    leg(pn, (hipF[0] - 0.3, hipF[1]), legs[0], 2.15, 0.21 - 0.04 * s, c, far=True)
    leg(pn, (hipB[0] - 0.25, hipB[1]), legs[1], 2.15, 0.23 - 0.04 * s, c, far=True, bend=-0.35)
    leg(pn, hipF, legs[2], 2.15, 0.23 - 0.04 * s, c)
    leg(pn, hipB, legs[3], 2.15, 0.25 - 0.04 * s, c, bend=-0.35)
    # tail (behind the rump)
    ta = tail; tx, ty = -2.15, -0.7
    tp = [(tx, ty), (tx - 0.3 - 0.3 * math.cos(ta), ty + 0.6 - 0.95 * math.sin(ta)), (tx - 0.3 - 0.2 * math.cos(ta) * 1.6, ty + 1.3 * math.cos(ta) - 1.6 * math.sin(ta))]
    pn.line(tp, 0.09, INK); pn.line(tp, 0.045, c["dark"])
    q = tp[-1]
    pn.shape([(q[0] - 0.12, q[1] - 0.1), (q[0] + 0.1, q[1] - 0.12), (q[0] + 0.14, q[1] + 0.2), (q[0], q[1] + 0.32), (q[0] - 0.16, q[1] + 0.18)],
             "#2a2024" if c["base"] != "#3a3036" else "#f2ece2", lw=0.04, n=10) if ta < 0.9 else \
        pn.shape([(q[0] - 0.14, q[1] + 0.05), (q[0] + 0.12, q[1] + 0.06), (q[0] + 0.16, q[1] - 0.2), (q[0], q[1] - 0.34), (q[0] - 0.18, q[1] - 0.18)],
                 "#2a2024" if c["base"] != "#3a3036" else "#f2ece2", lw=0.04, n=10)
    # body: back line, chest, belly (bloat), flank, rump; skinny -> hip bone bump + spine ridge
    hip_bump = 0.22 * s
    body = [(-2.05, -0.72), (-1.55, -0.92 - hip_bump), (-1.0, -0.82), (0.0, -0.84 + 0.05 * s), (0.9, -0.92), (1.55, -1.02), (2.1, -0.55), (2.25, 0.0),
            (2.05 + bw * 1.2, 0.4 + 0.25 * b), (1.6 + bw, belly * (0.72 + 0.12 * b)), (0.85 + bw * 0.4, belly * (0.95 + 0.03 * b)), (0.0, belly + 0.05 * math.sin(breathe)),
            (-0.9 - bw * 0.4, belly * (0.95 + 0.03 * b)), (-1.6 - bw, belly * (0.72 + 0.12 * b)), (-2.15 - bw * 1.2, 0.4 + 0.25 * b), (-2.35, 0.0)]
    gb = pn.grad(mix(c["base"], "#fff0d0", 0.2), c["dark"], (0, -0.9), (0, belly + 0.1))
    m = pn.shape(body, gb, lw=0.1, n=24)
    for (px, py, rx, ry, rot, k) in c["patches"]:   # coat patches, ragged
        pts = [(px + rx * (0.85 + 0.25 * math.sin(3 * a + k * 6)) * math.cos(a + rot), py + ry * (0.85 + 0.25 * math.cos(4 * a + k * 5)) * math.sin(a + rot)) for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)]
        pn.blob(pts, c["patch"], clip=m, n=8, opacity=0.95)
    # form shading: belly shade, back-light streak, rump/shoulder roundness
    pn.eblob(0.1, belly - 0.05, 2.2, 0.45 + 0.3 * b, c["dark"], clip=m, opacity=0.45, blur=0.25)
    pn.line([(-1.7, -0.68), (-0.5, -0.66), (0.6, -0.7), (1.45, -0.82)], 0.07, "#fff6e0", clip=m, opacity=0.55)
    pn.eblob(-1.6, -0.1, 0.55, 0.7, "#ffffff", clip=m, opacity=0.12, blur=0.2)
    pn.line([(1.45, -0.6), (1.2, -0.1), (1.3, 0.35)], 0.03, INK, clip=m, opacity=0.5)   # shoulder line
    pn.line([(-1.2, -0.7), (-1.55, -0.15), (-1.45, 0.3)], 0.03, INK, clip=m, opacity=0.5)   # thigh line
    if s > 0.05:   # ribs: curved ink lines on the barrel
        for k in range(5):
            x = 0.9 - k * 0.32
            pn.line([(x + 0.05, -0.35), (x - 0.08, 0.05), (x - 0.02, 0.4)], 0.035, INK, clip=m, opacity=0.65 * s)
            pn.line([(x + 0.1, -0.33), (x - 0.03, 0.05), (x + 0.03, 0.38)], 0.02, "#fff0d8", clip=m, opacity=0.4 * s)
    if b > 0.05:   # barrel sheen: a tight round highlight and a stretched-skin shade, like the bellies are full of water
        pn.eblob(-0.2, belly * 0.45, 0.9, 0.22 + 0.1 * b, "#ffffff", clip=m, opacity=0.35 * b, blur=0.12, rot=-0.08)
        pn.line([(-1.4, belly * 0.55), (-0.3, belly * 0.75), (1.1, belly * 0.6)], 0.025, INK, clip=m, opacity=0.35 * b)
    # dewlap under the neck
    pn.shape([(1.95, 0.2), (2.15, 0.45), (2.05, 0.75 + 0.1 * b), (1.8, 0.6)], gb, lw=0.05, n=10)
    # neck + a big head on its own pen (cartoon proportions: his horse's head is ~40% of the body length)
    hs = 1.35
    nk = [(1.0, -0.85), (1.7, -1.15), (2.45 + 0.35 * math.sin(tilt) * 0, -0.95), (2.55, -0.35), (2.2, 0.35), (1.6, 0.25)]
    pn.shape(nk, gb, lw=0.07, n=20)
    pn.line([(1.75, -0.95), (2.2, -0.7), (2.35, -0.3)], 0.035, INK, opacity=0.45)
    hp = Pen(cv, ox + 2.55 * U, oy - 0.75 * U, U * hs); hp.cv_lidcol = c["base"]
    head_side(hp, c, 0.0, 0.0, tilt, mouth, eyes, look)
    return pn


def cow_front(cv, ox, oy, U, seed=0, bloat=0.0, skinny=0.0, tilt=0.0, mouth="shut", eyes="open", look=0.0, tail=0.0):
    """facing the camera: round body behind, two front legs, a wide head with horns, eyes on the sides, big pink muzzle"""
    pn = Pen(cv, ox, oy, U); c = coat(seed); b, s = bloat, skinny * (1 - bloat)
    pn.cv_lidcol = c["base"]
    bw = 1.05 + 0.6 * b - 0.15 * s
    bc, bh = 1.45 + 0.15 * b, 0.95 + 0.35 * b
    for sd in (-1, 1):   # front legs: behind the chest, so the body hides their tops
        x = sd * 0.5 * (1 + 0.2 * b)
        m = tube(pn, [(x, bc), (x + sd * 0.03, 2.6), (x, 3.25)], 0.22, 0.16, pn.grad(c["base"], c["dark"], (x - 0.2, 0), (x + 0.2, 0)))
        if c["socks"]: pn.blob([(x - 0.4, 2.9), (x + 0.4, 2.9), (x + 0.4, 3.4), (x - 0.4, 3.4)], "#f4ece0", clip=m, n=0)
        fy = 3.25
        pn.shape([(x - 0.18, fy - 0.05), (x + 0.18, fy - 0.05), (x + 0.21, fy + 0.16), (x - 0.21, fy + 0.16)], pn.grad("#4a3a34", "#1a1418", (x, fy), (x, fy + 0.15)), lw=0.05, n=0)
        pn.line([(x, fy - 0.03), (x, fy + 0.15)], 0.025, "#0a0808")
    sil = [(bw * (0.78 + 0.22 * b) * math.cos(a) * (1 + 0.06 * math.cos(2 * a) * (1 - b)), bc + bh * math.sin(a) * (1 - 0.12 * (1 - b) * max(0, -math.sin(a)))) for a in np.linspace(0, 2 * math.pi, 40, endpoint=False)]
    bm = pn.shape(sil, pn.radial(mix(c["base"], "#fff0d0", 0.22), c["dark"], (-0.3 * bw, bc - 0.5 * bh), bw * 2.0), lw=0.1, n=4)
    if c["patches"]:
        px, py, rx, ry, rot, k = c["patches"][0]
        pn.blob([(px * 0.3 + rx * math.cos(a), 1.3 + py * 0.5 + ry * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 12, endpoint=False)], c["patch"], clip=bm, n=8)
    if b > 0.05:
        pn.eblob(-0.35 * bw, 1.25, 0.25, 0.4, "#ffffff", clip=bm, opacity=0.35 * b, blur=0.1)
    # head: ears + horns behind, skull, muzzle - on its own, bigger pen (cartoon head)
    pn = Pen(cv, ox, oy + 0.05 * U, U * 1.3); pn.cv_lidcol = c["base"]
    ca, sa = math.cos(tilt), math.sin(tilt)
    def T(u, v): return (u * ca - v * sa, u * sa + v * ca)
    for sd in (-1, 1):
        em = pn.shape([T(sd * 0.5, -0.35), T(sd * 1.05, -0.45), T(sd * 1.25, -0.25), T(sd * 0.95, -0.08), T(sd * 0.5, -0.1)], pn.grad(c["base"], c["dark"], T(0, -0.4), T(0, -0.05)), lw=0.05)
        pn.blob([T(sd * 0.6, -0.3), T(sd * 1.05, -0.38), T(sd * 0.95, -0.18), T(sd * 0.6, -0.16)], "#e8a4a0", clip=em, opacity=0.8)
    hx, hy = T(0, -0.62); horns(pn, hx, hy, c["horn"], c["hornup"], c)
    sk = [T(-0.55, -0.7), T(0, -0.8), T(0.55, -0.7), T(0.62, -0.1), T(0.48, 0.5), T(0, 0.62), T(-0.48, 0.5), T(-0.62, -0.1)]
    m = pn.shape(sk, pn.grad(mix(c["base"], "#fff2d8", 0.18), c["dark"], T(0, -0.7), T(0, 0.6)), lw=0.065, n=20)
    if c["blaze"]: pn.blob([T(-0.2, -0.8), T(0.2, -0.8), T(0.16, 0.1), T(0, 0.3), T(-0.16, 0.1)], c["patch"], clip=m, n=12)
    pn.shape([T(-0.35, -0.8), T(-0.05, -0.95), T(0.1, -0.82), T(0.3, -0.92), T(0.35, -0.7), T(-0.3, -0.66)], c["dark"], lw=0.04, n=10)
    for sd in (-1, 1):
        ex, ey = T(sd * 0.36, -0.22)
        big_eye(pn, ex, ey, 0.2, eyes, look)
        if eyes in ("wide", "shock"): pn.line([T(sd * 0.18, -0.5), T(sd * 0.36, -0.56), T(sd * 0.54, -0.48)], 0.05)
        else: pn.line([T(sd * 0.16, -0.44), T(sd * 0.36, -0.47), T(sd * 0.56, -0.42)], 0.045)
    mm = pn.shape([T(-0.5, 0.25), T(0, 0.12), T(0.5, 0.25), T(0.55, 0.6), T(0.3, 0.82), T(0, 0.86), T(-0.3, 0.82), T(-0.55, 0.6)],
                  pn.grad(c["nose"], mix(c["nose"], "#6a2a2a", 0.3), T(0, 0.2), T(0, 0.85)), lw=0.06, n=20)
    for sd in (-1, 1):
        pn.eblob(*T(sd * 0.22, 0.42), 0.09, 0.12, "#3a1a1e", rot=tilt + sd * 0.4)
    pn.eblob(*T(-0.15, 0.25), 0.18, 0.05, "#ffffff", clip=mm, opacity=0.45)
    if mouth == "shut":
        pn.line([T(-0.3, 0.7), T(0, 0.74), T(0.3, 0.7)], 0.04)
    else:
        op = {"open": 0.18, "bellow": 0.32, "drink": 0.12, "lick": 0.22}.get(mouth, 0.18)
        om = pn.shape([T(-0.32, 0.68), T(0, 0.7), T(0.32, 0.68), T(0.2, 0.7 + op), T(-0.2, 0.7 + op)], "#5a1a22", lw=0.05, n=12)
        if mouth in ("lick", "bellow", "drink"):
            L = {"lick": 1.1, "bellow": 0.2, "drink": 0.5}[mouth]
            tm = pn.shape([T(-0.2, 0.72), T(0.2, 0.72), T(0.24, 0.8 + L * 0.6), T(0, 0.85 + L * 0.75), T(-0.24, 0.8 + L * 0.6)], pn.grad("#f28a9a", "#c8505e", T(0, 0.7), T(0, 0.9 + L * 0.7)), lw=0.045, n=16)
            pn.line([T(0, 0.76), T(0, 0.8 + L * 0.6)], 0.02, "#a83a4a", clip=tm, opacity=0.7)
    return pn


if __name__ == "__main__":
    import vec
    vec.SS = 3
    from PIL import Image
    U = 110; W, H = 2400, 1950
    cv = Canvas(W, H)
    side = [dict(seed=0, legs=(0.3, -0.25, -0.25, 0.3), mouth="shut", eyes="lid"),
            dict(seed=1, skinny=1.0, legs=(0.05, 0.0, -0.05, 0.05), mouth="open", eyes="lid", tilt=0.6),
            dict(seed=2, bloat=1.0, legs=(0.12, -0.12, -0.1, 0.12), mouth="shut", eyes="wide", tilt=0.25),
            dict(seed=3, mouth="bellow", eyes="shut", tilt=-0.35, legs=(0.2, -0.1, -0.1, 0.2)),
            dict(seed=4, mouth="lick", eyes="open", tilt=0.5, look=1.0),
            dict(seed=5, bloat=1.0, tail=1.45, eyes="shock", mouth="open", legs=(0.0, 0.0, 0.0, 0.0))]
    for k, kw in enumerate(side):
        cow_side(cv, 330 + (k % 3) * 780, 330 + (k // 3) * 560, U * 0.62, **kw)
    for k, (sd, kw) in enumerate([(0, {}), (2, dict(mouth="lick", eyes="wide")), (1, dict(bloat=1.0, eyes="lid")), (3, dict(skinny=1.0, mouth="bellow", eyes="shut"))]):
        cow_front(cv, 320 + k * 590, 1420, U * 0.85, seed=sd, **kw)
    im = cv.out(); bg = Image.new("RGBA", im.size, (196, 186, 170, 255)); bg.alpha_composite(im); bg.convert("RGB").save(sys.argv[1]); print("wrote", sys.argv[1])
