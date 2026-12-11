"""The camera gate every new rick-match section must pass (memory: rick-camera-measured).
python -I gate.py data/x.json [more.json ...]   (json from camera_measure.py; several = pooled as one section)
Rick's middle-50%: speed median 0.04-0.08 fw/s, p90 >= 0.35, pull-out 16-24% of the time, smeared frames < 6%,
no smeared framing change."""
import json, sys
import numpy as np

def load(p):
    d = json.load(open(p)); r = d["rows"]
    med = np.median([x["lap"] for x in r])
    for x in r: x["sharp"] = x["lap"] / med if med else 1
    return d

rows, smear_changes, n_changes = [], 0, 0
for p in sys.argv[1:]:
    d = load(p); rows += d["rows"]
    for t in d["cuts"]:
        n_changes += 1
        w = [x["sharp"] for x in d["rows"] if abs(x["t"] - t) <= 0.3]
        if w and min(w) < 0.35: smear_changes += 1
ok = [x for x in rows if x["ok"]]
sp = np.array([x["speed"] for x in ok]); zm = np.array([x["zoom"] for x in ok]); sh = np.array([x["sharp"] for x in rows])
G = [("speed median", float(np.median(sp)), lambda v: 0.04 <= v <= 0.08, "0.04-0.08 fw/s"),
     ("speed p90", float(np.percentile(sp, 90)), lambda v: v >= 0.35, ">= 0.35"),
     ("pull-out time", float(np.mean(zm < -5)), lambda v: 0.16 <= v <= 0.24, "16-24%"),
     ("push-in time", float(np.mean(zm > 5)), lambda v: True, "(Rick 44%)"),
     ("smeared frames", float(np.mean(sh < 0.35)), lambda v: v < 0.06, "< 6%"),
     ("smeared changes", smear_changes, lambda v: v == 0, "0 (of %d changes)" % n_changes)]
allok = True
for name, v, test, rng in G:
    passed = test(v); allok &= passed
    print("%-16s %8.3f   %-18s %s" % (name, v, rng, "ok" if passed else "FAIL"))
print("GATE", "PASS" if allok else "FAIL")
