"""Measure the camera in a vertical short: per-frame global motion + framing changes + blur.
python -I camera_measure.py <mp4> <out.json> [--fps 12]
Global motion per frame pair: LK-tracked corners -> estimateAffinePartial2D (RANSAC) at 240x426.
  speed  = how far the FRAME CENTRE moves, in frame-widths per second (pan/truck/orbit)
  zoom   = scale change in % per second (+ = pushing in / things getting bigger, - = pulling out)
  rot    = roll in deg/s
Framing changes from ricks-clips-study/tools/cuts.py (dissolve aware), classed by how many 24 fps
frames the change is spread over: 1 = hard cut, 2+ = soft (dissolve / smear / whip).
Blur: Laplacian variance per frame / the video's median -> fraction of 'smeared' frames (< 0.35).
"""
import sys, os, json, subprocess, math
import numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "ricks-clips-study", "tools"))
from cuts import cuts as find_cuts

W, H = 240, 426
def frames(path, fps):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "fps=%g,scale=%d:%d" % (fps, W, H), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True).stdout
    n = W * H
    return [np.frombuffer(raw[i:i + n], np.uint8).reshape(H, W) for i in range(0, len(raw) - n + 1, n)]

def motion(a, b):
    p = cv2.goodFeaturesToTrack(a, 400, 0.01, 6)
    if p is None or len(p) < 12: return None
    q, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(21, 21), maxLevel=4)
    ok = st.ravel() == 1
    if ok.sum() < 12: return None
    M, inl = cv2.estimateAffinePartial2D(p[ok], q[ok], method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if M is None: return None
    s = math.hypot(M[0, 0], M[1, 0]); r = math.degrees(math.atan2(M[1, 0], M[0, 0]))
    c = np.array([W / 2, H / 2]); cm = M[:, :2] @ c + M[:, 2] - c
    return dict(dx=float(cm[0]), dy=float(cm[1]), s=float(s), r=float(r), inl=float(inl.mean()))

def main():
    path, out = sys.argv[1], sys.argv[2]
    fps = float(sys.argv[sys.argv.index("--fps") + 1]) if "--fps" in sys.argv else 12.0
    fr = frames(path, fps); N = len(fr); dur = N / fps
    cut_t, _ = find_cuts(path)
    # spread of each framing change at 24 fps (consecutive-frame diff above 30% of peak)
    f24 = frames(path, 24)
    d24 = [0.0] + [float(np.mean(cv2.absdiff(f24[i], f24[i - 1]))) for i in range(1, len(f24))]
    kinds = []
    for t in cut_t:
        i0, i1 = max(1, int((t - 0.35) * 24)), min(len(d24) - 1, int((t + 0.35) * 24))
        seg = d24[i0:i1 + 1]
        if not seg: kinds.append("hard"); continue
        srt = sorted(seg, reverse=True); pk = srt[0]; second = srt[1] if len(srt) > 1 else 0.0
        # hard cut: one frame-to-frame jump clearly bigger than every other in +-0.35 s
        kinds.append("hard" if pk >= 1.8 * max(second, 1.0) else "soft")
    near_cut = set()
    for t in cut_t:
        k = int(round(t * fps))
        for j in range(k - 2, k + 3): near_cut.add(j)
    rows = []
    for i in range(1, N):
        m = None if i in near_cut else motion(fr[i - 1], fr[i])
        lap = float(cv2.Laplacian(fr[i], cv2.CV_64F).var())
        if m is None: rows.append(dict(t=i / fps, ok=False, lap=lap)); continue
        rows.append(dict(t=i / fps, ok=True, lap=lap,
                         speed=math.hypot(m["dx"], m["dy"]) / W * fps,       # frame widths / s
                         vx=m["dx"] / W * fps, vy=m["dy"] / W * fps,
                         zoom=(m["s"] ** fps - 1) * 100.0,                    # % per s
                         rot=m["r"] * fps, inl=m["inl"]))
    json.dump(dict(path=path, fps=fps, dur=dur, cuts=cut_t, kinds=kinds, rows=rows), open(out, "w"))
    print(os.path.basename(path), "dur %.1f cuts %d (hard %d)" % (dur, len(cut_t), kinds.count("hard")))

if __name__ == "__main__":
    main()
