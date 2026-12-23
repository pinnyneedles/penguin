#!/usr/bin/env python3
"""Re-import every exported FBX into an empty scene and check what an engine will see: skeleton, rest pose, weights,
materials, UVs, size, triangle counts and the animation clips. Writes sifaka/verify_report.json; exits non-zero on any failure."""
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
plan = json.load(open(os.path.join(D, "anim_report.json")))                                         # what each clip was authored to do
check(sorted(plan) == sorted(f[:-4] for f in os.listdir(D) if f.startswith("AN_") and f.endswith(".fbx")), "clip files and anim_report.json differ")
for name, spec in plan.items():
    N, travel, loop, speed = spec["frames"], spec.get("root_motion_cm", 0), spec["loop"], np.array(spec.get("speed", (0, 0, 0)), float) / 30
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.fps = 30
    bpy.ops.import_scene.fbx(filepath=os.path.join(D, name + ".fbx"), ignore_leaf_bones=False, automatic_bone_orientation=False, axis_forward="X", axis_up="Z", anim_offset=0)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]; check(len(arms) == 1 and len(bpy.data.objects) == 1, f"{name}: should hold one skeleton only"); rig = arms[0]; names = [b.name for b in rig.data.bones]
    check(set(names) == set(SK), f"{name}: bones differ {sorted(set(names) ^ set(SK))[:6]}"); check(len(bpy.data.actions) == 1, f"{name}: {len(bpy.data.actions)} takes"); act = bpy.data.actions[0]
    a, b = act.frame_range; check(abs(a) < 1e-3 and abs(b - N) < 1e-3, f"{name}: frames {a}..{b}"); check(abs(sc.render.fps / sc.render.fps_base - 30) < .01, f"{name}: frame rate {sc.render.fps}")
    check(all((q.parent.name if q.parent else None) == SK[q.name][4] for q in rig.data.bones), f"{name}: hierarchy")      # no rest pose here: a skeleton-only file has none, the mesh supplies it
    X, R = [], []
    for f in range(N + 1):
        sc.frame_set(f); m = np.array([np.array(rig.matrix_world @ q.matrix) for q in rig.pose.bones]); X.append(m[:, :3, 3] * 100); R.append(m[:, :3, :3])
    X, R = np.array(X), np.array(R); ix = {n: i for i, n in enumerate(names)}; slip = 0.0
    for limb, spans in spec["contacts"].items():
        P = X[:, ix["ball" + limb[4:]]] if limb[0] == "f" else X[:, ix[limb]] + 3.9 * R[:, ix[limb], :, 1] / np.linalg.norm(R[:, ix[limb], :, 1], axis=1)[:, None]                # ball of the foot, knuckles of the hand
        for a, b in spans: slip = max(slip, np.linalg.norm(P[a:b + 1] + speed * np.arange(b - a + 1)[:, None] - P[a], axis=1).max())
    check(slip < .05, f"{name}: planted hands or feet slide {slip:.3f} cm at the clip's speed")
    move = X[-1, ix["root"]] - X[0, ix["root"]]; check(np.linalg.norm(move - [0, -travel, 0]) < .05, f"{name}: root travel {move}"); check(np.ptp(X[:, ix["root"], 2]) < .01, f"{name}: root leaves the ground")
    seam = float(np.linalg.norm((X[-1] - move) - X[0], axis=1).max()); check(not loop or seam < .05, f"{name}: loop seam {seam:.3f} cm")
    ln = np.array([np.linalg.norm(X[:, ix[c]] - X[:, ix[p]], axis=1) for c, p in (("calf_l", "thigh_l"), ("foot_l", "calf_l"), ("lowerarm_r", "upperarm_r"), ("hand_r", "lowerarm_r"), ("head", "neck_02"))]); check(np.ptp(ln, axis=1).max() < .02, f"{name}: a bone stretches {np.ptp(ln, axis=1).max():.3f} cm")
    r_ = dict(bones=len(names), frames=N, fps=30, seconds=round(N / 30, 2), contact_slide_cm=round(float(slip), 4), **({"loop_seam_cm": round(seam, 4)} if loop else {}), root_travel_cm=round(float(np.linalg.norm(move)), 2))
    src = os.path.join(D, "_cache", name + ".npz")
    if os.path.exists(src): z = np.load(src); o = [ix[n] for n in z["names"]]; e = float(np.linalg.norm(X[:, o] - z["M"][:, :, :3, 3], axis=2).max()); check(e < .05, f"{name}: differs from the authored motion by {e:.3f} cm"); r_["max_error_vs_source_cm"] = round(e, 4)
    rep[name] = r_; print(name, r_, flush=True)
from PIL import Image
for t in ("Body_BaseColor", "Body_Normal", "Body_ORM", "Fur_BaseColor", "Eye_BaseColor"):
    p = os.path.join(D, "Textures", f"T_Sifaka_{t}" + (".jpg" if t == "Body_BaseColor" else ".png")); check(os.path.exists(p), f"missing {t}")
    if os.path.exists(p): rep["T_Sifaka_" + t] = list(Image.open(p).size)
json.dump(dict(ok=not fails, failures=fails, files=rep), open(os.path.join(D, "verify_report.json"), "w"), indent=1)
print("\n".join(fails), "VERIFY_OK" if not fails else f"VERIFY_FAIL {len(fails)}"); sys.exit(bool(fails))
