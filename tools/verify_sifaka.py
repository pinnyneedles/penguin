#!/usr/bin/env python3
"""Re-import every exported FBX into an empty scene and check what an engine will see: skeleton, rest pose, weights,
materials, UVs, size and triangle counts. Writes sifaka/verify_report.json; exits non-zero on any failure."""
import json, os, sys
import bpy, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sifaka_geometry as S
D = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "sifaka"); fails, rep = [], {}
SK = {b[0]: b for b in S.skeleton()}
def check(c, m):
    if not c: fails.append(m)
for name, cap in (("SK_Sifaka", 90000), ("SK_Sifaka_LOD1", 45000), ("SK_Sifaka_LOD2", 18000), ("SK_Sifaka_LOD3", 5000)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=os.path.join(D, name + ".fbx"), ignore_leaf_bones=False, automatic_bone_orientation=False, axis_forward="X", axis_up="Z")
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]; ms = [o for o in bpy.data.objects if o.type == "MESH"]
    check(len(arms) == 1 and len(ms) == 1, f"{name}: {len(arms)} armatures, {len(ms)} meshes"); rig, ob = arms[0], ms[0]; me = ob.data; me.calc_loop_triangles()
    names = {b.name for b in rig.data.bones}; check(names == set(SK), f"{name}: bones differ {sorted(names ^ set(SK))[:6]}")
    check([b.name for b in rig.data.bones if not b.parent] == ["root"], f"{name}: root bone")
    M = np.array(rig.matrix_world); err = max(np.linalg.norm((M[:3, :3] @ np.array(b.head_local) + M[:3, 3]) * 100 - SK[b.name][1]) for b in rig.data.bones)
    par = all((b.parent.name if b.parent else None) == SK[b.name][4] for b in rig.data.bones); check(par, f"{name}: hierarchy"); check(err < .01, f"{name}: rest pose off {err:.3f} cm")
    n = np.array([len(v.groups) for v in me.vertices]); w = np.array([sum(g.weight for g in v.groups) for v in me.vertices])
    check(n.min() >= 1 and n.max() <= 4, f"{name}: influences {n.min()}..{n.max()}"); check(abs(w - 1).max() < .01, f"{name}: weight sums {w.min():.3f}..{w.max():.3f}")
    V = np.array([v.co[:] for v in me.vertices]) @ np.array(ob.matrix_world)[:3, :3].T * 100; size = np.ptp(V, 0); t = len(me.loop_triangles); check(t < cap, f"{name}: {t} tris")
    check(60 < size[2] < 75, f"{name}: height {size[2]:.1f} cm"); uv = np.empty(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv); check(uv.min() > -1e-4 and uv.max() < 1.0001, f"{name}: UV range")
    mats = [m.name for m in me.materials]; check(mats[0] == "M_Sifaka_Body" and "M_Sifaka_Eye" in mats, f"{name}: materials {mats}")
    rep[name] = dict(bones=len(names), triangles=t, vertices=len(me.vertices), height_cm=round(float(size[2]), 1), max_influences=int(n.max()), rest_error_cm=round(float(err), 5), materials=mats); print(name, rep[name], flush=True)
from PIL import Image
for t in ("Body_BaseColor", "Body_Normal", "Body_ORM", "Fur_BaseColor", "Eye_BaseColor"):
    p = os.path.join(D, "Textures", f"T_Sifaka_{t}" + (".jpg" if t == "Body_BaseColor" else ".png")); check(os.path.exists(p), f"missing {t}")
    if os.path.exists(p): rep["T_Sifaka_" + t] = list(Image.open(p).size)
json.dump(dict(ok=not fails, failures=fails, files=rep), open(os.path.join(D, "verify_report.json"), "w"), indent=1)
print("\n".join(fails), "VERIFY_OK" if not fails else f"VERIFY_FAIL {len(fails)}"); sys.exit(bool(fails))
