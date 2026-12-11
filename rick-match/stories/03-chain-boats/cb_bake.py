"""Bake 03-chain-boats slots (slot1_hook .. slot10_payoff) into shots/<slot>/ for parallel shot_render.py.
Usage:
    python -I cb_bake.py --plan            -> computes exact slot frame ranges from audio/vo_words.json -> shots/slots.json
    blender -b -y --factory-startup -P cb_bake.py -- --slot slot1_hook
"""
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PROJ = os.path.abspath(os.path.join(ROOT, ".."))
for p in (HERE, ROOT, os.path.join(ROOT, "kit2"), os.path.join(HERE, "rig")):
    if p not in sys.path:
        sys.path.insert(0, p)

FPS = 24
WORDS_PATH = os.path.join(PROJ, "audio", "vo_words.json")
AUDIO_PATH = os.path.join(PROJ, "audio", "vo_master.wav")


def _norm(w):
    return "".join(c for c in w.lower() if c.isalnum())


def compute_slots(words):
    """Split VO deterministically into 10 coherent visual slots anchored strictly to spoken script words."""
    def find_phrase(seq, start_idx=0):
        tgt = [_norm(x) for x in seq.split()]
        for i in range(start_idx, len(words) - len(tgt) + 1):
            if [_norm(words[i + k]["w"]) for k in range(len(tgt))] == tgt:
                return i
        raise RuntimeError(f"Anchor phrase not found in words.json: {seq!r}")

    i1 = 0
    i2 = find_phrase("You see early", i1 + 5)
    i3 = find_phrase("So in 1866", i2 + 10)
    i4 = find_phrase("Blacksmiths hammered", i3 + 5)
    i5 = find_phrase("Rival skippers still", i4 + 5)
    i6 = find_phrase("Without grip on", i5 + 5)
    i7 = find_phrase("Then one foggy", i6 + 5)
    i8 = find_phrase("You see rushing", i7 + 10)
    i9 = find_phrase("By wrapping that", i8 + 5)
    i10 = find_phrase("For eighty years", i9 + 10)

    bounds = [
        ("slot1_hook", 0.0, words[i2]["s"]),
        ("slot2_stakes", words[i2]["s"], words[i3]["s"]),
        ("slot3_deploy", words[i3]["s"], words[i4]["s"]),
        ("slot4_forge", words[i4]["s"], words[i5]["s"]),
        ("slot5_under", words[i5]["s"], words[i6]["s"]),
        ("slot6_coal", words[i6]["s"], words[i7]["s"]),
        ("slot7_turn", words[i7]["s"], words[i8]["s"]),
        ("slot8_cutaway", words[i8]["s"], words[i9]["s"]),
        ("slot9_winch", words[i9]["s"], words[i10]["s"]),
        ("slot10_payoff", words[i10]["s"], words[-1]["e"] + 0.65),
    ]
    out = []
    f_cursor = 1
    for idx, (name, t0, t1) in enumerate(bounds):
        if idx < len(bounds) - 1:
            f_next = int(round(t1 * FPS)) + 1
            nf = max(24, f_next - f_cursor)
        else:
            f_end_total = int(round(t1 * FPS)) + 1
            nf = max(24, f_end_total - f_cursor + 1)
        out.append({
            "slot": name,
            "t0": round(t0, 4),
            "t1": round(t1, 4),
            "f_global_start": f_cursor,
            "nf": nf,
        })
        f_cursor += nf
    return out


if "--plan" in sys.argv:
    words = json.load(open(WORDS_PATH, encoding="utf-8"))
    slots = compute_slots(words)
    os.makedirs(os.path.join(HERE, "shots"), exist_ok=True)
    out_p = os.path.join(HERE, "shots", "slots.json")
    json.dump({"fps": FPS, "total_frames": sum(s["nf"] for s in slots), "slots": slots}, open(out_p, "w"), indent=2)
    print("Planned slots ->", out_p, json.dumps(slots, indent=2), flush=True)
    sys.exit(0)


# ============================================================== Blender bake path
import bpy
from mathutils import Vector, Matrix
import cb_sets as CS
import props_lib as P
import r4lib as R4
import shotlib as SL
import toonrig as TR
import chars.cast as CAST

a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(k, d=None):
    return a[a.index(k) + 1] if k in a else d


SLOT = arg("--slot", "slot1_hook")
words = json.load(open(WORDS_PATH, encoding="utf-8"))
slots = compute_slots(words)
META_SLOT = next(s for s in slots if s["slot"] == SLOT)
NF = META_SLOT["nf"]
T0 = META_SLOT["t0"]
T1 = META_SLOT["t1"]
SHOT_DIR = os.path.abspath(arg("--shot", os.path.join(HERE, "shots", SLOT)))
os.makedirs(SHOT_DIR, exist_ok=True)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def smooth(x0, x1, f):
    return ease((f - x0) / max(1e-6, (x1 - x0)))


def V(*c):
    return Vector(c)


def f_of(phrase, fallback_frac=0.5):
    tgt = [_norm(x) for x in phrase.split()]
    for i in range(len(words) - len(tgt) + 1):
        if [_norm(words[i + k]["w"]) for k in range(len(tgt))] == tgt:
            return max(1, min(NF, int(round((words[i]["s"] - T0) * FPS)) + 1))
    return max(1, min(NF, int(round(NF * fallback_frac))))


