"""Compare Rick's camera (31 shorts) with my salted-cows full_v1. Reads data/*.json from camera_measure.py.
python -I analyse.py  ->  figs/*.png + summary.json + printed table"""
import json, glob, os, statistics as S
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
HERE = os.path.dirname(os.path.abspath(__file__)); os.makedirs(os.path.join(HERE, "figs"), exist_ok=True)
VIEWS = {}
for f in glob.glob(os.path.join(HERE, "..", "..", "ricks-clips-study", "meta", "*.info.json")):
    j = json.load(open(f, encoding="utf-8")); VIEWS[j["id"]] = (j.get("view_count") or 0, j["title"])
def load(p):
    d = json.load(open(p)); r = d["rows"]
    lap = np.array([x["lap"] for x in r]); med = np.median(lap)
    for x in r: x["sharp"] = x["lap"] / med if med else 1
    return d
rick = {os.path.basename(p)[:-5]: load(p) for p in glob.glob(os.path.join(HERE, "data", "*.json")) if "mine" not in p}
mine = load(os.path.join(HERE, "data", "mine_full_v1.json"))
LOCK_SP, LOCK_Z = 0.02, 2.0          # below both = camera effectively locked
def stats(d):
    ok = [x for x in d["rows"] if x["ok"]]
    sp = np.array([x["speed"] for x in ok]); zm = np.array([x["zoom"] for x in ok])
    locked = float(np.mean((sp < LOCK_SP) & (np.abs(zm) < LOCK_Z)))
    cuts = d["cuts"]; edges = [0] + cuts + [d["dur"]]; shots = np.diff(edges)
    sh = np.array([x["sharp"] for x in d["rows"]])
    # smear at each framing change: lowest relative sharpness within +-0.3 s
    smear = []
    for t in cuts:
        w = [x["sharp"] for x in d["rows"] if abs(x["t"] - t) <= 0.3]
        smear.append(min(w) if w else 1.0)
    return dict(dur=d["dur"], changes_per_min=len(cuts) / d["dur"] * 60, median_shot=float(np.median(shots)),
                hard=d["kinds"].count("hard"), soft=d["kinds"].count("soft"),
                locked=locked, speed_med=float(np.median(sp)), speed_p90=float(np.percentile(sp, 90)),
                zoom_abs_med=float(np.median(np.abs(zm))), push=float(np.mean(zm > 5)), pull=float(np.mean(zm < -5)),
                smeared_frames=float(np.mean(sh < 0.35)), smear_at_change=float(np.median(smear)) if smear else 1.0,
                smear_changes=int(sum(1 for s in smear if s < 0.35)))
R = {k: stats(v) for k, v in rick.items()}; M = stats(mine)
keys = ["changes_per_min", "median_shot", "locked", "speed_med", "speed_p90", "zoom_abs_med", "push", "pull", "smeared_frames", "smear_at_change"]
med = {k: float(np.median([R[v][k] for v in R])) for k in keys}
q = {k: (float(np.percentile([R[v][k] for v in R], 25)), float(np.percentile([R[v][k] for v in R], 75))) for k in keys}
hard_share = sum(R[v]["hard"] for v in R) / max(1, sum(R[v]["hard"] + R[v]["soft"] for v in R))
json.dump(dict(rick=R, mine=M, rick_median=med, rick_iqr=q, rick_hard_share=hard_share), open(os.path.join(HERE, "summary.json"), "w"), indent=1)
print("%-18s %10s %16s %10s" % ("measure", "Rick med", "Rick IQR", "full_v1"))
for k in keys: print("%-18s %10.3f %7.3f-%-8.3f %10.3f" % (k, med[k], q[k][0], q[k][1], M[k]))
print("hard-cut share of framing changes: Rick %.0f%%, mine %d/%d" % (hard_share * 100, M["hard"], M["hard"] + M["soft"]))
print("framing changes that smear (sharpness < 0.35): Rick %d of %d, mine %d of %d" % (
    sum(R[v]["smear_changes"] for v in R), sum(R[v]["hard"] + R[v]["soft"] for v in R), M["smear_changes"], M["hard"] + M["soft"]))

