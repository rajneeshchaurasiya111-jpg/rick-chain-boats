"""03-chain-boats: 1866 Magdeburg River Elbe sets, Paddle Steamer, Iron Chain Tug (Kettenschleppschiff),
250-ton Barges, Forge Workshop, Draft Horses, Underwater Riverbed, and Cutaway Demo for Blender 5.3 / Cycles.
Reuses Poly Haven CC0 textures/HDRIs/models via props_lib, inverted-hull ink on custom hero models,
one hard sun/key light + soft bounce_fill (verified by one_shadow_check), volume haze, and dust/spray motes.
"""
import glob
import math
import os
import random
import sys
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import props_lib as P

A = os.path.join(ROOT, "assets")
TEX = os.path.join(HERE, "tex")
KEY_ANGLE = 2.5
SKY = {"az": None, "mp": None}


def lin(h, a=1.0):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255.0) ** 2.2) for i in (0, 2, 4)) + (a,)


def link(o, coll=None):
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    e.location = loc
    if parent is not None:
        e.parent = parent
    return link(e)


def _img(path, nc=False):
    im = bpy.data.images.load(path, check_existing=True)
    if nc:
        im.colorspace_settings.name = "Non-Color"
    return im


def render_settings(samples=160, w=1080, h=1920):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU"
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        pr.compute_device_type = "OPTIX"
        pr.get_devices()
        for d in pr.devices:
            d.use = True
    except Exception as e:
        print("gpu init note:", e)
    sc.cycles.samples = samples
    sc.cycles.seed = 0
    sc.cycles.use_animated_seed = False
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    try:
        sc.cycles.denoising_prefilter = "ACCURATE"
        sc.cycles.denoising_quality = "HIGH"
    except Exception:
        pass
    sc.cycles.max_bounces = 8
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 8
    sc.cycles.volume_bounces = 1
    sc.cycles.transparent_max_bounces = 32
    sc.cycles.sample_clamp_indirect = 8.0
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.use_motion_blur = False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "16"
    sc.render.film_transparent = False


