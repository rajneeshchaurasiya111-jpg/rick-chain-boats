"""Fast look loop on a saved, already-built shot (.blend): change light / mist / sky / materials only, render each variant.
blender -b SHOT.blend -P relight.py -- OUTPREFIX VARIANTS.json
VARIANTS.json = {"name": {op: value, ...}, ...}. Every variant starts from the saved scene (ops are not cumulative).
ops:
  key=[r,g,b,W]              s09_key colour + watts
  lights={"name":[r,g,b,W]}  any light (W only if 1 value)
  lightscale={"prefix":k}    multiply energy of lights whose name starts with prefix
  mist=[density,r,g,b,end_m,aniso]   world volume scatter (Eevee volumetric_end = end_m)
  sky=strength               s09_sky card emission strength
  worldk=k                   multiply the world background strengths
  matcol={"matprefix":[r,g,b,rough,coat]}  override base colour/rough/coat of materials whose name starts with prefix
  hide=["objprefix",...]     hide from render
  aoi=distance               Eevee fast GI / horizon distance (contact shadows)
"""
import bpy, json, sys, time, os, math

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, VJ = argv[0], argv[1]
V = json.load(open(VJ))
sc = bpy.context.scene
blend = bpy.data.filepath


def apply(ops):
    try: sc.eevee.shadow_pool_size = "1024"   # 2k+ shadow pages in S09: the default 512 MB pool drops shadows
    except Exception as e: print("shadow pool", e)
    for k, v in ops.items():
        if k == "key":
            L = bpy.data.objects["s09_key"].data; L.color = v[:3]; L.energy = v[3]
        elif k == "lights":
            for n, c in v.items():
                L = bpy.data.objects[n].data
                if len(c) == 4: L.color = c[:3]
                L.energy = c[-1]
        elif k == "lightscale":
            for pre, s in v.items():
                for o in sc.objects:
                    if o.type == "LIGHT" and o.name.startswith(pre): o.data.energy *= s
        elif k == "mist":
            d, r, g, b, end, an = v
            w = sc.world; nt = w.node_tree
            vs = nt.nodes.new("ShaderNodeVolumePrincipled")
            vs.inputs["Density"].default_value = d; vs.inputs["Color"].default_value = (r, g, b, 1); vs.inputs["Anisotropy"].default_value = an
            outn = [n for n in nt.nodes if n.type == "OUTPUT_WORLD"][0]
            nt.links.new(vs.outputs[0], outn.inputs["Volume"])
            for a, val in (("volumetric_end", end), ("volumetric_start", 0.5), ("volumetric_tile_size", "4"), ("volumetric_samples", 64)):
                try: setattr(sc.eevee, a, val)
                except Exception as e: print("mist attr", a, e)
        elif k == "haze":   # [start_m, depth_m, strength, r,g,b(linear), falloff]: retune the look compositor's own depth haze (sky untouched)
            s0, dep, hzk, r, g, b = v[:6]
            ms = sc.world.mist_settings; ms.start = s0; ms.depth = dep; ms.falloff = v[6] if len(v) > 6 else "INVERSE_QUADRATIC"
            ng = sc.compositing_node_group
            ng.nodes["Math.003"].inputs[1].default_value = hzk
            ng.nodes["Mix.001"].inputs[7].default_value = (r, g, b, 1)
        elif k == "vignette":   # strength 0..1 (look default 0.5): edge darkening of the look compositor
            sc.compositing_node_group.nodes["Map Range.001"].inputs["To Min"].default_value = 1.0 - v
        elif k == "groundsat":   # [sat_mult, val_mult, hue_shift]: the ground material's own hue/sat node
            m = bpy.data.materials["ground"]
            for n in m.node_tree.nodes:
                if n.type == "HUE_SAT":
                    n.inputs["Saturation"].default_value *= v[0]; n.inputs["Value"].default_value *= v[1]
                    if len(v) > 2: n.inputs["Hue"].default_value += v[2]
                    print("groundsat", [round(n.inputs[x].default_value, 3) for x in ("Hue", "Saturation", "Value")])
        elif k == "linkexcl":   # {"light": ["objprefix", ...]}: these meshes take no light from that light (adds EXCLUDE entries to its receiver list)
            for ln, pres in v.items():
                ll = bpy.data.objects[ln].light_linking
                rc = ll.receiver_collection or bpy.data.collections.new(ln + "_excl")
                before = set(c.light_linking.link_state for c in rc.collection_objects)
                for o in sc.objects:
                    if o.type == "MESH" and any(o.name.startswith(p) for p in pres) and o.name not in rc.objects: rc.objects.link(o)
                ll.receiver_collection = rc
                n = 0
                for ob, co in zip(rc.objects, rc.collection_objects):
                    if any(ob.name.startswith(p) for p in pres): co.light_linking.link_state = "EXCLUDE"; n += 1
                print("linkexcl", ln, "list was", before, "excluded", n, "after", set(c.light_linking.link_state for c in rc.collection_objects))
        elif k == "cardemit":   # {"objprefix": [strength_mult, shade_min_or_null]}: brighten a flat card's self-lit emission; shade_min = its dark-side floor
            for pre, c in v.items():
                seen = set()
                for o in sc.objects:
                    if o.type == "MESH" and o.name.startswith(pre):
                        for m in o.data.materials:
                            if not m or m.name in seen or not m.node_tree: continue
                            seen.add(m.name)
                            for n in m.node_tree.nodes:
                                if n.type == "EMISSION": n.inputs["Strength"].default_value *= c[0]
                            if len(c) > 1 and c[1] is not None and "Map Range.003" in m.node_tree.nodes: m.node_tree.nodes["Map Range.003"].inputs["To Min"].default_value = c[1]
                print("cardemit", pre, len(seen), "materials")
        elif k == "thin":   # {"regex": keep_every_n}: hide all but every n-th matching root (and its children)
            import re
            for rx, n in v.items():
                roots = sorted([o for o in sc.objects if re.match(rx, o.name)], key=lambda o: o.name)
                hid = 0
                for i, o in enumerate(roots):
                    if i % n != 0:
                        for c in [o] + list(o.children_recursive): c.hide_render = True
                        hid += 1
                print("thin", rx, "hid", hid, "of", len(roots))
        elif k == "swap":   # {"objprefix": ["asset", tint_or_null, keep_z(0/1)]}: replace a code-built prop by a real model fitted into its box
            import mathutils
            A = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/rick-window-tax/rick-match/assets/"
            for pre, spec in v.items():
                asset, tint = spec[0], spec[1]
                root = bpy.data.objects.get(pre)
                if root is None: print("swap: no", pre); continue
                kids = [root] + list(root.children_recursive)
                meshes = [o for o in kids if o.type == "MESH" and not o.hide_render]
                if not meshes: print("swap: no meshes", pre); continue
                inv = root.matrix_world.inverted()
                pts = [inv @ (o.matrix_world @ mathutils.Vector(c)) for o in meshes for c in o.bound_box]
                mn = mathutils.Vector([min(p[i] for p in pts) for i in range(3)]); mx = mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
                before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=(A + asset) if asset.endswith(".gltf") else f"{A}{asset}/{asset}_1k.gltf")   # w10: "pack/Exports/glTF/X.gltf" = any free pack model
                new = [o for o in bpy.data.objects if o not in before]
                for o in new: o.name = f"{pre}_A_{o.name}"
                bpy.context.view_layer.update()
                am = [o for o in new if o.type == "MESH"]
                apts = [o.matrix_world @ mathutils.Vector(c) for o in am for c in o.bound_box]
                amn = mathutils.Vector([min(p[i] for p in apts) for i in range(3)]); amx = mathutils.Vector([max(p[i] for p in apts) for i in range(3)])
                tgt, src = mx - mn, amx - amn
                if len(spec) > 3 and spec[3]:   # rotate the asset 90 deg so its long side follows the target's long side
                    src = mathutils.Vector((src.y, src.x, src.z))
                sx, sy, sz = (tgt.x / src.x, tgt.y / src.y, tgt.z / src.z)
                if len(spec) > 2 and spec[2] == "uniform": sx = sy = sz = min(sx, sy, sz)
                piv = bpy.data.objects.new(pre + "_ASSET", None); sc.collection.objects.link(piv)
                for o in new:
                    if o.parent is None: o.parent = piv
                    for m in (o.data.materials if o.type == "MESH" else []):
                        if tint and m and m.node_tree:
                            bs = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                            if bs and bs.inputs["Base Color"].links:
                                srcs = bs.inputs["Base Color"].links[0].from_socket
                                mxn = m.node_tree.nodes.new("ShaderNodeMix"); mxn.data_type = "RGBA"; mxn.blend_type = "MULTIPLY"; mxn.inputs[0].default_value = 1.0
                                mxn.inputs[7].default_value = (*tint, 1); m.node_tree.links.new(srcs, mxn.inputs[6]); m.node_tree.links.new(mxn.outputs[2], bs.inputs["Base Color"])
                        opt = spec[4] if len(spec) > 4 and isinstance(spec[4], dict) else {}   # w10: {"rough": r, "coat": c} per swapped asset (glazed jar etc.)
                        if opt and m and m.node_tree:
                            bs = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                            if bs:
                                if bs.inputs["Roughness"].links: m.node_tree.links.remove(bs.inputs["Roughness"].links[0])
                                if "rough" in opt: bs.inputs["Roughness"].default_value = opt["rough"]
                                if "coat" in opt: bs.inputs["Coat Weight"].default_value = opt["coat"]
                                if ("sat" in opt or "val" in opt) and bs.inputs["Base Color"].links:   # w10: pull an over-orange texture toward tan
                                    src_ = bs.inputs["Base Color"].links[0].from_socket; hs = m.node_tree.nodes.new("ShaderNodeHueSaturation")
                                    hs.inputs["Saturation"].default_value = opt.get("sat", 1.0); hs.inputs["Value"].default_value = opt.get("val", 1.0)
                                    m.node_tree.links.new(src_, hs.inputs["Color"]); m.node_tree.links.new(hs.outputs["Color"], bs.inputs["Base Color"])
                                if "metal" in opt:
                                    if bs.inputs["Metallic"].links: m.node_tree.links.remove(bs.inputs["Metallic"].links[0])
                                    bs.inputs["Metallic"].default_value = opt["metal"]
                rz = math.pi / 2 if (len(spec) > 3 and spec[3]) else 0.0
                c_src = (amn + amx) / 2
                M = (root.matrix_world @ mathutils.Matrix.Translation(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
                     @ mathutils.Matrix.Diagonal((sx, sy, sz, 1)) @ mathutils.Matrix.Rotation(rz, 4, "Z")
                     @ mathutils.Matrix.Translation((-c_src.x, -c_src.y, -amn.z)))
                piv.matrix_world = M
                for o in meshes: o.hide_render = True
                print("swap", pre, "->", asset, "fit", [round(t, 2) for t in tgt])
        elif k == "sky":
            o = bpy.data.objects.get("s09_sky")
            for m in o.data.materials:
                for n in m.node_tree.nodes:
                    if n.type == "EMISSION": n.inputs["Strength"].default_value = v
                    if n.type == "BSDF_PRINCIPLED": n.inputs["Emission Strength"].default_value = v
        elif k == "worldk":
            for n in sc.world.node_tree.nodes:
                if n.type == "BACKGROUND": n.inputs["Strength"].default_value *= v
        elif k == "matcol":
            for pre, c in v.items():
                for m in bpy.data.materials:
                    if m.name.startswith(pre) and m.node_tree:
                        for n in m.node_tree.nodes:
                            if n.type == "BSDF_PRINCIPLED":
                                if c[0] is not None and not n.inputs["Base Color"].is_linked: n.inputs["Base Color"].default_value = (c[0], c[1], c[2], 1)
                                if len(c) > 3 and c[3] is not None: n.inputs["Roughness"].default_value = c[3]
                                if len(c) > 4 and c[4] is not None: n.inputs["Coat Weight"].default_value = c[4]
        elif k == "hide":
            for o in sc.objects:
                if any(o.name.startswith(p) for p in v): o.hide_render = True
        elif k == "aoi":
            for a, val in (("fast_gi_distance", v), ("horizon_scan", True), ("use_fast_gi", True)):
                try: setattr(sc.eevee, a, val)
                except Exception as e: print("aoi attr", a, e)
        elif k == "glow":   # [[x, y, w, h, r, g, b, strength], ...]: soft warm smoke-glow pools added on screen (x,y 0..1 from bottom-left), after the grade
            ng = sc.compositing_node_group; N = ng.nodes; Lk = ng.links.new
            go = [n for n in N if n.bl_idname == "NodeGroupOutput"][0]
            src = go.inputs[0].links[0].from_socket
            for g in v:
                x, y, w, h, r, gg, b, s = g
                em = N.new("CompositorNodeEllipseMask")
                try: em.inputs["Position"].default_value = (x, y); em.inputs["Size"].default_value = (w, h)
                except Exception as e: print("glow mask", e, [i.name for i in em.inputs])
                bl = N.new("CompositorNodeBlur")
                sz = int(sc.render.resolution_x * sc.render.resolution_percentage / 100 * 0.25)
                bl.inputs["Size"].default_value = (sz, sz) if hasattr(bl.inputs["Size"].default_value, "__len__") else sz
                Lk(em.outputs[0], bl.inputs[0])
                mu = N.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = s; Lk(bl.outputs[0], mu.inputs[0])
                mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "SCREEN"
                Lk(mu.outputs[0], mx.inputs[0]); Lk(src, mx.inputs[6]); mx.inputs[7].default_value = (r, gg, b, 1)
                src = mx.outputs[2]
            Lk(src, go.inputs[0])
        elif k == "camlight":   # [[dep, lat, h, W, r, g, b, radius], ...]: point lights placed from the camera (metres ahead / right, height above ground)
            import mathutils
            cam = sc.camera; cw = cam.matrix_world; fwd = cw.to_3x3() @ mathutils.Vector((0, 0, -1)); fwd.z = 0; fwd.normalize()
            rgt = mathutils.Vector((fwd.y, -fwd.x, 0))
            dg = bpy.context.evaluated_depsgraph_get()
            for i, (dep, lat, h, W, r, g, b, rad) in enumerate(v):
                p = cw.translation + fwd * dep + rgt * lat
                hit, loc, *_ = sc.ray_cast(dg, mathutils.Vector((p.x, p.y, cw.translation.z + 5)), mathutils.Vector((0, 0, -1)))
                gz_ = loc.z if hit else cw.translation.z - 0.7
                L = bpy.data.lights.new(f"camlight{i}", "POINT"); L.energy = W; L.color = (r, g, b); L.shadow_soft_size = rad
                o = bpy.data.objects.new(f"camlight{i}", L); sc.collection.objects.link(o); o.location = (p.x, p.y, gz_ + h)
                print("camlight", i, [round(c, 2) for c in o.location])
        elif k == "groundtex":   # [asset, tile_m, detail, normal_strength]: a real Poly Haven dirt texture on the ground, in world space.
            # Keeps the ground's own colour (the palette is tuned): multiplies in the texture's light/dark detail (detail = +-contrast)
            # and adds its normal map, so the dirt reads as trodden earth instead of a flat colour (user 2026-11-27: "the ground is plain").
            import numpy as _np
            asset, tile, det, nstr = v[0], float(v[1]), float(v[2]), float(v[3])
            A = "/data/user/0/ai.antigem/files/home/.gemini/antigravity-cli/scratch/rick-window-tax/rick-match/assets/" + asset + "/"
            m = bpy.data.materials["ground"]; nt = m.node_tree; N = nt.nodes; Lk = nt.links.new
            bs = next(n for n in N if n.type == "BSDF_PRINCIPLED")
            geo = N.new("ShaderNodeNewGeometry"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / tile, 1 / tile, 1 / tile)
            Lk(geo.outputs["Position"], mp.inputs["Vector"])
            im = bpy.data.images.load(A + "Diffuse.jpg", check_existing=True)
            px = _np.empty(len(im.pixels), _np.float32); im.pixels.foreach_get(px); px = px.reshape(-1, 4)
            lum = px[:, 0] * 0.2126 + px[:, 1] * 0.7152 + px[:, 2] * 0.0722; mu, sd = float(lum.mean()), float(lum.std()) or 0.05
            tx = N.new("ShaderNodeTexImage"); tx.image = im; Lk(mp.outputs["Vector"], tx.inputs["Vector"])
            bw = N.new("ShaderNodeRGBToBW"); Lk(tx.outputs["Color"], bw.inputs[0])
            mr = N.new("ShaderNodeMapRange"); mr.clamp = False
            mr.inputs["From Min"].default_value = mu - 2 * sd; mr.inputs["From Max"].default_value = mu + 2 * sd
            mr.inputs["To Min"].default_value = 1 - det; mr.inputs["To Max"].default_value = 1 + det; Lk(bw.outputs[0], mr.inputs["Value"])
            mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1.0
            bc = bs.inputs["Base Color"]
            if bc.links: Lk(bc.links[0].from_socket, mx.inputs[6])
            else: mx.inputs[6].default_value = bc.default_value[:]
            cm = N.new("ShaderNodeCombineColor"); [Lk(mr.outputs[0], cm.inputs[i]) for i in range(3)]
            Lk(cm.outputs[0], mx.inputs[7]); Lk(mx.outputs[2], bc)
            if nstr > 0:
                ni = bpy.data.images.load(A + "nor_gl.jpg", check_existing=True); ni.colorspace_settings.name = "Non-Color"
                nx = N.new("ShaderNodeTexImage"); nx.image = ni; Lk(mp.outputs["Vector"], nx.inputs["Vector"])
                nm = N.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = nstr; Lk(nx.outputs["Color"], nm.inputs["Color"])
                nin = bs.inputs["Normal"]
                if nin.links and nin.links[0].from_node.type == "BUMP": Lk(nm.outputs[0], nin.links[0].from_node.inputs["Normal"])
                else: Lk(nm.outputs[0], nin)
            print("groundtex", asset, "tile", tile, "lum", round(mu, 3), "sd", round(sd, 3))
        elif k == "camarea":   # [[dep, lat, h, W, r, g, b, size], ...]: downward ellipse area lights placed from the camera (named camarea<i>)
            # w10 c3 (user: "you got rid of the glow of the fire to the bottom right"): his fire washes the foreground dirt from above-right;
            # pair with linkexcl {"camarea0": [...]} so the bench / tub / cards are not burnt by it
            import mathutils
            cam = sc.camera; cw = cam.matrix_world; fwd = cw.to_3x3() @ mathutils.Vector((0, 0, -1)); fwd.z = 0; fwd.normalize()
            rgt = mathutils.Vector((fwd.y, -fwd.x, 0)); dg = bpy.context.evaluated_depsgraph_get()
            for i, (dep, lat, h, W, r, g, b, size) in enumerate(v):
                p = cw.translation + fwd * dep + rgt * lat
                hit, loc, *_ = sc.ray_cast(dg, mathutils.Vector((p.x, p.y, cw.translation.z + 5)), mathutils.Vector((0, 0, -1)))
                gz_ = loc.z if hit else cw.translation.z - 0.7
                L = bpy.data.lights.new(f"camarea{i}", "AREA"); L.energy = W; L.color = (r, g, b); L.shape = "ELLIPSE"; L.size = size; L.size_y = size
                o = bpy.data.objects.new(f"camarea{i}", L); sc.collection.objects.link(o); o.location = (p.x, p.y, gz_ + h)
                print("camarea", i, [round(c, 2) for c in o.location])
        elif k == "respct":
            sc.render.resolution_percentage = int(v)
        elif k == "samples":
            sc.eevee.taa_render_samples = int(v)
        else:
            print("unknown op", k)


first = True
for name, ops in V.items():
    if not first:
        bpy.ops.wm.open_mainfile(filepath=blend); sc = bpy.context.scene
    first = False
    apply(ops)
    sc.render.filepath = f"{OUT}{name}.png"
    t = time.time(); bpy.ops.render.render(write_still=True)
    print("VARIANT", name, round(time.time() - t, 1), "s")