# ---------- fig 1: timelines
def sm(y, k=5): return np.convolve(y, np.ones(k) / k, mode="same")
show = [("VS1Z_Q-Klt8", "Rick #1 (35M) Ancient Jar"), ("TRUkQ1wbV2E", "Rick: How Mine Salting Worked (6.7M)"), ("7xS87iActkU", "Rick #2 (30M) Railroads")]
fig, ax = plt.subplots(len(show) + 1, 2, figsize=(18, 13), sharex=True)
for i, (d, name) in enumerate([(rick[k], n) for k, n in show if k in rick] + [(mine, "MINE: salted cows full_v1 (rejected)")]):
    r = [x for x in d["rows"]]; t = np.array([x["t"] for x in r])
    sp = np.array([x.get("speed", np.nan) for x in r]); zm = np.array([x.get("zoom", np.nan) for x in r])
    sh = np.array([x["sharp"] for x in r])
    c = "C3" if "MINE" in name else "C0"
    ax[i, 0].plot(t, sp, c, lw=1); ax[i, 0].set_ylim(0, 0.8); ax[i, 0].set_ylabel("pan speed\nframe widths/s")
    ax[i, 1].plot(t, zm, c, lw=1); ax[i, 1].axhline(0, color="k", lw=0.5); ax[i, 1].set_ylim(-120, 120); ax[i, 1].set_ylabel("zoom %/s\n+ push in / - pull out")
    for a in ax[i]:
        a.set_title(name, fontsize=10, loc="left")
        for tc, kd in zip(d["cuts"], d["kinds"]): a.axvline(tc, color="red" if kd == "hard" else "purple", lw=0.8, alpha=0.6)
        bad = t[sh < 0.35]
        a.scatter(bad, np.full(len(bad), a.get_ylim()[1] * 0.92), s=6, color="orange", zorder=5)
ax[-1, 0].set_xlabel("time (s)"); ax[-1, 1].set_xlabel("time (s)")
fig.suptitle("Camera over time. Red line = hard cut, purple = soft change (dissolve / my whip). Orange dots = smeared frames (sharpness < 35% of the video's median). Gaps = framing changes (motion not measurable).", fontsize=11)
fig.tight_layout(); fig.savefig(os.path.join(HERE, "figs", "1_timelines.png"), dpi=80)