def span_of(phrase_a, phrase_b):
    ta, tb = None, None
    ta_w = [_norm(x) for x in phrase_a.split()]
    tb_w = [_norm(x) for x in phrase_b.split()]
    for i in range(len(words) - len(ta_w) + 1):
        if [_norm(words[i + k]["w"]) for k in range(len(ta_w))] == ta_w:
            ta = words[i]["s"]
            break
    for i in range(len(words) - len(tb_w) + 1):
        if [_norm(words[i + k]["w"]) for k in range(len(tb_w))] == tb_w:
            tb = words[i + len(tb_w) - 1]["e"]
            break
    return [(ta or T0, tb or T1)]


def apply_expr(t, f, expr_name, **extra):
    p = dict(CAST.EXPR[expr_name])
    mname = p.pop("mouth", None)
    if mname and mname in CAST.MOUTH_P:
        p.update(CAST.MOUTH_P[mname])
    for k, v in p.items():
        if isinstance(v, bool):
            p[k] = 1.0 if v else 0.0
    p.update(extra)
    t.key(f, **p)


def key_walk(t, root_fn, f_a, f_b, stride=0.85):
    dist = 0.0
    prev = root_fn(f_a)
    for f in range(f_a, f_b + 1, 3):
        cur = root_fn(f)
        dist += (cur - prev).length
        prev = cur
        ph = (dist / stride) * 2.0 * math.pi
        if (cur - root_fn(max(f_a, f - 1))).length < 1e-4:
            t.key(f, lLx=-0.28, lLy=0.0, lRx=0.28, lRy=0.0, hop=0.0)
        else:
            sL = math.sin(ph)
            sR = math.sin(ph + math.pi)
            t.key(f,
                  lLx=-0.2 + 0.42 * sL, lLy=max(0.0, 0.22 * math.cos(ph)),
                  lRx=0.2 + 0.42 * sR, lRy=max(0.0, 0.22 * math.cos(ph + math.pi)),
                  hop=0.06 * abs(math.sin(ph)))


def anim_river_flow(W, f_speed=0.14):
    """Smoothly drift foam crests downstream (-X = Left) in every river frame."""
    def _hook(f):
        for fo, fx0, fy0 in W.get("foams", []):
            x = ((fx0 - f * f_speed + 24.0) % 48.0) - 24.0
            z = -0.02 + 0.025 * math.sin(f * 0.18 + fx0)
            fo.location = (x, fy0, z)
    HOOK_FNS.append(_hook)


def anim_paddle(pb, x0, v_x, wheel_rad_per_f, y_pos=10.5):
    """Animate paddleboat movement + spinning twin paddlewheels + puffing smoke."""
    def _hook(f):
        u = (f - 1) / max(1, NF - 1)
        x = x0 + v_x * u
        bob = 0.045 * math.sin(f * 0.21)
        roll = math.radians(1.6 * math.sin(f * 0.17))
        pb["root"].location = (x, y_pos, bob)
        pb["root"].rotation_euler = (roll, math.radians(0.8 * math.cos(f * 0.15)), 0.0)
        for wh in pb["wheels"]:
            wh.rotation_euler = (0.0, f * wheel_rad_per_f, 0.0)
        for k, so in enumerate(pb["puffs"]):
            t = ((f * 0.032) + k / len(pb["puffs"])) % 1.0
            so.location = (0.4 - 2.6 * t, 0.2 * math.sin(t * 5.0), 4.4 + 2.4 * t)
            sc_ = 0.45 + 1.3 * t
            so.scale = (sc_, sc_, sc_)
            so.hide_render = (t > 0.92)
    HOOK_FNS.append(_hook)


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    CS.render_settings(samples=8, w=1080, h=1920)
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start = 1
    sc.frame_end = NF
    sc.render.use_persistent_data = True
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.sensor_fit = "AUTO"
    cam.data.sensor_width = 36.0
    cam.data.clip_start = 0.03
    cam.data.clip_end = 450.0
    cam.rotation_mode = "QUATERNION"
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_blades = 7
    cam.data.dof.aperture_fstop = 4.0
    return sc, cam


sc, cam = setup_scene()
TOONS = []
HOOK_FNS = []
CAM_FLOW = "FlowCamL"