def hdri_sun_az(img):
    import numpy as np
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    lum = px[h // 2:, :, 0] + px[h // 2:, :, 1] + px[h // 2:, :, 2]
    _, i = np.unravel_index(np.argmax(lum), lum.shape)
    th = ((i + 0.5) / w - 0.5) * 2 * math.pi
    return math.degrees(math.pi - th)


def sky_sun_az(default):
    return SKY["az"] if SKY["az"] is not None else default


def sky(hdri, strength=1.0, rot=0.0, tint=None, sky_only=None, sun_az=None, sat=1.0, grad=None):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    N = nt.nodes
    L = nt.links.new
    bg = N["Background"]
    out = N["World Output"]
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.name = "sky_map"
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rot))
    env = N.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(os.path.join(A, "dl_hdri", hdri), check_existing=True)
    if sun_az is not None:
        rot = hdri_sun_az(env.image) - sun_az
        mp.inputs["Rotation"].default_value = (0, 0, math.radians(rot))
    SKY["az"] = ((hdri_sun_az(env.image) + 180.0 - rot + 180.0) % 360.0) - 180.0
    SKY["mp"] = mp
    L(tc.outputs["Generated"], mp.inputs["Vector"])
    L(mp.outputs["Vector"], env.inputs["Vector"])
    col = env.outputs["Color"]
    if tint:
        mx = N.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.inputs["Factor"].default_value = 1.0
        L(col, mx.inputs["A"])
        mx.inputs["B"].default_value = lin(tint)
        col = mx.outputs["Result"]

    mp_lit = N.new("ShaderNodeMapping")
    mp_lit.inputs["Rotation"].default_value = mp.inputs["Rotation"].default_value
    env_lit = N.new("ShaderNodeTexEnvironment")
    env_lit.image = env.image
    L(tc.outputs["Generated"], mp_lit.inputs["Vector"])
    L(mp_lit.outputs["Vector"], env_lit.inputs["Vector"])
    col_lit = env_lit.outputs["Color"]
    if tint:
        mx2 = N.new("ShaderNodeMix")
        mx2.data_type = "RGBA"
        mx2.blend_type = "MULTIPLY"
        mx2.inputs["Factor"].default_value = 1.0
        L(col_lit, mx2.inputs["A"])
        mx2.inputs["B"].default_value = lin(tint)
        col_lit = mx2.outputs["Result"]

    clampn = N.new("ShaderNodeVectorMath")
    clampn.operation = "MINIMUM"
    L(col_lit, clampn.inputs[0])
    clampn.inputs[1].default_value = (3.0, 3.0, 3.0)
    L(clampn.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength

    cs = col
    if sat != 1.0:
        hs = N.new("ShaderNodeHueSaturation")
        hs.inputs["Saturation"].default_value = sat
        L(cs, hs.inputs["Color"])
        cs = hs.outputs["Color"]
    if grad:
        sx = N.new("ShaderNodeSeparateXYZ")
        L(tc.outputs["Generated"], sx.inputs[0])
        cr = N.new("ShaderNodeValToRGB")
        L(sx.outputs["Z"], cr.inputs[0])
        e = cr.color_ramp.elements
        e[0].position = 0.5
        e[0].color = lin(grad[0])
        e[1].position = 0.78
        e[1].color = lin(grad[2])
        ee = e.new(0.55)
        ee.color = lin(grad[1])
        mm = N.new("ShaderNodeMix")
        mm.data_type = "RGBA"
        mm.blend_type = "MULTIPLY"
        mm.inputs["Factor"].default_value = 1.0
        L(cs, mm.inputs["A"])
        L(cr.outputs["Color"], mm.inputs["B"])
        cs = mm.outputs["Result"]
    bg2 = N.new("ShaderNodeBackground")
    L(cs, bg2.inputs["Color"])
    if sky_only:
        bg.inputs["Strength"].default_value = sky_only[1]
        bg2.inputs["Strength"].default_value = sky_only[0]
    else:
        bg2.inputs["Strength"].default_value = strength
    lp = N.new("ShaderNodeLightPath")
    ms = N.new("ShaderNodeMixShader")
    L(lp.outputs["Is Camera Ray"], ms.inputs[0])
    L(bg.outputs[0], ms.inputs[1])
    L(bg2.outputs[0], ms.inputs[2])
    L(ms.outputs[0], out.inputs["Surface"])
    return w


def sun(az, el, energy, color="#ffffff", angle=KEY_ANGLE, name="sun", shadow=True):
    ld = bpy.data.lights.new(name, "SUN")
    ld.energy = energy
    ld.color = lin(color)[:3]
    ld.angle = math.radians(angle)
    ld.use_shadow = shadow
    o = link(bpy.data.objects.new(name, ld))
    d = -Vector((math.cos(math.radians(el)) * math.cos(math.radians(az)),
                 math.cos(math.radians(el)) * math.sin(math.radians(az)),
                 math.sin(math.radians(el))))
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = d.to_track_quat("-Z", "Y")
    o["dir_from"] = tuple(-d)
    return o


def bounce_fill(key_s, frac=0.4, color="#ffd8b8", el=22.0):
    az = math.degrees(math.atan2(key_s["dir_from"][1], key_s["dir_from"][0]))
    return sun(az + 180.0, el, key_s.data.energy * frac, color, angle=60.0, name="bounce_fill")


def one_shadow_check():
    suns = [o for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN" and o.data.use_shadow and o.data.energy > 0]
    hard = [o for o in suns if math.degrees(o.data.angle) < 30.0]
    key_e = max([o.data.energy for o in hard] or [0.0])
    weak_ok = all(o.data.energy <= 0.5 * key_e for o in suns if o not in hard) if key_e else True
    ok = len(hard) <= 1 and weak_ok
    print(("ONE-SHADOW OK " if ok else "!!! LIGHT RULE BROKEN: ") + "hard=%s soft=%s" % ([o.name for o in hard], [o.name for o in suns if o not in hard]), flush=True)
    return ok


def point(loc, energy, color, radius=0.14, name="pt"):
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy = energy
    ld.color = lin(color)[:3]
    ld.shadow_soft_size = radius
    o = link(bpy.data.objects.new(name, ld))
    o.location = loc
    return o


def key_from_sun(s, dist=60.0, at=(0, 0, 1)):
    return empty("fire_key", Vector(at) + Vector(s["dir_from"]) * dist)


def haze(center, size, density, color="#ffffff", aniso=0.55, name="haze"):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Density"].default_value = density
    v.inputs["Color"].default_value = lin(color)
    v.inputs["Anisotropy"].default_value = aniso
    nt.links.new(v.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    o.data.materials.append(m)
    o.visible_shadow = False
    return o


def motes(center, size, n, color="#fff2d8", r=(0.006, 0.016), seed=3, emit=0.55, name="motes"):
    rng = random.Random(seed)
    bm = bmesh.new()
    for _ in range(n):
        c = Vector((center[0] + rng.uniform(-0.5, 0.5) * size[0],
                    center[1] + rng.uniform(-0.5, 0.5) * size[1],
                    center[2] + rng.uniform(-0.5, 0.5) * size[2]))
        rr = rng.uniform(*r)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rr, matrix=Matrix.Translation(c))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(color)
    b.inputs["Emission Color"].default_value = lin(color)
    b.inputs["Emission Strength"].default_value = emit
    b.inputs["Roughness"].default_value = 0.6
    me.materials.append(m)
    o = link(bpy.data.objects.new(name, me))
    o.visible_shadow = False
    return o


def ink_mat():
    m = bpy.data.materials.get("ink_hull_dup")
    if m:
        return m
    m = bpy.data.materials.new("ink_hull_dup")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    mx = nt.nodes.new("ShaderNodeMixShader")
    g = nt.nodes.new("ShaderNodeNewGeometry")
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = lin("#141018")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    nt.links.new(g.outputs["Backfacing"], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(e.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], o.inputs[0])
    return m


def add_ink(obj, thick=0.02):
    bpy.context.view_layer.update()
    ws = max(1e-6, sum(abs(v) for v in obj.matrix_world.to_scale()) / 3.0)
    d = obj.copy()
    d.name = obj.name + "_ink"
    for cc in obj.users_collection:
        cc.objects.link(d)
    d.parent = obj
    d.matrix_parent_inverse = Matrix.Identity(4)
    d.location = (0, 0, 0)
    d.rotation_euler = (0, 0, 0)
    d.scale = (1, 1, 1)
    d.hide_render = obj.hide_render
    for sl in d.material_slots:
        sl.link = "OBJECT"
        sl.material = ink_mat()
    md = d.modifiers.new("push", "DISPLACE")
    md.strength = thick / ws
    md.mid_level = 0.0
    md.direction = "NORMAL"
    d.visible_shadow = False
    d.visible_diffuse = False
    d.visible_glossy = False
    d.visible_transmission = False
    return d


def set_hide(obj, hide):
    if obj is None:
        return
    obj.hide_render = hide
    ink = bpy.data.objects.get(obj.name + "_ink")
    if ink is not None:
        ink.hide_render = hide


def flat_mat(name, col, rough=0.6, emit=0.0, metal=0.0, coat=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(col)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = lin(col)
        b.inputs["Emission Strength"].default_value = emit
    return m


def image_mat(name, png, rough=0.58, emit=0.0, alpha=False, bump=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = _img(png)
    t.interpolation = "Cubic"
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    if emit:
        nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    if alpha:
        nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    if bump:
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(t.outputs["Color"], bw.inputs[0])
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.002
        nt.links.new(bw.outputs[0], bp.inputs["Height"])
        nt.links.new(bp.outputs[0], b.inputs["Normal"])
    return m


def _haze_mix(m, col, d):
    nt = m.node_tree
    N = nt.nodes
    L = nt.links.new
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    cd = N.new("ShaderNodeCameraData")
    hf = N.new("ShaderNodeMapRange")
    hf.interpolation_type = "SMOOTHSTEP"
    hf.inputs["From Min"].default_value = d[0]
    hf.inputs["From Max"].default_value = d[1]
    hf.inputs["To Min"].default_value = 0.0
    hf.inputs["To Max"].default_value = d[2] if d[2] else 0.9
    L(cd.outputs["View Distance"], hf.inputs["Value"])
    em = N.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = lin(col)
    em.inputs["Strength"].default_value = 1.0
    mx = N.new("ShaderNodeMixShader")
    L(hf.outputs["Result"], mx.inputs[0])
    L(src, mx.inputs[1])
    L(em.outputs[0], mx.inputs[2])
    L(mx.outputs[0], out.inputs["Surface"])


def ground_mat(name, layers, haze_col=None, haze_d=(60, 700, 0.0)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N = nt.nodes
    L = nt.links.new
    b = N["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.25
    tc = N.new("ShaderNodeTexCoord")
    xyz = tc.outputs["Object"]
    big = N.new("ShaderNodeTexNoise")
    big.inputs["Scale"].default_value = 0.05
    big.inputs["Detail"].default_value = 2
    L(xyz, big.inputs["Vector"])
    cols, nrms, rghs = [], [], []
    for (tex, tint, tile, con) in layers:
        d = os.path.join(A, tex)
        outs = {}
        for kind, nc in (("Diffuse.jpg", False), ("nor_gl.jpg", True), ("Rough.jpg", True)):
            ss = []
            for k, (sc_, rot) in enumerate(((1.0, 0.0), (0.37, 1.1))):
                mp = N.new("ShaderNodeMapping")
                mp.inputs["Scale"].default_value = (1 / (tile * sc_ if k else tile),) * 3
                mp.inputs["Rotation"].default_value = (0, 0, rot)
                L(xyz, mp.inputs["Vector"])
                t = N.new("ShaderNodeTexImage")
                t.image = _img(os.path.join(d, kind), nc)
                L(mp.outputs[0], t.inputs["Vector"])
                ss.append(t.outputs["Color"])
            mx = N.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            L(big.outputs["Fac"], mx.inputs["Factor"])
            L(ss[0], mx.inputs["A"])
            L(ss[1], mx.inputs["B"])
            outs[kind] = mx.outputs["Result"]
        bw = N.new("ShaderNodeRGBToBW")
        L(outs["Diffuse.jpg"], bw.inputs[0])
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 0.5
        mr.inputs["To Min"].default_value = 1 - con
        mr.inputs["To Max"].default_value = 1 + con
        mr.clamp = False
        L(bw.outputs[0], mr.inputs["Value"])
        tm = N.new("ShaderNodeVectorMath")
        tm.operation = "SCALE"
        tm.inputs[0].default_value = lin(tint)[:3]
        L(mr.outputs["Result"], tm.inputs["Scale"])
        hue = N.new("ShaderNodeMix")
        hue.data_type = "RGBA"
        hue.inputs["Factor"].default_value = 0.25
        L(tm.outputs[0], hue.inputs["A"])
        ow = N.new("ShaderNodeVectorMath")
        ow.operation = "MULTIPLY"
        L(outs["Diffuse.jpg"], ow.inputs[0])
        ow.inputs[1].default_value = tuple(min(1.6, c * 2.2) for c in lin(tint)[:3])
        L(ow.outputs[0], hue.inputs["B"])
        cols.append(hue.outputs["Result"])
        nrms.append(outs["nor_gl.jpg"])
        rghs.append(outs["Rough.jpg"])

    def blend(socks):
        cur = socks[0]
        for k in range(1, len(socks)):
            at = N.new("ShaderNodeAttribute")
            at.attribute_name = "g%d" % k
            at.attribute_type = "GEOMETRY"
            nz = N.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = 1.3
            nz.inputs["Detail"].default_value = 6
            L(xyz, nz.inputs["Vector"])
            ad = N.new("ShaderNodeMath")
            ad.operation = "MULTIPLY_ADD"
            ad.inputs[1].default_value = 0.6
            ad.inputs[2].default_value = -0.3
            L(nz.outputs["Fac"], ad.inputs[0])
            su = N.new("ShaderNodeMath")
            su.operation = "ADD"
            L(at.outputs["Fac"], su.inputs[0])
            L(ad.outputs[0], su.inputs[1])
            sm = N.new("ShaderNodeMapRange")
            sm.interpolation_type = "SMOOTHSTEP"
            sm.inputs["From Min"].default_value = 0.4
            sm.inputs["From Max"].default_value = 0.6
            L(su.outputs[0], sm.inputs["Value"])
            mx = N.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            L(sm.outputs["Result"], mx.inputs["Factor"])
            L(cur, mx.inputs["A"])
            L(socks[k], mx.inputs["B"])
            cur = mx.outputs["Result"]
        return cur

    L(blend(cols), b.inputs["Base Color"])
    nm = N.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.9
    L(blend(nrms), nm.inputs["Color"])
    L(nm.outputs[0], b.inputs["Normal"])
    rr = N.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.75
    rr.inputs["To Max"].default_value = 1.0
    bw2 = N.new("ShaderNodeRGBToBW")
    L(blend(rghs), bw2.inputs[0])
    L(bw2.outputs[0], rr.inputs["Value"])
    L(rr.outputs[0], b.inputs["Roughness"])
    if haze_col:
        _haze_mix(m, haze_col, haze_d)
    return m


def fbm(x, y, s=0.05, oct=4, seed=0.0):
    v = 0.0
    a = 0.5
    f = 1.0
    for _ in range(oct):
        v += a * noise.noise(Vector((x * s * f + seed, y * s * f + seed, 0.0)))
        a *= 0.5
        f *= 2.0
    return v


def ground(name, size, res, hf, mat, attrs=None, center=(0, 0)):
    sx, sy = size
    nx, ny = res
    me = bpy.data.meshes.new(name)
    vs = [(-sx / 2 + sx * i / nx + center[0], -sy / 2 + sy * j / ny + center[1],
           hf(-sx / 2 + sx * i / nx + center[0], -sy / 2 + sy * j / ny + center[1]))
          for j in range(ny + 1) for i in range(nx + 1)]
    fs = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i)
          for j in range(ny) for i in range(nx)]
    me.from_pydata(vs, [], fs)
    for p in me.polygons:
        p.use_smooth = True
    if attrs:
        for nm, fn in attrs.items():
            at = me.attributes.new(nm, "FLOAT", "POINT")
            at.data.foreach_set("value", [fn(v[0], v[1]) for v in vs])
    me.materials.append(mat)
    o = link(bpy.data.objects.new(name, me))
    o.visible_shadow = False
    return o


def hill_ring(name, cx, cy, r0, r1, hmax, mat, seed=1.0, seg=(160, 24), base=-0.5):
    na, nr = seg
    me = bpy.data.meshes.new(name)
    vs = []
    for j in range(nr + 1):
        v = j / nr
        r = r0 + (r1 - r0) * v
        env = math.sin(math.pi * v) ** 1.3
        for i in range(na):
            th = 2 * math.pi * i / na
            x = cx + r * math.cos(th)
            y = cy + r * math.sin(th)
            n = fbm(x, y, 0.015, 4, seed) + 0.35 * fbm(x, y, 0.06, 2, seed + 9)
            z = base + hmax * env * max(0.05, 0.55 + n)
            vs.append((x, y, z))
    fs = [(j * na + i, j * na + (i + 1) % na, (j + 1) * na + (i + 1) % na, (j + 1) * na + i)
          for j in range(nr) for i in range(na)]
    me.from_pydata(vs, [], fs)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    o = link(bpy.data.objects.new(name, me))
    o.visible_shadow = False
    return o


_KITS = {}


def kit(aid, height=None):
    key = (aid, height)
    if key in _KITS:
        return _KITS[key]
    paths = glob.glob(os.path.join(A, aid, "*.gltf")) + glob.glob(os.path.join(A, aid, "*.glb"))
    if not paths:
        return []
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=paths[0])
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    meshes = []
    for o in new:
        if o.type != "MESH" or len(o.data.vertices) < 12:
            continue
        me = o.data.copy()
        me.name = "kit_" + o.name
        me.transform(o.matrix_world)
        meshes.append(me)
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    _KITS[key] = meshes
    return meshes


def kit_norm(meshes, height=None, each=True):
    groups = [[m] for m in meshes] if each else [meshes]
    for g in groups:
        vs = [v.co for m in g for v in m.vertices]
        if not vs:
            continue
        z0 = min(v.z for v in vs)
        z1 = max(v.z for v in vs)
        cx = sum(v.x for v in vs) / len(vs)
        cy = sum(v.y for v in vs) / len(vs)
        k = height / max(1e-4, z1 - z0) if height else 1.0
        for m in g:
            for v in m.vertices:
                v.co = Vector(((v.co.x - cx) * k, (v.co.y - cy) * k, (v.co.z - z0) * k))
    return meshes


def put(me, loc, rot_z=0.0, s=1.0, name=None, shadow=True):
    o = link(bpy.data.objects.new(name or me.name, me))
    o.location = loc
    o.rotation_euler = (0, 0, rot_z)
    o.scale = (s, s, s) if isinstance(s, (int, float)) else s
    o.visible_shadow = shadow
    return o


def asset(aid, loc, rot_z=0.0, height=None, scale=None, parent=None):
    paths = glob.glob(os.path.join(A, aid, "*.gltf")) + glob.glob(os.path.join(A, aid, "*.glb"))
    if not paths:
        return empty(aid.split("/")[-1], loc, parent=parent)
    root = P._root(aid.split("/")[-1], loc, rot_z, parent=parent)
    mn, mx = P._asset_bounds(aid)
    s = scale or (height / max(1e-4, mx.z - mn.z) if height else 1.0)
    cx, cy = (mn.x + mx.x) / 2, (mn.y + mx.y) / 2
    P.place_asset(aid, root, (-cx * s, -cy * s, -mn.z * s), (0, 0, 0), s)
    return root


def trees(n, region, gz, h=(6, 9), seed=2, leaf="#5e7f42"):
    ms = kit_norm([m.copy() for m in kit("island_tree_02")], each=False)
    if not ms:
        return []
    for mm in ms:
        for i, mt in enumerate(mm.materials):
            if mt is None:
                continue
            c = mt.copy()
            mm.materials[i] = c
            nt = c.node_tree
            Nn = nt.nodes
            bs = next((x for x in Nn if x.type == "BSDF_PRINCIPLED"), None)
            tex = next((x for x in Nn if x.type == "TEX_IMAGE" and x.image and "diff" in x.image.name.lower()), None)
            if not bs or not tex:
                continue
            dim = Nn.new("ShaderNodeMix")
            dim.data_type = "RGBA"
            dim.blend_type = "MULTIPLY"
            dim.inputs["Factor"].default_value = 1.0
            nt.links.new(tex.outputs["Color"], dim.inputs["A"])
            nt.links.new(dim.outputs["Result"], bs.inputs["Base Color"])
            if "lea" in c.name.lower():
                dim.inputs["B"].default_value = lin(leaf)
                bw = Nn.new("ShaderNodeRGBToBW")
                nt.links.new(tex.outputs["Color"], bw.inputs[0])
                mr = Nn.new("ShaderNodeMapRange")
                mr.inputs["From Min"].default_value = 0.025
                mr.inputs["From Max"].default_value = 0.07
                nt.links.new(bw.outputs[0], mr.inputs["Value"])
                nt.links.new(mr.outputs["Result"], bs.inputs["Alpha"])
            else:
                dim.inputs["B"].default_value = (0.7, 0.66, 0.62, 1)
    ht = max(v.co.z for m in ms for v in m.vertices)
    rng = random.Random(seed)
    out = []
    tries = 0
    while len(out) < n and tries < n * 30:
        tries += 1
        p = region(rng)
        if p is None:
            continue
        s = rng.uniform(*h) / ht
        par = empty("tree", (p[0], p[1], gz(p[0], p[1]) - 0.1))
        par.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        par.scale = (s, s, s)
        for mm in ms:
            put(mm, (0, 0, 0), 0, 1.0, "tree").parent = par
        out.append(par)
    return out


def grass_scatter(n, region, gz, tint=("#344420", "#687c38", "#b8c068"), h=(0.28, 0.55), seed=5):
    gd = os.path.join(A, "grass_medium_01", "textures")
    if not os.path.exists(gd):
        return
    m = bpy.data.materials.new("grass_cb")
    m.use_nodes = True
    nt = m.node_tree
    N = nt.nodes
    Lk = nt.links.new
    bs = N["Principled BSDF"]
    bs.inputs["Roughness"].default_value = 0.7
    tc = N.new("ShaderNodeTexCoord")
    sx = N.new("ShaderNodeSeparateXYZ")
    Lk(tc.outputs["Generated"], sx.inputs[0])
    ramp = N.new("ShaderNodeValToRGB")
    ce = ramp.color_ramp.elements
    ce[0].position = 0.0
    ce[0].color = lin(tint[0])
    ce[1].position = 1.0
    ce[1].color = lin(tint[2])
    e = ce.new(0.45)
    e.color = lin(tint[1])
    Lk(sx.outputs["Z"], ramp.inputs["Fac"])
    ti = N.new("ShaderNodeTexImage")
    ti.image = _img(glob.glob(os.path.join(gd, "*diff*"))[0])
    uv = N.new("ShaderNodeUVMap")
    Lk(uv.outputs["UV"], ti.inputs["Vector"])
    bw = N.new("ShaderNodeRGBToBW")
    Lk(ti.outputs["Color"], bw.inputs[0])
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.05
    mr.inputs["From Max"].default_value = 0.45
    mr.inputs["To Min"].default_value = 0.7
    mr.inputs["To Max"].default_value = 1.2
    Lk(bw.outputs[0], mr.inputs["Value"])
    mu = N.new("ShaderNodeMix")
    mu.data_type = "RGBA"
    mu.blend_type = "MULTIPLY"
    mu.inputs["Factor"].default_value = 1.0
    Lk(ramp.outputs["Color"], mu.inputs["A"])
    Lk(mr.outputs["Result"], mu.inputs["B"])
    Lk(mu.outputs["Result"], bs.inputs["Base Color"])
    al = glob.glob(os.path.join(gd, "*alpha*"))
    if al:
        ta = N.new("ShaderNodeTexImage")
        ta.image = _img(al[0], True)
        Lk(uv.outputs["UV"], ta.inputs["Vector"])
        Lk(ta.outputs["Color"], bs.inputs["Alpha"])
    tall = kit_norm([mm.copy() for mm in kit("grass_medium_01")])
    for mm in tall:
        mm.materials.clear()
        mm.materials.append(m)
    rng = random.Random(seed)
    k = 0
    tries = 0
    while k < n and tries < n * 25:
        tries += 1
        p = region(rng)
        if p is None:
            continue
        x, y = p
        me = rng.choice(tall)
        ht = max(0.1, max(v.co.z for v in me.vertices))
        s = rng.uniform(*h) / ht
        put(me, (x, y, gz(x, y) - 0.02), rng.uniform(0, 6.28), (s * 0.7, s * 0.7, s), "gt", True)
        k += 1


def plane(name, w, h, mat, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    me.materials.append(mat)
    o = link(bpy.data.objects.new(name, me))
    o.location = loc
    o.rotation_euler = rot
    if parent:
        o.parent = parent
    return o


# ============================================================== Materials (Poly Haven + Toon)
def M_iron(c="#2e343e", name="iron_cb"):
    return P.tex_mat(name, "metal_plate", c, contrast=0.72, size=1.4, proj="BOX", rough=0.48, metal=0.72, bump=0.28)


def M_rust(c="#644234", name="rust_cb"):
    return P.tex_mat(name, "rust_coarse_01", c, contrast=0.82, size=1.2, proj="BOX", rough=0.78, metal=0.45, bump=0.4)


def M_wood(c="#6a4628", name="wood_cb"):
    return P.tex_mat(name, "weathered_planks", c, contrast=0.78, size=1.3, proj="BOX", rough=0.76, bump=0.35)


def M_timber(c="#543820", name="timber_cb"):
    return P.tex_mat(name, "rough_wood", c, contrast=0.76, size=1.4, proj="BOX", rough=0.8, bump=0.35)


def M_brick(c="#9c4c38", name="brick_cb"):
    return P.tex_mat(name, "castle_brick_01", c, contrast=0.76, size=1.8, proj="BOX", rough=0.82, bump=0.4)


def M_brass(c="#d4a238", name="brass_cb"):
    return flat_mat(name, c, rough=0.28, metal=0.88, coat=0.3)


def M_water(c="#26648c", name="water_cb", foam=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N = nt.nodes
    L = nt.links.new
    b = N["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(c)
    b.inputs["Roughness"].default_value = 0.16 if not foam else 0.24
    b.inputs["Specular IOR Level"].default_value = 0.65
    b.inputs["Coat Weight"].default_value = 0.45
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.name = "water_flow_map"
    L(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.6
    nz.inputs["Detail"].default_value = 5.0
    nz.inputs["Roughness"].default_value = 0.55
    L(mp.outputs["Vector"], nz.inputs["Vector"])
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.28
    bp.inputs["Distance"].default_value = 0.08
    L(nz.outputs["Fac"], bp.inputs["Height"])
    L(bp.outputs[0], b.inputs["Normal"])
    if foam:
        cr = N.new("ShaderNodeMapRange")
        cr.inputs["From Min"].default_value = 0.56
        cr.inputs["From Max"].default_value = 0.72
        L(nz.outputs["Fac"], cr.inputs["Value"])
        mx = N.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        L(cr.outputs["Result"], mx.inputs["Factor"])
        mx.inputs["A"].default_value = lin(c)
        mx.inputs["B"].default_value = lin("#d8ebf6")
        L(mx.outputs["Result"], b.inputs["Base Color"])
    return m


# ============================================================== Reusable Mechanical Chain & Ship Builders
def add_chain_link(mb, p0, p1, radius=0.055, thick=0.016, up=(0, 1, 0), twist=0.0, mi=0):
    """Add one chunky oval iron chain link spanning roughly p0->p1 with clean stadium silhouette."""
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    L = max(1e-4, d.length)
    fwd = d / L
    side = fwd.cross(Vector(up))
    if side.length < 1e-4:
        side = fwd.cross(Vector((0, 0, 1)))
    side.normalize()
    ortho = side.cross(fwd).normalized()
    a = side * math.cos(twist) + ortho * math.sin(twist)
    mid = (v0 + v1) * 0.5
    half_s = max(0.02, L * 0.48 - radius)
    p_a = mid - fwd * half_s
    p_b = mid + fwd * half_s
    # Build two side rails + curved ends cleanly out of short connected tubes
    pts = [
        p_a + a * radius,
        p_b + a * radius,
        p_b + fwd * radius * 0.85,
        p_b - a * radius,
        p_a - a * radius,
        p_a - fwd * radius * 0.85,
    ]
    for k in range(len(pts)):
        P.tube(mb, pts[k], pts[(k + 1) % len(pts)], thick, segs=8, mi=mi, caps=False)


def build_chain_segment(name, pts, link_len=0.22, link_r=0.065, thick=0.022, mat=None, parent=None):
    """Build a static riveted chain along a 3D polyline with alternating 90-deg interlocking links."""
    mb = P.MB()
    # Arc-length resample polyline
    cum = [0.0]
    pv = [Vector(p) for p in pts]
    for i in range(1, len(pv)):
        cum.append(cum[-1] + (pv[i] - pv[i - 1]).length)
    tot = cum[-1]

    def sample(s):
        s = max(0.0, min(tot, s))
        for i in range(len(cum) - 1):
            if s <= cum[i + 1] or i == len(cum) - 2:
                u = (s - cum[i]) / max(1e-5, cum[i + 1] - cum[i])
                return pv[i].lerp(pv[i + 1], u)
        return pv[-1]

    n_links = max(2, int(tot / link_len))
    for i in range(n_links):
        p0 = sample(i * link_len)
        p1 = sample(min(tot, (i + 1.15) * link_len))
        add_chain_link(mb, p0, p1, radius=link_r, thick=thick, twist=(math.pi * 0.5 if i % 2 else 0.0))
    o = mb.build(name, [mat or M_iron("#242830", "chain_iron")], parent=parent, sharp=35)
    add_ink(o, 0.012)
    return o


def build_chain_tug(name="chain_tug", loc=(0, 11.0, 0.0), rot_z=0.0):
    """Symmetrical 1866 Elbe River Kettenschleppschiff (Chain Boat):
    NO paddles, NO propellers, Bow Boom + Stern Boom, Twin Winding Drums + Brass Piston Crank, Twin Rudders!
    Front (+X) moves UPSTREAM cleanly."""
    root = P._root(name, loc, rot_z)
    m_hull = M_iron("#303e4e", "tug_hull_m")
    m_deck = M_wood("#7a5838", "tug_deck_m")
    m_rust = M_rust("#523a30", "tug_rust_m")
    m_brass = M_brass("#dca83a", "tug_brass_m")
    m_coal = flat_mat("coal_black", "#1c1e22", rough=0.88)
    m_red = flat_mat("rudder_red", "#b82c26", rough=0.52)

    # 1. Symmetrical flat-bottom hull (11m long along X, 3.2m wide along Y) - zero propellers/paddles!
    hm = P.MB()
    P.box(hm, (0, 0, 0.35), (8.6, 3.1, 1.1), mi=0)
    # Tapered bow (+X) and stern (-X) prows (symmetrical!)
    for sx in (-1, 1):
        M_prow = Matrix.Translation((sx * 4.9, 0, 0.38)) @ Matrix.Rotation(math.radians(45), 4, "Z")
        P.box(hm, (0, 0, 0), (2.2, 2.2, 1.05), M=M_prow, mi=0)
    # Wooden main deck planks & open central winch bay framing
    P.box(hm, (-2.8, 0, 0.94), (3.6, 2.9, 0.12), grain=0, mi=1)
    P.box(hm, (2.8, 0, 0.94), (3.6, 2.9, 0.12), grain=0, mi=1)
    P.box(hm, (0, -1.15, 0.94), (2.4, 0.6, 0.12), grain=0, mi=1)
    P.box(hm, (0, 1.15, 0.94), (2.4, 0.6, 0.12), grain=0, mi=1)
    for sy in (-1.48, 1.48):
        P.box(hm, (0, sy, 1.08), (8.2, 0.12, 0.24), mi=2)
    hull_o = hm.build(f"{name}_hull", [m_hull, m_deck, m_rust, m_brass], parent=root, sharp=35)
    add_ink(hull_o, 0.024)

    # Separate cabin + tall twin smokestacks mesh so deck-level shots don't collide with chimney bbox
    cm = P.MB()
    P.box(cm, (-1.85, 0, 1.65), (2.1, 1.9, 1.35), mi=1)
    P.box(cm, (-1.85, 0, 2.38), (2.3, 2.1, 0.14), mi=2)
    P.box(cm, (2.05, 0, 1.45), (1.3, 1.5, 0.95), mi=2)
    P.tube(cm, (-1.4, -0.55, 2.2), (-1.4, -0.55, 4.45), 0.24, segs=16, mi=2)
    P.tube(cm, (-1.4, -0.55, 4.25), (-1.4, -0.55, 4.5), 0.29, segs=16, mi=3)
    P.tube(cm, (-1.4, 0.55, 2.2), (-1.4, 0.55, 4.45), 0.24, segs=16, mi=2)
    P.tube(cm, (-1.4, 0.55, 4.25), (-1.4, 0.55, 4.5), 0.29, segs=16, mi=3)
    cab_o = cm.build(f"{name}_cabin", [m_hull, m_deck, m_rust, m_brass], parent=root, sharp=35)
    add_ink(cab_o, 0.022)

    # Painted builder specs plate mounted on side of cabin facing camera (-Y)
    plane(f"{name}_plate", 1.35, 0.48, image_mat("specs_plate_m", os.path.join(TEX, "specs_plate.png"), 0.55),
          loc=(-1.85, -0.97, 1.65), parent=root)

    # Ship helm wheel on roof
    wh = P.MB()
    P.tube(wh, (-1.75, -0.55, 2.5), (-1.75, -0.55, 3.15), 0.05, segs=10, mi=0)
    P.tube(wh, (-1.75, -0.68, 3.05), (-1.75, -0.45, 3.05), 0.34, segs=16, mi=1)
    who = wh.build(f"{name}_helm", [m_rust, m_wood("#8a5c30", "helm_w")], parent=root, sharp=35)
    add_ink(who, 0.012)

    # 2. Pivoting Bow Boom (+X crane jib dipping down into water) & Stern Boom (-X)
    booms = {}
    for bname, sx in (("bow_boom", 1), ("stern_boom", -1)):
        bpiv = empty(f"{name}_{bname}_piv", (sx * 4.5, 0, 1.25), parent=root)
        bm = P.MB()
        P.tube(bm, (0, -0.25, 0), (sx * 2.25, -0.18, 0.35), 0.075, segs=10, mi=0)
        P.tube(bm, (0, 0.25, 0), (sx * 2.25, 0.18, 0.35), 0.075, segs=10, mi=0)
        P.tube(bm, (sx * 1.1, -0.22, 0.17), (sx * 1.1, 0.22, 0.17), 0.06, segs=10, mi=0)
        # Guide roller sheave at boom tip
        P.tube(bm, (sx * 2.25, -0.26, 0.35), (sx * 2.25, 0.26, 0.35), 0.24, segs=18, mi=1)
        bo = bm.build(f"{name}_{bname}", [m_rust, m_brass], parent=bpiv, sharp=35)
        add_ink(bo, 0.014)
        booms[bname] = bpiv

    # 3. Twin Geared Iron Winding Drums in center winch pit (rotating on Y axis!)
    drums = []
    for k, dx in enumerate((-0.48, 0.48)):
        dpiv = empty(f"{name}_drum_{k}", (dx, 0, 1.22), parent=root)
        dm = P.MB()
        P.tube(dm, (0, -0.68, 0), (0, 0.68, 0), 0.36, segs=22, mi=0)
        for fy in (-0.64, 0.64):
            P.tube(dm, (0, fy - 0.04, 0), (0, fy + 0.04, 0), 0.48, segs=22, mi=1)
        # Teeth/ribs along drum so rotation clearly reads on screen!
        for t in range(8):
            a = t * math.pi / 4.0
            P.box(dm, (0.37 * math.cos(a), 0, 0.37 * math.sin(a)), (0.07, 1.22, 0.07), mi=1)
        do = dm.build(f"{name}_drum_m_{k}", [m_hull, m_brass], parent=dpiv, sharp=35)
        add_ink(do, 0.014)
        drums.append(dpiv)

    # 4. Twin Symmetrical Rudders (BOW & STERN — highlighted in crimson so "Two rudders steered both ends" pops visually!)
    rudders = {}
    for rname, sx in (("rudder_bow", 1), ("rudder_stern", -1)):
        rpiv = empty(f"{name}_{rname}_piv", (sx * 5.75, 0, 0.2), parent=root)
        rm = P.MB()
        P.tube(rm, (0, 0, -0.75), (0, 0, 1.15), 0.065, segs=10, mi=0)
        P.box(rm, (sx * 0.45, 0, -0.15), (0.92, 0.11, 1.15), mi=1)
        P.box(rm, (-sx * 0.32, 0, 1.12), (0.68, 0.09, 0.09), mi=2)  # tiller handle
        ro = rm.build(f"{name}_{rname}", [m_hull, m_red, m_brass], parent=rpiv, sharp=35)
        add_ink(ro, 0.016)
        rudders[rname] = rpiv

    # 5. Chain links draped smoothly over the chain boat (bow -> drum1 -> drum2 -> stern)
    deck_chain_links = []
    dc_piv = empty(f"{name}_deck_chain", (0, 0, 0), parent=root)
    path_pts = [
        Vector((6.8, 0, -0.45)),
        Vector((6.75, 0, 1.62)),
        Vector((4.5, 0, 1.32)),
        Vector((0.88, 0, 1.56)),
        Vector((0.48, 0, 1.62)),
        Vector((0.0, 0, 1.12)),
        Vector((-0.48, 0, 1.62)),
        Vector((-0.88, 0, 1.56)),
        Vector((-4.5, 0, 1.32)),
        Vector((-6.75, 0, 1.62)),
        Vector((-6.8, 0, -0.45)),
    ]
    cum = [0.0]
    for i in range(1, len(path_pts)):
        cum.append(cum[-1] + (path_pts[i] - path_pts[i - 1]).length)
    tot_c = cum[-1]

    def sample_c(s):
        s = max(0.0, min(tot_c, s))
        for i in range(len(cum) - 1):
            if s <= cum[i + 1] or i == len(cum) - 2:
                u = (s - cum[i]) / max(1e-5, cum[i + 1] - cum[i])
                return path_pts[i].lerp(path_pts[i + 1], u), (path_pts[i + 1] - path_pts[i]).normalized()
        return path_pts[-1], Vector((-1, 0, 0))

    # Build 28 individual link objects moved cleanly along path_pts by phase offset
    n_lk = 44
    for lk in range(n_lk):
        lm = P.MB()
        add_chain_link(lm, (-0.13, 0, 0), (0.13, 0, 0), radius=0.075, thick=0.025, twist=(math.pi * 0.5 if lk % 2 else 0.0))
        lo = lm.build(f"{name}_clink_{lk}", [m_hull], parent=dc_piv, sharp=35)
        lo.rotation_mode = "QUATERNION"
        deck_chain_links.append((lo, lk / n_lk, sample_c, tot_c))

    # Smoke puffs container attached above twin stacks
    puffs = []
    m_smoke = flat_mat("smoke_white", "#dfe4ec", rough=0.95)
    for k in range(6):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.32)
        me = bpy.data.meshes.new(f"{name}_smk_{k}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m_smoke)
        so = link(bpy.data.objects.new(f"{name}_smk_{k}", me))
        so.parent = root
        so.location = (-1.4, -0.55 if k % 2 == 0 else 0.55, 4.7)
        so.visible_shadow = False
        puffs.append(so)

    return dict(
        root=root,
        bow_boom=booms["bow_boom"],
        stern_boom=booms["stern_boom"],
        drums=drums,
        rudder_bow=rudders["rudder_bow"],
        rudder_stern=rudders["rudder_stern"],
        links=deck_chain_links,
        puffs=puffs,
    )


def animate_chain_tug(tug, phase=0.0, boom_dip=0.0, steer_deg=0.0, smoke_t=0.0):
    """Animate spinning drums, moving chain links, boom dip, twin rudders, and coal smoke puffs."""
    for d in tug["drums"]:
        d.rotation_euler = (0.0, phase * 2.4, 0.0)
    tug["bow_boom"].rotation_euler = (0.0, math.radians(boom_dip), 0.0)
    tug["rudder_bow"].rotation_euler = (0.0, 0.0, math.radians(steer_deg))
    tug["rudder_stern"].rotation_euler = (0.0, 0.0, math.radians(-steer_deg))
    for lo, base_u, sample_c, tot_c in tug["links"]:
        u = (base_u + (phase * 0.045)) % 1.0
        pos, fwd = sample_c(u * tot_c)
        lo.location = pos
        lo.rotation_quaternion = fwd.to_track_quat("X", "Z")
    for k, so in enumerate(tug["puffs"]):
        t = (smoke_t + k / len(tug["puffs"])) % 1.0
        so.location = (-1.4 - 2.4 * t, (-0.55 if k % 2 == 0 else 0.55) + 0.15 * math.sin(t * 6.0), 4.65 + 2.6 * t)
        sc_ = 0.45 + 1.35 * t
        so.scale = (sc_, sc_, sc_)
        so.hide_render = (t > 0.92)


def build_paddle_boat(name="paddle_boat", loc=(0, 11.0, 0.0), rot_z=0.0):
    """Classic 1860s Wooden Side-Wheel Paddle Steamer + giant rotating paddles."""
    root = P._root(name, loc, rot_z)
    m_wood = M_wood("#82522e", "pb_wood_m")
    m_deck = M_timber("#a8865c", "pb_deck_m")
    m_iron = M_iron("#242830", "pb_iron_m")
    m_pad = flat_mat("paddle_red", "#c43828", rough=0.5)

    hm = P.MB()
    P.box(hm, (0, 0, 0.45), (8.2, 2.8, 1.25), mi=0)
    for sx in (-1, 1):
        M_p = Matrix.Translation((sx * 4.5, 0, 0.48)) @ Matrix.Rotation(math.radians(45), 4, "Z")
        P.box(hm, (0, 0, 0), (1.95, 1.95, 1.15), M=M_p, mi=0)
    P.box(hm, (0, 0, 1.1), (8.0, 2.7, 0.12), grain=0, mi=1)
    P.box(hm, (-1.1, 0, 1.75), (2.4, 1.85, 1.35), mi=1)
    P.tube(hm, (0.4, 0, 1.15), (0.4, 0, 4.25), 0.28, segs=16, mi=2)
    P.tube(hm, (0.4, 0, 4.05), (0.4, 0, 4.35), 0.34, segs=16, mi=3)
    ho = hm.build(f"{name}_hull", [m_wood, m_deck, m_iron, m_pad], parent=root, sharp=35)
    add_ink(ho, 0.024)

    wheels = []
    for side, wy in (("L", 1.72), ("R", -1.72)):
        wpiv = empty(f"{name}_pw_{side}", (0.2, wy, 0.72), parent=root)
        wm = P.MB()
        P.tube(wm, (0, -0.35, 0), (0, 0.35, 0), 0.22, segs=12, mi=1)
        for k in range(8):
            a = k * math.pi / 4.0
            P.tube(wm, (0, -0.28, 0), (1.18 * math.cos(a), -0.28, 1.18 * math.sin(a)), 0.055, segs=8, mi=0)
            P.tube(wm, (0, 0.28, 0), (1.18 * math.cos(a), 0.28, 1.18 * math.sin(a)), 0.055, segs=8, mi=0)
            Mp = Matrix.Translation((1.15 * math.cos(a), 0, 1.15 * math.sin(a))) @ Matrix.Rotation(-a, 4, "Y")
            P.box(wm, (0, 0, 0), (0.34, 0.72, 0.06), M=Mp, mi=0)
        wo = wm.build(f"{name}_wheel_{side}", [m_pad, m_iron], parent=wpiv, sharp=35)
        add_ink(wo, 0.015)
        wheels.append(wpiv)

    puffs = []
    m_smoke = flat_mat("pb_smoke", "#565a64", rough=0.95)
    for k in range(6):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.38)
        me = bpy.data.meshes.new(f"{name}_psmk_{k}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m_smoke)
        so = link(bpy.data.objects.new(f"{name}_psmk_{k}", me))
        so.parent = root
        so.location = (0.4, 0, 4.4)
        so.visible_shadow = False
        puffs.append(so)

    return dict(root=root, wheels=wheels, puffs=puffs)


def build_barge(name="barge", loc=(0, 11.0, 0.0), tag=True):
    """Heavy 250-ton Wooden Cargo Barge piled with sacks, barrels, crates, or coal."""
    root = P._root(name, loc, 0.0)
    m_w = M_wood("#744a2a", f"{name}_w")
    m_dk = M_timber("#9e7a4c", f"{name}_dk")
    m_coal = flat_mat("barge_coal", "#22242a", rough=0.88)
    m_sack = P.tex_mat("sack_hess", "hessian_230", "#c8b288", contrast=0.7, size=0.8, proj="BOX")

    bm = P.MB()
    P.box(bm, (0, 0, 0.35), (7.6, 2.9, 1.05), mi=0)
    for sx in (-1, 1):
        Mp = Matrix.Translation((sx * 4.2, 0, 0.38)) @ Matrix.Rotation(math.radians(45), 4, "Z")
        P.box(bm, (0, 0, 0), (1.85, 1.85, 0.98), M=Mp, mi=0)
    P.box(bm, (0, 0, 0.9), (7.3, 2.6, 0.1), grain=0, mi=1)
    # Cargo mounds (coal & grain sacks)
    P.box(bm, (-1.4, 0, 1.32), (2.6, 2.0, 0.78), mi=2)
    P.box(bm, (1.5, 0, 1.28), (2.4, 1.9, 0.7), mi=3)
    bo = bm.build(f"{name}_hull", [m_w, m_dk, m_coal, m_sack], parent=root, sharp=35)
    add_ink(bo, 0.022)
    if tag:
        plane(f"{name}_tag", 1.75, 0.62, image_mat("barge_tag_m", os.path.join(TEX, "barge_tag.png"), 0.55),
              loc=(0.0, -1.48, 0.55), parent=root)
    asset("barrel_03", (-2.6, -0.7, 0.95), height=0.82, parent=root)
    asset("wooden_crate_01", (2.6, 0.5, 0.95), height=0.68, parent=root)
    return root


def build_horse(name="horse", loc=(0, 0, 0), color="#6e3c24", seed=1):
    """3D ink-outlined Cartoon Draft Horse with 4 articulated legs & harness for towpath."""
    root = P._root(name, loc, 0.0)
    m_coat = flat_mat(f"{name}_coat", color, rough=0.72)
    m_mane = flat_mat(f"{name}_mane", "#241a16", rough=0.82)
    m_hoof = flat_mat(f"{name}_hoof", "#1a1618", rough=0.65)
    m_harn = flat_mat(f"{name}_harn", "#4a2c18", rough=0.75)

    bm = P.MB()
    P.box(bm, (0, 0, 1.12), (1.42, 0.56, 0.62), mi=0)          # barrel torso
    P.tube(bm, (0.55, 0, 1.24), (1.02, 0, 1.76), 0.22, segs=12, mi=0)  # neck
    P.box(bm, (1.18, 0, 1.72), (0.52, 0.30, 0.34), mi=0)       # head/muzzle
    P.box(bm, (0.98, -0.11, 1.98), (0.09, 0.07, 0.18), mi=0)   # ears
    P.box(bm, (0.98, 0.11, 1.98), (0.09, 0.07, 0.18), mi=0)
    P.box(bm, (0.70, 0, 1.58), (0.14, 0.12, 0.56), M=Matrix.Rotation(math.radians(40), 4, "Y"), mi=1)  # mane
    P.tube(bm, (0.52, 0, 1.18), (0.64, 0, 1.38), 0.26, segs=12, mi=3)  # draft collar
    ho = bm.build(f"{name}_body", [m_coat, m_mane, m_hoof, m_harn], parent=root, sharp=35)
    add_ink(ho, 0.016)

    # Tail pivot
    tpiv = empty(f"{name}_tail_p", (-0.72, 0, 1.28), parent=root)
    tm = P.MB()
    P.tube(tm, (0, 0, 0), (-0.28, 0, -0.58), 0.075, segs=8, mi=0)
    to = tm.build(f"{name}_tail", [m_mane], parent=tpiv, sharp=35)
    add_ink(to, 0.01)

    legs = {}
    for ln, lx, ly in (("fl", 0.52, -0.22), ("fr", 0.52, 0.22), ("bl", -0.52, -0.22), ("br", -0.52, 0.22)):
        lp = empty(f"{name}_leg_{ln}", (lx, ly, 0.92), parent=root)
        lm = P.MB()
        P.tube(lm, (0, 0, 0), (0, 0, -0.82), 0.095, segs=10, mi=0)
        P.tube(lm, (0, 0, -0.80), (0, 0, -0.92), 0.11, segs=10, mi=1)
        lo = lm.build(f"{name}_l_{ln}", [m_coat, m_hoof], parent=lp, sharp=35)
        add_ink(lo, 0.012)
        legs[ln] = lp
    return dict(root=root, legs=legs, tail=tpiv)


# ============================================================== World / Slot Set Builders
def build_river_world(mode="day", seed=1):
    """1866 River Elbe world: cobble Magdeburg quay (y<4.5), foaming river (y=4.5..34), muddy towpath far/near,
    rapids boulders, Poly Haven piers/lamps/crates/trees, and horizon hills."""
    def gz(x, y):
        # Riverbed dips to z = -1.6 between y=4.5..33.5; shore banks sit at z=0..0.35
        if 4.2 <= y <= 34.0:
            bank = min(max(0.0, y - 4.2), max(0.0, 34.0 - y))
            depth = -1.55 * min(1.0, bank / 3.0)
            return depth + 0.12 * fbm(x, y, 0.12, 2, 2.0)
        return 0.12 * fbm(x, y, 0.06, 2, 5.0) + max(0.0, abs(y - 18.0) - 24.0) * 0.04

    if mode == "dawn":
        sky("kloofendal_48d_partly_cloudy_puresky_4k.hdr", sky_only=(0.85, 0.72), sun_az=-28, sat=1.18, grad=("#ffd6a8", "#b8cde8", "#6882b8"))
        s = sun(sky_sun_az(-28), 11.0, 6.2, "#ffcf9c", KEY_ANGLE)
        bounce_fill(s, 0.42, "#9cb8e8", 24.0)
        haze_col = "#c8d6e8"
        wat_col = "#366886"
    elif mode == "overcast":
        sky("kloofendal_48d_partly_cloudy_puresky_4k.hdr", sky_only=(0.88, 0.80), sun_az=-40, sat=1.08)
        s = sun(sky_sun_az(-40), 20.0, 6.4, "#e8f0fa", KEY_ANGLE)
        bounce_fill(s, 0.45, "#a8bedc", 30.0)
        haze_col = "#b8c8dc"
        wat_col = "#2c5e7c"
    elif mode == "sunset":
        sky("kloofendal_48d_partly_cloudy_puresky_4k.hdr", sky_only=(1.0, 0.88), sun_az=192, sat=1.36, grad=("#ff9858", "#ffc892", "#748cc8"))
        s = sun(sky_sun_az(192), 14.0, 8.6, "#ffb068", KEY_ANGLE)
        bounce_fill(s, 0.4, "#ffd2aa", 22.0)
        haze_col = "#ffd2aa"
        wat_col = "#386888"
    else:
        sky("kloofendal_48d_partly_cloudy_puresky_4k.hdr", sky_only=(1.0, 0.9), sun_az=-42, sat=1.32)
        s = sun(sky_sun_az(-42), 26.0, 8.4, "#ffeed4", KEY_ANGLE)
        bounce_fill(s, 0.4, "#dce8ff", 24.0)
        haze_col = "#dce6f4"
        wat_col = "#30729e"

    key = key_from_sun(s, 60.0, (0, 8, 1.5))

    gm = ground_mat("elbe_gmat",
                    [("cobblestone_floor_02", "#8a847a", 2.0, 0.72),
                     ("brown_mud", "#5c4836", 2.4, 0.78),
                     ("sparse_grass", "#4e6834", 2.6, 0.72)],
                    haze_col=haze_col, haze_d=(55, 420, 0.82))
    ground("elbe_ground", (260, 220), (220, 180), gz, gm,
           attrs={"g1": lambda x, y: 1.0 if 3.2 <= y <= 36.0 else (0.45 if y < 3.2 and abs(x) > 16 else 0.0),
                  "g2": lambda x, y: max(0.0, min(1.0, (y - 34.5) / 5.0))},
           center=(0, 30))
    hill_ring("hills", 0, 20, 95, 250, 26, flat_mat("hill_m", "#586854", 0.95), seed=4.2)

    # Flowing River Water plane at z = -0.05 + animated foam crests drifting downstream (-X)
    wmat = M_water(wat_col, "river_water", foam=True)
    wm = P.MB()
    P.box(wm, (0, 19.0, -0.35), (260, 29.5, 0.6), mi=0)
    water_o = wm.build("elbe_water", [wmat], sharp=0)
    water_o.visible_shadow = False

    foam_mat = flat_mat("foam_crest_m", "#e8f4fc", rough=0.85, emit=0.05)
    foam_crests = []
    rng_f = random.Random(seed + 19)
    for k in range(28):
        fx = -22.0 + (k * 1.65) + rng_f.uniform(-0.4, 0.4)
        fy = rng_f.uniform(6.0, 26.0)
        fm = P.MB()
        P.box(fm, (0, 0, 0.0), (rng_f.uniform(0.9, 1.8), rng_f.uniform(0.22, 0.42), 0.08), mi=0)
        fo = fm.build(f"foam_{k}", [foam_mat], sharp=25)
        fo.location = (fx, fy, -0.02)
        fo.visible_shadow = False
        foam_crests.append((fo, fx, fy))

    # Cobblestone stone embankment quay wall along y = 4.2
    qm = P.MB()
    P.box(qm, (0, 3.6, 0.15), (90, 1.6, 1.15), mi=0)
    for bx in range(-24, 28, 6):
        P.tube(qm, (bx, 3.9, 0.65), (bx, 3.9, 1.25), 0.15, segs=12, mi=1)
    qo = qm.build("magdeburg_quay", [M_brick("#7c766c", "quay_stone"), M_iron("#242830", "bollard_iron")], sharp=35)
    add_ink(qo, 0.02)

    # World sign painted cleanly on quay
    plane("quay_sign", 2.3, 0.78, image_mat("quay_sign_m", os.path.join(TEX, "quay_sign.png"), 0.58),
          loc=(-3.8, 3.2, 1.45), rot=(0, 0, 0))

    # Poly Haven piers, boulders, barrels, crates, lamps, trees
    asset("modular_wooden_pier", (-12.5, 5.2, 0.15), rot_z=0.0, height=1.8)
    asset("modular_wooden_pier", (12.5, 5.2, 0.15), rot_z=0.0, height=1.8)
    for lx in (-9.0, -1.5, 6.5, 14.0):
        asset("dl_ph_models/street_lamp_01", (lx, 2.8, gz(lx, 2.8)), height=3.4)
        if mode in ("dawn", "sunset"):
            point((lx, 2.8, 3.0), 85.0, "#ffbe68", 0.18, f"qlamp_{lx}")
    asset("barrel_03", (-5.8, 2.9, gz(-5.8, 2.9)), height=0.88)
    asset("wooden_crate_01", (-4.6, 2.7, gz(-4.6, 2.7)), 0.3, height=0.72)
    asset("wooden_bucket_01", (-2.2, 3.1, gz(-2.2, 3.1)), height=0.38)
    asset("Lantern_01", (1.2, 3.2, 1.18), height=0.44)

    # Jagged river boulders in rapids (middle & far channel so hero boats weave cleanly around y=10..13)
    for rx, ry, rh in [(-11.0, 17.5, 1.5), (-3.5, 19.2, 1.8), (4.5, 18.0, 1.6), (12.5, 17.0, 1.9), (-7.0, 7.2, 0.95), (9.5, 7.0, 1.05)]:
        asset("boulder_01" if rh > 1.3 else "rock_07", (rx, ry, -0.35), rot_z=rx * 0.4, height=rh)

    # Far bank warehouse silhouettes + trees + grass
    trees(10, lambda r: (r.uniform(-35, 35), r.uniform(35.5, 44.0)), gz, (6.5, 10.0), seed=seed)
    grass_scatter(60, lambda r: (r.uniform(-24, 24), r.uniform(34.5, 40.0)), gz, seed=seed + 3)

    haze((0, 18, 12), (180, 180, 32), 0.0022 if mode == "dawn" else 0.0007, haze_col, 0.6)
    motes((0, 10, 2.5), (22, 18, 5), 240, "#fff2d4" if mode != "dawn" else "#d8e6ff", seed=seed)
    return dict(key=key, sun=s, gz=gz, water=water_o, foams=foam_crests)


def build_forge_world(seed=33):
    """1866 Magdeburg Iron Forge interior: brick hearth furnace, blazing fire glow, anvil, chain links & 415-mi map."""
    sky("kloofendal_48d_partly_cloudy_puresky_4k.hdr", strength=0.35, rot=120, tint="#ff9e64")
    # 1 strong warm furnace/skylight sun + soft shadow fill -> one_shadow_check PASS
    s = sun(-40, 24.0, 4.8, "#ffc688", KEY_ANGLE)
    bounce_fill(s, 0.42, "#6c82b8", 28.0)
    key = key_from_sun(s, 50.0, (0, 2, 1.5))

    gm = ground_mat("forge_floor", [("rocky_trail", "#3c342e", 1.8, 0.8), ("cobblestone_floor_02", "#4a443e", 2.0, 0.72)])
    ground("forge_ground", (40, 40), (60, 60), lambda x, y: 0.0, gm, attrs={"g1": lambda x, y: 0.4}, center=(0, 4))

    fm = P.MB()
    # Back stone/brick foundry wall + hearth chimney
    P.box(fm, (0, 5.2, 2.8), (12.0, 0.5, 5.6), mi=0)
    P.box(fm, (-4.8, 2.0, 2.8), (0.4, 7.0, 5.6), mi=0)
    P.box(fm, (4.8, 2.0, 2.8), (0.4, 7.0, 5.6), mi=0)
    # Hearth brick firebox on left
    P.box(fm, (-2.6, 4.3, 1.5), (2.2, 1.4, 3.0), mi=0)
    P.box(fm, (-2.6, 3.55, 1.05), (1.1, 0.35, 0.95), mi=1)  # glowing hearth opening
    # Timber anvil block + iron anvil at x=0.3, y=2.6
    P.tube(fm, (0.3, 2.6, 0.0), (0.3, 2.6, 0.62), 0.34, segs=12, mi=2)
    P.box(fm, (0.3, 2.6, 0.76), (0.85, 0.32, 0.28), mi=3)
    P.box(fm, (0.82, 2.6, 0.80), (0.35, 0.16, 0.14), mi=3)
    fo = fm.build("forge_room", [
        M_brick("#6c3a2c", "fg_brick"),
        flat_mat("hearth_glow", "#ff7220", rough=0.9, emit=10.0),
        M_timber("#4e341e", "fg_stump"),
        M_iron("#282c34", "fg_anvil"),
    ], sharp=35)
    add_ink(fo, 0.022)

    fire_pt = point((-2.4, 3.2, 1.25), 240.0, "#ff8228", radius=0.35, name="forge_fire_pt")

    # Hanging 415 MILES -> BOHEMIA map mounted cleanly on back wall
    map_p = plane("map_415", 2.35, 1.76, image_mat("map_415_m", os.path.join(TEX, "map_415.png"), 0.55),
                  loc=(1.75, 4.88, 2.35))

    # Glowing hot iron link on anvil + heavy smith hammer + spark bursts
    hot_link = build_chain_segment("hot_link", [(0.05, 2.6, 0.94), (0.55, 2.6, 0.94)], link_len=0.24, link_r=0.075, thick=0.028,
                                   mat=flat_mat("hot_orange", "#ff6818", rough=0.4, emit=5.5))
    hm_piv = empty("hammer_piv", (0.85, 2.4, 1.25))
    hmm = P.MB()
    P.tube(hmm, (0, 0, 0), (-0.55, 0.15, 0.0), 0.035, segs=8, mi=0)
    P.box(hmm, (-0.55, 0.15, 0.0), (0.14, 0.14, 0.34), mi=1)
    hmo = hmm.build("smith_hammer", [M_timber("#6c482a", "ham_w"), M_iron("#2a2e36", "ham_i")], parent=hm_piv, sharp=35)
    add_ink(hmo, 0.01)

    sparks = []
    m_spk = flat_mat("spark_gold", "#ffbe38", rough=0.2, emit=12.0)
    for k in range(10):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.045)
        me = bpy.data.meshes.new(f"spark_{k}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m_spk)
        so = link(bpy.data.objects.new(f"spark_{k}", me))
        so.location = (0.3, 2.6, 0.96)
        so.visible_shadow = False
        so.hide_render = True
        sparks.append(so)

    asset("barrel_03", (-1.1, 3.8, 0.0), height=0.86)
    asset("wooden_bucket_01", (1.6, 2.9, 0.0), height=0.40)
    haze((0, 2.5, 2.5), (16, 16, 8), 0.012, "#ffb478", 0.6)
    motes((0, 2.8, 1.6), (7, 5, 3.5), 140, "#ffc268", emit=1.5, seed=9)
    return dict(key=key, sun=s, fire_pt=fire_pt, map_board=map_p, hammer=hm_piv, sparks=sparks)


def build_underwater_world(seed=44):
    """Deep-blue riverbed cutaway showing continuous sunken iron chain resting in silt & pebbles."""
    sky("kloppenheim_07_puresky_4k.hdr", strength=0.75, rot=35, tint="#3670b0")
    s = sun(45, 58.0, 5.2, "#7ab8f0", KEY_ANGLE)
    bounce_fill(s, 0.42, "#2a548c", 20.0)
    key = key_from_sun(s, 55.0, (0, 6, 0.5))

    gm = ground_mat("riverbed_mat", [("dry_riverbed_rock", "#5c6870", 2.0, 0.8), ("brown_mud", "#3e4850", 2.6, 0.72)],
                    haze_col="#1a446c", haze_d=(12, 85, 0.92))
    ground("riverbed_floor", (140, 100), (140, 100), lambda x, y: 0.22 * fbm(x, y, 0.14, 3, 7.0), gm,
           attrs={"g1": lambda x, y: 0.5 + 0.4 * fbm(x, y, 0.08, 2, 1.0)}, center=(0, 8))

    # Huge winding sunken chain snaking from x=-28 .. +28 right across the floor
    pts = [(x, 6.0 + 1.2 * math.sin(x * 0.22), 0.09 + 0.18 * max(0.0, fbm(x, 6.0, 0.14, 2, 7.0))) for x in range(-28, 30, 2)]
    chain_o = build_chain_segment("sunken_chain", pts, link_len=0.28, link_r=0.085, thick=0.03, mat=M_rust("#524a48", "sunk_rust"))

    for rx, ry, rh in [(-5.5, 9.0, 1.1), (3.8, 10.5, 1.4), (7.5, 7.8, 0.9), (-1.5, 4.5, 0.75)]:
        asset("rock_07", (rx, ry, -0.1), rot_z=rx * 0.5, height=rh)

    haze((0, 10, 3), (80, 80, 18), 0.0085, "#1c507c", 0.65)
    motes((0, 6, 2.0), (16, 14, 6), 240, "#a8dcff", r=(0.008, 0.02), emit=0.8, seed=seed)
    return dict(key=key, sun=s, chain=chain_o)


def build_rope(name, p0, p1, r=0.028, col="#8c744c"):
    mb = P.MB()
    P.tube(mb, p0, p1, r, segs=8, mi=0)
    o = mb.build(name, [flat_mat(f"{name}_m", col, rough=0.88)], sharp=25)
    add_ink(o, 0.008)
    return o


def build_cutaway_world(seed=55):
    """Bright clear workshop / studio dock with painted mech_board & live 3D comparison models."""
    sky("kloofendal_48d_partly_cloudy_puresky_4k.hdr", sky_only=(1.0, 0.9), sun_az=-38, sat=1.22)
    s = sun(sky_sun_az(-38), 32.0, 8.0, "#fff2dc", KEY_ANGLE)
    bounce_fill(s, 0.4, "#dce8ff", 24.0)
    key = key_from_sun(s, 55.0, (0, 2, 1.5))

    gm = ground_mat("cut_gmat", [("cobblestone_floor_02", "#8e887e", 2.2, 0.7), ("rocky_trail", "#625c54", 2.5, 0.7)],
                    haze_col="#dce6f4", haze_d=(50, 320, 0.8))
    ground("cut_ground", (120, 120), (100, 100), lambda x, y: 0.0, gm, attrs={"g1": lambda x, y: 0.2}, center=(0, 12))
    board = plane("mech_board", 3.4, 2.55, image_mat("mech_board_m", os.path.join(TEX, "mech_board.png"), 0.52),
                  loc=(0, 3.8, 2.1))
    add_ink(board, 0.015)

    # Left demo paddlewheel spinning in narrow blue water trough
    trough = P.MB()
    P.box(trough, (-1.15, 2.4, 0.35), (1.7, 0.9, 0.55), mi=0)
    P.box(trough, (1.15, 2.4, 0.35), (1.7, 0.9, 0.55), mi=1)
    to = trough.build("demo_bases", [M_water("#3482b8", "demo_w", foam=True), M_brick("#6c665c", "demo_bed")], sharp=35)
    add_ink(to, 0.012)

    p_demo = build_paddle_boat("demo_pb", loc=(-1.15, 2.4, 0.25))
    p_demo["root"].scale = (0.22, 0.22, 0.22)

    c_demo = build_chain_tug("demo_cb", loc=(1.15, 2.4, 0.32))
    c_demo["root"].scale = (0.22, 0.22, 0.22)

    return dict(key=key, sun=s, board=board, pb=p_demo, cb=c_demo)