# ---------- fig 2: distributions
fig, ax = plt.subplots(2, 3, figsize=(18, 10))
def pool(k, src): return np.concatenate([[x[k] for x in d["rows"] if x["ok"]] for d in src])
rs, ms = pool("speed", rick.values()), pool("speed", [mine])
rz, mz = pool("zoom", rick.values()), pool("zoom", [mine])
bins = np.linspace(0, 0.6, 31)
ax[0, 0].hist(rs, bins, density=True, alpha=0.6, label="Rick (31 shorts)"); ax[0, 0].hist(ms, bins, density=True, alpha=0.6, color="C3", label="mine")
ax[0, 0].set_title("How fast the frame travels (pan/truck/orbit)"); ax[0, 0].set_xlabel("frame widths per second"); ax[0, 0].legend()
bins = np.linspace(-100, 100, 41)
ax[0, 1].hist(rz, bins, density=True, alpha=0.6); ax[0, 1].hist(mz, bins, density=True, alpha=0.6, color="C3")
ax[0, 1].set_title("Push in (+) / pull out (-) speed"); ax[0, 1].set_xlabel("% scale change per second")
names = ["locked", "push", "pull"]; x = np.arange(3)
ax[0, 2].bar(x - 0.2, [med[n] * 100 for n in names], 0.4, label="Rick median"); ax[0, 2].bar(x + 0.2, [M[n] * 100 for n in names], 0.4, color="C3", label="mine")
ax[0, 2].errorbar(x - 0.2, [med[n] * 100 for n in names], yerr=[[100 * (med[n] - q[n][0]) for n in names], [100 * (q[n][1] - med[n]) for n in names]], fmt="none", color="k")
ax[0, 2].set_xticks(x); ax[0, 2].set_xticklabels(["camera locked", "pushing in (>5%/s)", "pulling out (>5%/s)"]); ax[0, 2].set_ylabel("% of time"); ax[0, 2].legend()
ax[0, 2].set_title("Share of time the camera is doing each")
shots_r = np.concatenate([np.diff([0] + d["cuts"] + [d["dur"]]) for d in rick.values()]); shots_m = np.diff([0] + mine["cuts"] + [mine["dur"]])
bins = np.linspace(0, 8, 33)
ax[1, 0].hist(shots_r, bins, density=True, alpha=0.6); ax[1, 0].hist(shots_m, bins, density=True, alpha=0.6, color="C3")
ax[1, 0].set_title("Time between framing changes"); ax[1, 0].set_xlabel("seconds")
shr, shm = pool("sharp", rick.values()) if False else np.concatenate([[x["sharp"] for x in d["rows"]] for d in rick.values()]), np.array([x["sharp"] for x in mine["rows"]])
bins = np.linspace(0, 2.5, 26)
ax[1, 1].hist(shr, bins, density=True, alpha=0.6); ax[1, 1].hist(shm, bins, density=True, alpha=0.6, color="C3")
ax[1, 1].axvline(0.35, color="k", ls="--"); ax[1, 1].set_title("Frame sharpness vs the video's median (left of dashed = smeared)"); ax[1, 1].set_xlabel("relative sharpness")
lab = ["hard cut", "dissolve / soft", "smeared change"]
rh = sum(R[v]["hard"] for v in R); rsft = sum(R[v]["soft"] for v in R); rsm = sum(R[v]["smear_changes"] for v in R)
ax[1, 2].bar([0, 1, 2], [rh / (rh + rsft) * 100, rsft / (rh + rsft) * 100, rsm / (rh + rsft) * 100], 0.4, label="Rick")
tm = M["hard"] + M["soft"]
ax[1, 2].bar([0.4, 1.4, 2.4], [M["hard"] / tm * 100, M["soft"] / tm * 100, M["smear_changes"] / tm * 100], 0.4, color="C3", label="mine")
ax[1, 2].set_xticks([0.2, 1.2, 2.2]); ax[1, 2].set_xticklabels(lab); ax[1, 2].set_ylabel("% of framing changes"); ax[1, 2].legend()
ax[1, 2].set_title("How the picture changes framing")
fig.tight_layout(); fig.savefig(os.path.join(HERE, "figs", "2_distributions.png"), dpi=80)

# ---------- fig 3: anatomy around a framing change
def around(d, k):
    out = []
    for tc in d["cuts"]:
        rr = [(x["t"] - tc, x[k]) for x in d["rows"] if x["ok"] and abs(x["t"] - tc) <= 2.0]
        out += rr
    return out
fig, ax = plt.subplots(1, 2, figsize=(16, 5))
for src, c, lab in [(list(rick.values()), "C0", "Rick"), ([mine], "C3", "mine")]:
    for j, k in enumerate(["zoom", "speed"]):
        pts = [p for d in src for p in around(d, k)]
        b = np.linspace(-2, 2, 21); mid = (b[1:] + b[:-1]) / 2
        y = [np.median([v for tt, v in pts if lo <= tt < hi] or [np.nan]) for lo, hi in zip(b[:-1], b[1:])]
        ax[j].plot(mid, y, c, marker="o", label=lab)
ax[0].axhline(0, color="k", lw=0.5); ax[0].set_title("Median push(+)/pull(-) around a framing change"); ax[0].set_ylabel("% per s"); ax[0].set_xlabel("seconds from the change")
ax[1].set_title("Median frame speed around a framing change"); ax[1].set_ylabel("frame widths per s"); ax[1].set_xlabel("seconds from the change")
for a in ax: a.axvline(0, color="purple", lw=1); a.legend()
fig.tight_layout(); fig.savefig(os.path.join(HERE, "figs", "3_around_changes.png"), dpi=80)
print("figs written")