# ============================================================== 10-SLOT CHOREOGRAPHY
if SLOT == "slot1_hook":
    # Day Magdeburg Quay: lowering heavy forged chain off flat barge into river + captains laughing!
    W = CS.build_river_world(mode="day", seed=11)
    anim_river_flow(W, 0.14)
    barge = CS.build_barge("hook_barge", loc=(-1.2, 7.6, 0.0), tag=False)
    hanging_chain = CS.build_chain_segment(
        "hook_chain",
        [(-1.2, 6.2, 1.35), (-0.4, 6.3, 1.1), (0.3, 6.4, 0.5), (0.6, 6.5, -0.35), (0.8, 6.6, -1.25)],
        link_len=0.22, link_r=0.075, thick=0.025,
    )
    f_mock = f_of("Dock captains", 0.52)

    KEYS = [
        (1, V(-0.8, 0.8, 2.15), V(-0.4, 6.6, 0.95), 25.0),               # Frame 0 thumbnail: crew + heavy chain + barge!
        (max(16, f_mock - 22), V(-1.4, 1.0, 1.95), V(-0.6, 6.4, 0.90), 26.5),
        (min(NF - 8, f_mock + 22), V(-3.8, -0.6, 1.68), V(-1.8, 3.4, 1.25), 24.5),  # Smooth ~44f sweep to laughing captains
        (NF, V(-3.65, -0.5, 1.70), V(-1.75, 3.4, 1.28), 25.0),
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    eng = TR.Toon("eng", "eng", 1.74, W["key"], cam, seed=1, root=lambda f: V(-1.6, 6.9, 0.96))
    crew1 = TR.Toon("crew1", "crew1", 1.70, W["key"], cam, seed=2, root=lambda f: V(-0.2, 6.8, 0.96))
    capt1 = TR.Toon("capt1", "capt1", 1.76, W["key"], cam, seed=3, root=lambda f: V(-2.6, 3.4, 0.36))
    capt2 = TR.Toon("capt2", "capt2", 1.72, W["key"], cam, seed=4, root=lambda f: V(-1.2, 3.5, 0.36))
    TOONS = [eng, crew1, capt1, capt2]

    apply_expr(eng, 1, "sly", look=-0.4)
    apply_expr(eng, f_mock + 10, "smirk")
    eng.key(1, lean=6.0, aRx=0.6, aRy=2.1, fR=1.0)
    apply_expr(crew1, 1, "grin")
    crew1.key(1, lean=14.0, aLx=-0.4, aLy=1.8, aRx=0.45, aRy=1.25)
    crew1.key(24, lean=18.0, squash=0.92, aLx=-0.45, aLy=1.55, aRx=0.45, aRy=1.10)
    crew1.key(48, lean=10.0, squash=1.0, aLx=-0.35, aLy=1.85, aRx=0.45, aRy=1.35)

    apply_expr(capt1, 1, "shock", look=0.5)
    apply_expr(capt1, max(12, f_mock - 4), "laugh", look=0.4)
    capt1.key(1, turn=0.35, dir=1.0, aRx=0.7, aRy=2.0)
    capt1.key(f_mock + 6, lean=-12.0, hop=0.14, aRx=0.9, aRy=2.65, fR=1.0)
    capt1.key(NF - 10, lean=6.0, hop=0.04, aRx=0.75, aRy=2.3, fR=1.0)
    capt1.speak(span_of("You'll sink", "boat"), T0, WORDS_PATH, AUDIO_PATH, FPS, nf=NF)

    apply_expr(capt2, 1, "shock", look=0.4)
    apply_expr(capt2, f_mock, "laugh", look=0.3)
    capt2.key(1, turn=-0.25, dir=-1.0)
    capt2.key(f_mock + 10, lean=-10.0, hop=0.12, aLx=-0.7, aLy=2.3, fL=1.0)

    def _hook1(f):
        dz = -0.55 * smooth(4, max(38, f_mock), f)
        hanging_chain.location = (0, 0, dz)
        barge.location = (-1.2, 7.6, 0.04 * math.sin(f * 0.22))
    HOOK_FNS.append(_hook1)


elif SLOT == "slot2_stakes":
    # Overcast rapids: paddleboat forced -X backward + draft horses slipping on wet mud + spinning paddles near rocks
    W = CS.build_river_world(mode="overcast", seed=22)
    anim_river_flow(W, 0.22)
    pb = CS.build_paddle_boat("stakes_pb", loc=(2.5, 11.5, 0.0))
    barge = CS.build_barge("stakes_barge", loc=(-6.5, 11.5, 0.0), tag=True)
    # Towrope between towpath horses (y=1.8) and barge (y=10.2)
    h1 = CS.build_horse("horse1", loc=(-2.2, 1.9, 0.12), color="#6e3e24", seed=1)
    h2 = CS.build_horse("horse2", loc=(-0.2, 2.2, 0.12), color="#4a2e20", seed=2)
    # Dynamic towrope anchored at (0,0,0)->(0,0,1) so _hook2 aims & stretches it seamlessly between horse & barge!
    rope1 = CS.build_rope("towrope", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), r=0.030)
    rope1.rotation_mode = "QUATERNION"

    f_horses = f_of("Horses slipped", 0.34)
    f_wheels = f_of("Even giant wooden", 0.66)

    KEYS = [
        (1, V(-1.2, -1.2, 2.35), V(-0.6, 11.2, 1.2), 25.0),               # Tracking river paddleboat + barge dragged -X!
        (max(18, f_horses - 22), V(-2.8, -1.0, 2.05), V(-2.8, 11.2, 1.1), 26.0),
        (f_horses + 22, V(-3.8, -1.8, 1.62), V(-1.4, 2.1, 1.15), 27.5),   # Smooth crane-pan onto straining towpath horses!
        (max(f_horses + 30, f_wheels - 20), V(-1.8, -1.4, 1.65), V(-0.8, 2.2, 1.15), 28.0),
        (min(NF - 12, f_wheels + 24), V(-2.4, 0.2, 1.75), V(-1.0, 10.6, 0.78), 44.0),  # Smooth zoom/push to spinning red paddlewheels!
        (NF, V(-3.4, 0.2, 1.75), V(-2.2, 10.8, 0.80), 45.0),
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    crew1 = TR.Toon("crew1", "crew1", 1.70, W["key"], cam, seed=5,
                    root=lambda f: V(-3.6 - 0.55 * smooth(f_horses, f_wheels, f), 1.6, 0.15))
    capt1 = TR.Toon("capt1", "capt1", 1.76, W["key"], cam, seed=6,
                    root=lambda f: V(2.4 - 4.2 * smooth(1, NF, f) - 0.8, 10.5, 1.15))
    TOONS = [crew1, capt1]

    apply_expr(crew1, 1, "panic")
    crew1.key(f_horses, lean=-18.0, aRx=0.8, aRy=2.1, aLx=-0.6, aLy=2.0, fR=1.0)
    crew1.key(f_horses + 22, lean=20.0, hop=0.12, squash=0.90)
    apply_expr(capt1, 1, "panic")
    capt1.key(f_wheels, lean=-14.0, aLx=-0.85, aLy=2.8, aRx=0.85, aRy=2.8)

    # Paddleboat & barge drift BACKWARD (-X: right -> left) against furious current!
    anim_paddle(pb, x0=2.4, v_x=-4.2, wheel_rad_per_f=0.45, y_pos=11.5)

    def _hook2(f):
        u = smooth(1, NF, f)
        barge.location = (-6.5 - 4.2 * u, 11.5, 0.05 * math.sin(f * 0.24))
        # Horses strain right (+X) and slip backward slightly in mud
        slip = -0.35 * smooth(f_horses, f_horses + 30, f) + 0.15 * smooth(f_horses + 30, f_wheels, f)
        for idx, ho in enumerate((h1, h2)):
            ho["root"].location = (-2.2 + idx * 2.0 + slip, 1.9 + idx * 0.3, 0.12 + 0.04 * abs(math.sin(f * 0.35 + idx)))
            ho["root"].rotation_euler = (0.0, math.radians(-8.0 if f_horses <= f <= f_wheels else 0.0), 0.0)
            ph = f * 0.42 + idx * 1.4
            for ln, amp in (("fl", 28), ("fr", -28), ("bl", -26), ("br", 26)):
                ho["legs"][ln].rotation_euler = (0.0, math.radians(amp * math.sin(ph)), 0.0)
            ho["tail"].rotation_euler = (0.0, math.radians(15 * math.sin(f * 0.3)), 0.0)
        p_h = V(-2.2 + slip + 0.3, 2.1, 1.18)
        p_b = V(-6.5 - 4.2 * u + 2.6, 10.2, 0.92)
        dv = p_b - p_h
        rope1.location = p_h
        rope1.rotation_quaternion = dv.normalized().to_track_quat("Z", "Y")
        rope1.scale = (1.0, 1.0, dv.length)
    HOOK_FNS.append(_hook2)


elif SLOT == "slot3_deploy":
    # Day Magdeburg 1866: engineers lower coil after coil of heavy forged chain off barge into river
    W = CS.build_river_world(mode="day", seed=31)
    anim_river_flow(W, 0.14)
    barge = CS.build_barge("deploy_barge", loc=(0.5, 8.2, 0.0), tag=False)
    chain_pile = CS.build_chain_segment(
        "deploy_pile",
        [(-1.2, 7.6, 1.15), (-0.4, 7.2, 1.25), (0.5, 7.0, 1.18), (1.2, 6.7, 0.65), (1.6, 6.5, -0.3), (2.2, 6.5, -1.2)],
        link_len=0.20, link_r=0.075, thick=0.025,
    )
    KEYS = [
        (1, V(-4.4, -0.6, 1.75), V(-3.5, 3.2, 1.45), 27.0),    # Establish painted "MAGDEBURG QUAY · 1866" sign!
        (max(18, int(NF * 0.42)), V(-1.6, 1.8, 2.2), V(0.4, 7.0, 1.1), 26.0),  # Glide to barge lowering links
        (NF, V(0.8, 2.1, 2.05), V(1.3, 6.6, 0.35), 29.0),
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    eng = TR.Toon("eng", "eng", 1.74, W["key"], cam, seed=7, root=lambda f: V(-0.6, 7.3, 0.96))
    crew1 = TR.Toon("crew1", "crew1", 1.70, W["key"], cam, seed=8, root=lambda f: V(1.1, 7.2, 0.96))
    TOONS = [eng, crew1]
    apply_expr(eng, 1, "proud")
    eng.key(1, aRx=0.85, aRy=2.3, fR=1.0)
    eng.key(int(NF * 0.6), lean=8.0, aRx=0.95, aRy=2.0, fR=1.0)
    apply_expr(crew1, 1, "grin")
    crew1.key(1, lean=10.0, aLx=-0.45, aLy=2.0, aRx=0.45, aRy=1.8)
    crew1.key(NF // 2, lean=16.0, squash=0.92, aRx=0.55, aRy=1.3)

    def _hook3(f):
        chain_pile.location = (0.0, 0.0, -0.18 * smooth(10, NF, f))
        barge.location = (0.5 + 1.2 * smooth(1, NF, f), 8.2, 0.04 * math.sin(f * 0.18))
    HOOK_FNS.append(_hook3)


elif SLOT == "slot4_forge":
    # Warm fiery Magdeburg Blacksmith Foundry + Hammer blows + Gold sparks + 415 MILES -> BOHEMIA Wall Map!
    W = CS.build_forge_world(seed=41)
    f_map = max(48, min(NF - 16, f_of("415 miles", 0.58)))
    KEYS = [
        (1, V(-0.8, -0.8, 1.55), V(0.1, 2.7, 1.25), 28.0),             # Anvil + blacksmith smithing glowing chain link!
        (max(18, f_map - 20), V(-0.4, -0.4, 1.52), V(0.2, 2.7, 1.12), 31.0),
        (f_map + 8, V(1.75, 1.85, 2.35), V(1.75, 4.88, 2.35), 32.0),   # Pull & land squarely on 415 MILES -> BOHEMIA map!
        (NF, V(1.78, 1.95, 2.35), V(1.75, 4.88, 2.35), 33.0),          # Hold steady to read!
    ]
    CAM_FLOW = "ease"
    PATH = SL.EaseCam(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    smith = TR.Toon("smith", "smith", 1.76, W["key"], cam, seed=9, root=lambda f: V(-0.35, 2.25, 0.0))
    TOONS = [smith]
    apply_expr(smith, 1, "rage")
    apply_expr(smith, f_map, "proud")
    f_strike1 = 22
    f_strike2 = max(36, f_map - 18)
    smith.key(1, lean=-12.0, aRx=0.85, aRy=2.95, fR=1.0)
    smith.key(f_strike1, lean=14.0, squash=0.90, aRx=0.55, aRy=1.25, fR=1.0)
    smith.key(f_strike1 + 12, lean=-10.0, squash=1.0, aRx=0.85, aRy=2.9, fR=1.0)
    smith.key(f_strike2, lean=14.0, squash=0.90, aRx=0.55, aRy=1.25, fR=1.0)

    def _hook4(f):
        # Animate hammer & spark bursts cleanly on strike frames (0->scale up over >=4f)
        if f <= f_strike1 + 6:
            hang = 52.0 - 65.0 * smooth(8, f_strike1, f)
        else:
            hang = -13.0 + 65.0 * smooth(f_strike1 + 6, f_strike1 + 14, f) - 65.0 * smooth(f_strike1 + 16, f_strike2, f)
        W["hammer"].rotation_euler = (0.0, math.radians(hang), 0.0)
        W["fire_pt"].data.energy = 230.0 + 60.0 * math.sin(f * 0.45)
        for k, so in enumerate(W["sparks"]):
            t1 = (f - f_strike1) / 14.0
            t2 = (f - f_strike2) / 14.0
            t = t1 if 0.0 <= t1 <= 1.0 else (t2 if 0.0 <= t2 <= 1.0 else -1.0)
            if t < 0.0:
                so.hide_render = True
                so.scale = (0.001, 0.001, 0.001)
            else:
                so.hide_render = False
                ang = k * (2.0 * math.pi / len(W["sparks"]))
                so.location = (0.3 + math.cos(ang) * 0.9 * t, 2.55 + math.sin(ang) * 0.35 * t, 0.96 + 0.8 * t - 1.1 * t * t)
                sc_ = max(0.05, 1.3 * (1.0 - t))
                so.scale = (sc_, sc_, sc_)
    HOOK_FNS.append(_hook4)


elif SLOT == "slot5_under":
    # Deep-Blue Underwater Riverbed: endless rusty iron chain snaking across dark silt
    W = CS.build_underwater_world(seed=51)
    KEYS = [
        (1, V(-7.5, 1.2, 1.65), V(-2.0, 6.2, 0.25), 26.0),
        (NF // 2, V(0.0, 1.6, 1.35), V(2.0, 6.2, 0.25), 28.0),
        (NF, V(6.5, 1.4, 1.45), V(8.5, 6.2, 0.3), 27.0),
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    # Subtle water silt current wobble so scene stays alive
    def _hook5(f):
        W["sun"].data.energy = 5.2 + 0.45 * math.sin(f * 0.16)
    HOOK_FNS.append(_hook5)


elif SLOT == "slot6_coal":
    # Sunset/Dusk River: ordinary paddle tug burning dark coal clouds and stalling in rapids!
    W = CS.build_river_world(mode="sunset", seed=61)
    anim_river_flow(W, 0.22)
    pb = CS.build_paddle_boat("coal_pb", loc=(0.5, 10.5, 0.0))
    barge = CS.build_barge("coal_barge", loc=(-8.5, 10.5, 0.0), tag=False)

    KEYS = [
        (1, V(2.6, 3.8, 2.2), V(0.6, 10.5, 2.2), 25.0),
        (NF // 2, V(0.4, 4.4, 2.0), V(-0.6, 10.5, 2.1), 27.0),
        (NF, V(-1.8, 5.0, 1.7), V(-1.8, 10.5, 1.5), 29.0),
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    capt2 = TR.Toon("capt2", "capt2", 1.72, W["key"], cam, seed=10,
                    root=lambda f: V(0.5 - 2.2 * smooth(1, NF, f) - 0.6, 9.7, 1.15))
    TOONS = [capt2]
    apply_expr(capt2, 1, "rage")
    capt2.key(1, lean=-10.0, aLx=-0.8, aLy=2.5, fL=1.0)
    capt2.key(NF // 2, lean=14.0, hop=0.08, aRx=0.85, aRy=2.7)

    anim_paddle(pb, x0=0.5, v_x=-2.2, wheel_rad_per_f=0.55, y_pos=10.5)

    def _hook6(f):
        barge.location = (-8.5 - 2.2 * smooth(1, NF, f), 10.5, 0.04 * math.sin(f * 0.2))
    HOOK_FNS.append(_hook6)


elif SLOT == "slot7_turn":
    # Foggy Dawn Elbe: flat iron Chain Tug emerges from morning mist with ZERO paddles/propellers, bow boom dips & hooks chain!
    W = CS.build_river_world(mode="dawn", seed=71)
    anim_river_flow(W, 0.12)
    tug = CS.build_chain_tug("dawn_tug", loc=(-5.0, 11.2, 0.0))
    river_chain = CS.build_chain_segment(
        "dawn_rchain",
        [(x, 11.2, -0.42 if x > 3.2 else -0.85) for x in range(-18, 22, 2)],
        link_len=0.22, link_r=0.075, thick=0.025,
    )
    f_boom = f_of("An iron boom", 0.52)

    KEYS = [
        (1, V(-4.0, 2.8, 1.95), V(-3.8, 11.2, 1.45), 25.0),             # Wide dawn mist reveal of flat propellerless hull
        (max(18, f_boom - 14), V(0.8, 3.6, 1.75), V(1.2, 11.2, 1.35), 27.0),
        (f_boom + 16, V(5.2, 5.6, 1.45), V(5.6, 11.2, 0.95), 33.0),     # Smooth push-in on bow boom hooking wet chain!
        (NF, V(5.5, 5.8, 1.38), V(5.8, 11.2, 0.85), 34.0),              # Crisp land-and-creep hold!
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    eng = TR.Toon("eng", "eng", 1.74, W["key"], cam, seed=11,
                  root=lambda f: V(-5.0 + 4.8 * smooth(1, max(24, f_boom - 6), f) + 1.4, 10.3, 1.02))
    crew1 = TR.Toon("crew1", "crew1", 1.70, W["key"], cam, seed=12,
                    root=lambda f: V(-5.0 + 4.8 * smooth(1, max(24, f_boom - 6), f) + 3.4, 10.4, 1.02))
    TOONS = [eng, crew1]
    apply_expr(eng, 1, "sly")
    apply_expr(eng, f_boom, "grin")
    eng.key(1, aRx=0.6, aRy=2.1, fR=1.0)
    crew1.key(1, aRx=0.5, aRy=1.9, aLx=-0.4, aLy=1.8)
    crew1.key(f_boom, lean=14.0, aRx=0.85, aRy=2.3, fR=1.0)

    def _hook7(f):
        u_mv = smooth(1, max(24, f_boom - 6), f)
        tx = -5.0 + 4.8 * u_mv
        tug["root"].location = (tx, 11.2, 0.03 * math.sin(f * 0.16))
        dip = 28.0 * smooth(f_boom - 8, f_boom + 14, f) - 18.0 * smooth(f_boom + 16, NF, f)
        CS.animate_chain_tug(tug, phase=f * 0.15, boom_dip=dip, steer_deg=0.0, smoke_t=f * 0.03)
    HOOK_FNS.append(_hook7)


elif SLOT == "slot8_cutaway":
    # Bright mechanical comparison board + working miniature paddle vs chain winch models!
    W = CS.build_cutaway_world(seed=81)
    KEYS = [
        (1, V(0.0, -0.45, 1.78), V(0.0, 3.6, 1.85), 29.0),
        (int(NF * 0.55), V(0.0, -0.35, 1.78), V(0.0, 3.6, 1.85), 30.0),
        (NF, V(0.05, -0.25, 1.76), V(0.05, 3.6, 1.82), 30.5),
    ]
    CAM_FLOW = "ease"
    PATH = SL.EaseCam(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    def _hook8(f):
        for wh in W["pb"]["wheels"]:
            wh.rotation_euler = (0.0, f * 0.45, 0.0)
        for k, so in enumerate(W["pb"]["puffs"]):
            t = ((f * 0.035) + k / len(W["pb"]["puffs"])) % 1.0
            so.location = (0.4 - 2.2 * t, 0.1 * math.sin(t * 5.0), 4.4 + 2.0 * t)
            sc_ = 0.4 + 1.0 * t
            so.scale = (sc_, sc_, sc_)
            so.hide_render = (t > 0.9)
        W["pb"]["root"].location = (-1.15 - 0.18 * math.sin(f * 0.15), 2.4, 0.25)
        W["cb"]["root"].location = (1.15 + 0.35 * smooth(int(NF * 0.3), NF, f), 2.4, 0.32)
        CS.animate_chain_tug(W["cb"], phase=f * 0.65, boom_dip=6.0, steer_deg=0.0, smoke_t=f * 0.03)
    HOOK_FNS.append(_hook8)


elif SLOT == "slot9_winch":
    # Full-scale Chain Tug Deck close-up on rotating drums & wrapping chain -> glide back to show Two Red Rudders!
    W = CS.build_river_world(mode="day", seed=91)
    anim_river_flow(W, 0.14)
    tug = CS.build_chain_tug("winch_tug", loc=(0.0, 11.0, 0.0))
    river_chain = CS.build_chain_segment(
        "winch_rchain",
        [(x, 11.0, -0.35 if abs(x) < 7.2 else -0.95) for x in range(-18, 20, 2)],
        link_len=0.22, link_r=0.075, thick=0.025,
    )
    f_rudder = f_of("Two rudders", 0.56)

    # IMPORTANT: keep camera at y <= 8.5 (>0.9m clear of tug side gunwale at y=9.45)!
    def _tug_x9(f):
        if f < f_rudder:
            return 2.6 * smooth(1, f_rudder, f)
        return 2.6 - 4.2 * smooth(f_rudder, NF, f)

    KEYS = [
        (1, V(-0.2, 7.2, 2.65), V(0.0, 11.0, 1.45), 34.0),               # Tight angled overhead deck shot on spinning drums!
        (max(18, f_rudder - 22), V(1.6, 7.2, 2.40), V(0.4, 11.0, 1.32), 31.5),
        (min(NF - 12, f_rudder + 22), V(2.8, 5.2, 1.95), V(1.2, 11.0, 1.05), 24.5),  # Smooth 44f pull-out showing both red rudders!
        (NF, V(-1.2, 4.9, 1.95), V(-1.6, 11.0, 1.05), 24.5),             # Reverse boat glide (-X) without turning!
    ]
    PATH = R4.FlowCamL(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    eng = TR.Toon("eng", "eng", 1.74, W["key"], cam, seed=13, root=lambda f: V(-0.8 + _tug_x9(f) + 2.6, 10.2, 1.02))
    crew1 = TR.Toon("crew1", "crew1", 1.70, W["key"], cam, seed=14, root=lambda f: V(_tug_x9(f) - 1.8, 10.1, 2.45))

    TOONS = [eng, crew1]
    apply_expr(eng, 1, "proud")
    apply_expr(crew1, 1, "grin")
    crew1.key(1, aLx=-0.45, aLy=2.0, aRx=0.45, aRy=2.0)

    def _hook9(f):
        tx = _tug_x9(f)
        tug["root"].location = (tx, 11.0, 0.025 * math.sin(f * 0.16))
        steer = 26.0 * math.sin((f - f_rudder) * 0.14) if f >= f_rudder - 12 else 0.0
        CS.animate_chain_tug(tug, phase=tx * 1.4 + f * 0.1, boom_dip=8.0, steer_deg=steer, smoke_t=f * 0.03)
    HOOK_FNS.append(_hook9)


elif SLOT == "slot10_payoff":
    # Golden Afternoon Victory: Chain Tug pulls train of THREE 250-ton cargo barges +X UPSTREAM past shocked dock captains!
    W = CS.build_river_world(mode="day", seed=101)
    anim_river_flow(W, 0.18)
    tug = CS.build_chain_tug("payoff_tug", loc=(1.5, 10.5, 0.0))
    barges = [CS.build_barge(f"payoff_b{k}", loc=(-6.5 - k * 8.6, 10.5, 0.0), tag=True) for k in range(3)]
    river_chain = CS.build_chain_segment(
        "payoff_rchain",
        [(x, 10.5, -0.45) for x in range(-28, 32, 2)],
        link_len=0.22, link_r=0.075, thick=0.025,
    )
    f_up = f_of("upstream", 0.85)
    f_land = max(24, f_up - 8)   # Camera lands >= 8 frames BEFORE final payoff word "upstream"!

    KEYS = [
        (1, V(-5.5, -0.5, 2.2), V(-3.5, 10.2, 1.35), 24.0),               # Open wide on massive barge train + tug marching +X!
        (f_land, V(-1.2, -1.8, 2.05), V(-1.0, 8.8, 1.35), 23.0),          # Land smoothly with dock captains foreground scale!
        (NF, V(-1.05, -1.7, 2.08), V(-0.85, 8.8, 1.38), 23.2),            # Gentle 0.02 fw/s drift hold through last word + 0.65s!
    ]
    CAM_FLOW = "ease"
    PATH = SL.EaseCam(KEYS)
    PATH.key_camera(cam, range(1, NF + 1))

    def _tug_x10(f):
        return -1.5 + 7.2 * smooth(1, NF, f)

    crew1 = TR.Toon("crew1", "crew1", 1.70, W["key"], cam, seed=15, root=lambda f: V(_tug_x10(f) - 1.75, 9.8, 2.45))
    capt1 = TR.Toon("capt1", "capt1", 1.76, W["key"], cam, seed=16, root=lambda f: V(-2.2, 3.3, 0.36))
    capt2 = TR.Toon("capt2", "capt2", 1.72, W["key"], cam, seed=17, root=lambda f: V(-0.6, 3.4, 0.36))
    TOONS = [crew1, capt1, capt2]

    apply_expr(crew1, 1, "proud")
    crew1.key(1, turn=0.25, dir=1.0, aRx=0.85, aRy=2.85, fR=1.0)  # Pumping arm victorious!

    # Dock captains in slow jaw-dropped double take!
    apply_expr(capt1, 1, "shock", look=0.5)
    apply_expr(capt1, max(12, f_land - 16), "horror", look=0.6)
    capt1.key(1, lean=-14.0, aLx=-0.6, aLy=2.5, aRx=0.6, aRy=2.3)
    capt1.key(f_land, lean=-20.0, hop=0.14)

    apply_expr(capt2, 1, "shock", look=0.4)
    apply_expr(capt2, max(14, f_land - 12), "horror", look=0.5)
    capt2.key(1, lean=-12.0, aRx=0.75, aRy=2.4)

    def _hook10(f):
        tx = _tug_x10(f)
        tug["root"].location = (tx, 10.5, 0.025 * math.sin(f * 0.18))
        CS.animate_chain_tug(tug, phase=tx * 1.4, boom_dip=8.0, steer_deg=0.0, smoke_t=f * 0.04)
        for k, bg in enumerate(barges):
            bg.location = (tx - 9.2 - k * 8.6, 10.5, 0.03 * math.sin(f * 0.18 + k * 0.8))
    HOOK_FNS.append(_hook10)


# Solve all toons + paint faces + bake state.pkl + save shot.blend
for t in TOONS:
    t.solve(range(1, NF + 1))

FACEPNG = TR.paint_faces(TOONS, range(1, NF + 1), python="python3") if TOONS else {}

rec = SL.Recorder()
for f in range(1, NF + 1):
    sc.frame_set(f)
    l_, a_, n_ = PATH.at(f)
    cam.location = l_
    cam.rotation_quaternion = (a_ - l_).to_track_quat("-Z", "Y")
    cam.data.lens = n_
    cam.data.dof.focus_distance = max(0.3, (a_ - l_).length)
    for fn in HOOK_FNS:
        fn(f)
    for t in TOONS:
        t.pose(f, FACEPNG[(t.name, f)], 0.0)
    rec.grab(f)

n_var = rec.save(os.path.join(SHOT_DIR, "state.pkl"))

ck = getattr(PATH, "k", [])
with open(os.path.join(SHOT_DIR, "cam.json"), "w") as fh:
    json.dump({
        "keys": [[k[0], list(k[1]), list(k[2]), k[3]] for k in ck],
        "fstop": 4.0,
        "flow": CAM_FLOW,
    }, fh, indent=1)

src_fp = {}
for m in list(sys.modules.values()):
    fp = getattr(m, "__file__", None)
    if fp and os.path.abspath(fp).startswith(ROOT) and fp.endswith(".py"):
        src_fp[os.path.relpath(os.path.abspath(fp), ROOT)] = hashlib.sha256(open(fp, "rb").read()).hexdigest()
src_fp[os.path.relpath(os.path.abspath(__file__), ROOT)] = hashlib.sha256(open(__file__, "rb").read()).hexdigest()

with open(os.path.join(SHOT_DIR, "meta.json"), "w") as fh:
    json.dump({
        "script": "cb_bake.py",
        "slot": SLOT,
        "nf": NF,
        "t0": T0,
        "t1": T1,
        "fps": FPS,
        "pct": 45,
        "spp": 6,
        "varying": n_var,
        "sources": src_fp,
    }, fh, indent=1)

sc.frame_set(1)
light_ok = CS.one_shadow_check()
assert light_ok, "LIGHT RULE BROKEN during bake!"

_st_chk = SL.State(os.path.join(SHOT_DIR, "state.pkl"))
_HEADS = [o for o in bpy.data.objects if o.type == "ARMATURE" and "Head" in o.pose.bones and not o.hide_render]
_worst_h = (9e9, None, None)
_inside = []
for _f in range(1, NF + 1):
    sc.frame_set(_f)
    _st_chk.apply(_f)
    _l_, _a_, _n_ = PATH.at(_f)
    cam.location = _l_
    cam.rotation_quaternion = (_a_ - _l_).to_track_quat("-Z", "Y")
    bpy.context.view_layer.update()
    _cl = cam.matrix_world.translation
    for _ho in _HEADS:
        if _ho.hide_render:
            continue
        _hd = (_ho.matrix_world @ _ho.pose.bones["Head"].head - _cl).length
        if _hd < _worst_h[0]:
            _worst_h = (_hd, _ho.name, _f)
    for _o in bpy.data.objects:
        if _o.type != "MESH" or _o.hide_render or not _o.visible_get():
            continue
        _bb = [_o.matrix_world @ Vector(c) for c in _o.bound_box]
        _lo = Vector([min(v[i] for v in _bb) for i in range(3)])
        _hi = Vector([max(v[i] for v in _bb) for i in range(3)])
        if (_hi - _lo).length > 12 or (_hi - _lo).length < 0.3:
            continue
        if all(_lo[i] - 0.1 <= _cl[i] <= _hi[i] + 0.1 for i in range(3)):
            _inside.append((_f, _o.name))
print("BAKE HEAD CLEARANCE: %.2fm (%s, f%s)" % _worst_h, flush=True)
assert _worst_h[0] >= 0.9, f"Camera too close to head: {_worst_h}"
if _inside:
    print("BAKE CAMERA CLIPS:", _inside[:10], flush=True)
    assert False, f"Camera clips inside {len(_inside)} object boxes: {_inside[:5]}"

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SHOT_DIR, "shot.blend"), copy=True, compress=False)
print("CB BAKE DONE:", SLOT, "NF=", NF, "->", SHOT_DIR, flush=True)
