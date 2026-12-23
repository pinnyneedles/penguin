#!/usr/bin/env python3
"""Build the sifaka: quad body mesh, eyes, mouth parts, fur cards, UVs, textures, skeleton, weights, LODs and FBX.

    python tools/build_sifaka.py --out sifaka [--stage mesh|paint|rig|all]

Stages cache to <out>/_cache so each can be rerun alone: `mesh` remeshes and unwraps, `paint` bakes textures and grows
the fur cards, `rig` skins, exports and saves Sifaka.blend.
"""
import math, os, sys, time
import numpy as np
import bpy, bmesh
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sifaka_geometry as S

argv = sys.argv[1:]
OUT = os.path.abspath(argv[argv.index("--out") + 1]) if "--out" in argv else os.path.abspath("sifaka")
STAGE = argv[argv.index("--stage") + 1] if "--stage" in argv else "all"
CACHE = os.path.join(OUT, "_cache"); os.makedirs(CACHE, exist_ok=True)
T0 = time.time()
log = lambda *a: print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)

# The skin is remeshed in regions so the face, hands and feet get finer quads. A region is the part of the left half on
# the far side of its cutting plane (point, normal pointing outward along the limb).
C_WR, N_WR = S.WRIST - S.HAND_D * .5, S.HAND_D
C_AN, N_AN = S.ANKLE + S.A([0, 0, 1.5]), S.A([0, 0, -1.0])
C_NK, N_NK = S.A([0, -.6, 56.6]), S.nrm([0, -.30, 1.0])
REG = {   # name: (box, marching-cubes spacing, target quads for the left half)
    "body": (((-.4, 20.5), (-12, 55), (1.5, 60)), .24, 2800),
    "head": (((-.3, 7.6), (-10.4, 5.5), (54.0, 68)), .075, 4300),
    "hand": (((9, 23), (-22, -2), (18, 40)), .085, 1450),
    "foot": (((2, 16), (-20, 3), (-.3, 8)), .085, 1250),
}


def raw_region(name, shift=0.0):
    """Marching cubes on the region, sampling the field only in blocks the surface can pass through."""
    from skimage.measure import marching_cubes
    box, h, _ = REG[name]; B = 8
    n = [int(np.ceil((b - a) / h / B)) for a, b in box]
    o = np.array([b[0] for b in box]) - shift * h
    cen = np.stack(np.meshgrid(*[(np.arange(k) + .5) * B * h for k in n], indexing="ij"), -1).reshape(-1, 3) + o
    dc = S.body_sdf(cen); vol = np.repeat(np.repeat(np.repeat(dc.reshape(n), B, 0), B, 1), B, 2).astype(np.float32)
    act = np.flatnonzero(np.abs(dc) < B * h * 1.25 + .35)
    loc = np.stack(np.meshgrid(*[np.arange(B)] * 3, indexing="ij"), -1).reshape(-1, 3)
    for ch in np.array_split(act, max(1, len(act) // 160)):
        ijk = np.stack(np.unravel_index(ch, n), 1) * B
        idx = (ijk[:, None] + loc[None]).reshape(-1, 3)
        vol[idx[:, 0], idx[:, 1], idx[:, 2]] = S.body_sdf(idx * h + o)
    V, F, _, _ = marching_cubes(vol, 0.0, spacing=(h,) * 3)
    log(name, "sampled", len(act), "of", len(dc), "blocks,", len(F), "raw tris")
    return V + o, F


def mesh_from(name, V, F):
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(V).tolist(), [], [list(map(int, f)) for f in F]); me.update()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob


def arrays(me):
    V = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", V)
    return V.reshape(-1, 3), [tuple(p.vertices) for p in me.polygons]


def rings(bm):
    """Connected loops of open edges: [(centre, edges)]."""
    loops, seen = [], set()
    for e in bm.edges:
        if not e.is_boundary or e in seen: continue
        st, comp = [e], []; seen.add(e)
        while st:
            x = st.pop(); comp.append(x)
            for v in x.verts:
                for o in v.link_edges:
                    if o.is_boundary and o not in seen: seen.add(o); st.append(o)
        loops.append((np.mean([np.array(v.co) for x in comp for v in x.verts], 0), comp))
    return loops


def trim(bm, name, extra):
    """Cut the region at its planes (wrists and ankles `extra` cm further out); the body stops short to leave room to bridge."""
    planes = {"hand": [(C_WR, -N_WR, 9)], "foot": [(C_AN, -N_AN, 99)], "head": [(C_NK, -N_NK, None)],
              "body": [(C_WR - N_WR * .42, N_WR, 9), (C_AN - N_AN * .45, N_AN, 5.5), (C_NK - N_NK * .55, N_NK, None)]}[name]
    for i, (c, n, near) in enumerate(planes):
        neck = near is None
        if neck and extra == 0: continue
        c = c + n * (0 if neck else extra)
        mid = (S.WRIST, S.ANKLE)[1 if name == "foot" else min(i, 1)]
        fs = [f for f in bm.faces if (f.calc_center_median().z > 48 if neck else np.linalg.norm(np.array(f.calc_center_median()) - mid) < near)]
        geom = list({v for f in fs for v in f.verts}) + list({e for f in fs for e in f.edges}) + fs
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=c, plane_no=n, clear_outer=True, dist=.004)


def largest_shell(bm):
    seen, best = set(), []
    for v in list(bm.verts):
        if v in seen: continue
        st, comp = [v], []; seen.add(v)
        while st:
            x = st.pop(); comp.append(x)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o not in seen: seen.add(o); st.append(o)
        if len(comp) > len(best): best = comp
    keep = set(best); bmesh.ops.delete(bm, geom=[v for v in bm.verts if v not in keep], context="VERTS")


def fine_zone(P):
    """Where the head needs small faces: ears, nostrils and lips."""
    Q = np.abs(P * [1, 0, 0]) + P * [0, 1, 1]
    lips = (np.abs(S._mouth_mid(Q) + .06) < .36 + .25 * (Q[:, 0] < .4)) & (Q[:, 1] < S.MOUTH_BACK + .35) & (Q[:, 0] < 2.2)
    if Q[:, 2].max() < 45: return S.tip_mask(Q) > .35                     # fingertips and toe tips
    return (S.ear_mask(Q) > .3) | (S.nostril(Q) < .20) & (Q[:, 1] < -7.6) | lips


def remesh_region(name, tries=0):
    """Marching cubes -> trim at the planes -> even quads (QuadriFlow, open edges kept) -> snap back to the exact surface."""
    V, F = raw_region(name, tries * .23)
    ob = mesh_from(name, V, F); bm = bmesh.new(); bm.from_mesh(ob.data)
    geom = lambda: bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom(), plane_co=(0, 0, 0), plane_no=(-1, 0, 0), clear_outer=True)
    trim(bm, name, 1.9)                          # overshoot: QuadriFlow seals small openings, so the exact cut comes after it
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=REG[name][1] * .06)
    largest_shell(bm)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    for _ in range(12):                          # slivers left by the trim: drop the smallest extra face, then close small holes
        bad = [e for e in bm.edges if len(e.link_faces) > 2]
        if not bad: break
        kill = {min(e.link_faces, key=lambda f: f.calc_area()) for e in bad}
        bmesh.ops.delete(bm, geom=list(kill), context="FACES")
        bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
    small = [e for e in bm.edges if e.is_boundary]
    bmesh.ops.holes_fill(bm, edges=small, sides=6)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    log(name, "non-manifold edges", sum(len(e.link_faces) > 2 for e in bm.edges), "loose", sum(not e.link_faces for e in bm.edges),
        "pinched", sum(sum(e.is_boundary for e in v.link_edges) > 2 for v in bm.verts), "flipped", sum(len(e.link_faces) == 2 and not e.is_contiguous for e in bm.edges))
    log(name, "rings in", [(np.round(c, 1).tolist(), len(l)) for c, l in rings(bm)])
    bm.to_mesh(ob.data); bm.free()
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    r = bpy.ops.object.quadriflow_remesh(use_mesh_symmetry=False, use_preserve_sharp=False, use_preserve_boundary=True,
                                         smooth_normals=False, mode="FACES", target_faces=REG[name][2], seed=1)
    bm = bmesh.new(); bm.from_mesh(ob.data); trim(bm, name, 0); largest_shell(bm)
    # collapse slivers the cut left along the new rim
    lim = .32 * float(np.median([e.calc_length() for e in bm.edges]))
    for c, l in rings(bm):
        if name in ("body", "head") and min(abs(v.co.x) for e in l for v in e.verts) < 1e-3: continue
        vs = {v for e in l for v in e.verts}
        bmesh.ops.remove_doubles(bm, verts=list(vs), dist=lim)
    if name != "body":                           # finer faces on ears, nostrils, lips and digit tips so their edges read as curves
        co = np.array([f.calc_center_median() for f in bm.faces]); ear = fine_zone(co)
        es = {e for f, k in zip(list(bm.faces), ear) if k for e in f.edges}
        bmesh.ops.subdivide_edges(bm, edges=list(es), cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4]); log("refined faces", int(ear.sum()))
    log(name, "rings out", [(np.round(c, 1).tolist(), len(l)) for c, l in rings(bm)])
    bm.to_mesh(ob.data); bm.free(); V, F = arrays(ob.data)
    log(name, r, len(V), "verts", len(F), "faces")
    ear_ok = name != "head" or ((V - S.EAR_BASE) @ S.ear_frame())[:, 0].max() > 1.55   # QuadriFlow can swallow the thin ear
    if not ear_ok: log("ear lost")
    if r != {"FINISHED"} or not ear_ok:                        # a sliver survived the repair: shift the sampling grid a little and try again
        if tries > 6: raise SystemExit(f"{name}: QuadriFlow failed")
        bpy.data.objects.remove(ob); return remesh_region(name, tries + 1)
    np.savez(os.path.join(CACHE, f"reg_{name}.npz"), V=V, F=np.array([tuple(f) + (-1,) * (6 - len(f)) for f in F]))


if STAGE.startswith("region:"):
    bpy.ops.wm.read_factory_settings(use_empty=True); remesh_region(STAGE[7:]); sys.exit(0)


def snap(V, steps=4, lock_x=None):
    """Newton steps onto the exact surface; centre-line vertices stay on x = 0."""
    V = V.copy(); mid = np.abs(V[:, 0]) < 1e-4 if lock_x is None else lock_x
    for _ in range(steps):
        d = S.body_sdf(V); g = S.grad(S.body_sdf, V, .015)
        st = np.clip(d, -.12, .12)[:, None] * g; st[mid, 0] = 0; V -= st * .9
    return V


def relax(V, F, sel, mid, n=8):
    """Slide the selected vertices into an even spread without leaving the surface."""
    from scipy.sparse import coo_matrix
    E = np.unique(np.sort([(a, b) for f in F for a, b in zip(f, f[1:] + f[:1])], axis=1), axis=0); i, j = np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]]
    k = ~mid[i] | mid[j]; i, j = i[k], j[k]      # the centre line only averages along itself
    M = coo_matrix((np.ones(len(i)), (i, j)), (len(V),) * 2).tocsr(); deg = np.maximum(np.asarray(M.sum(1)), 1); V = V.copy()
    for k in range(n):
        L = M @ V / deg; L[mid, 0] = 0; V[sel] += .5 * (L - V)[sel]
        if k < n - 1: V[sel] = snap(V[sel], 2, mid[sel])
        else: V[sel] = V[sel] * .35 + snap(V[sel], 2, mid[sel]) * .65
    return V


def charts(C, N):
    """UV chart per face: limbs, trunk and tail in halves, hands and feet back and palm, the head split up the back, and
    small separate charts for the ears, eye sockets and mouth."""
    s = (C[:, 0] < 0).astype(int); Q = C.copy(); Q[:, 0] = np.abs(Q[:, 0]); n = N * np.where(s, -1, 1)[:, None] * [1, 0, 0] + N * [0, 1, 1]
    L = S.limb_dist(C); ks = ["trunk", "uarm", "farm", "hand", "thigh", "calf", "foot", "tail", "head"]
    k = np.argmin(np.stack([L[x][1] for x in ks], 1), 1); lab = np.zeros(len(C), int)
    head = (Q - C_NK) @ N_NK > 0; k[head] = 8
    hand = ((Q - C_WR) @ N_WR > 0) & (np.linalg.norm(Q - S.WRIST, axis=1) < 11) & (Q[:, 0] > 9); k[hand] = 3
    foot = (Q[:, 2] < C_AN[2]) & (Q[:, 1] < 4); k[foot] = 6
    k[(k == 3) & ~hand] = 2; k[(k == 6) & ~foot] = 5; k[(k == 8) & ~head] = 0
    side = lambda a, b, d: np.einsum("ij,j->i", Q - a, S.nrm(d - S.nrm(b - a) * (d @ S.nrm(b - a)))) > 0
    f = np.zeros(len(C), int)
    for i, a, b, d in ((1, S.SHOULDER, S.ELBOW, S.A([1, -.2, .5])), (2, S.ELBOW, S.WRIST, S.A([1, -.2, .5])), (4, S.HIP, S.KNEE, S.A([1, 0, .1])), (5, S.KNEE, S.ANKLE, S.A([1, 0, .1]))):
        f[k == i] = side(a, b, d)[k == i]
    k[k == 2] = 1; k[k == 5] = 4                                  # arm and leg halves run the whole limb
    f[k == 0] = (Q[:, 1] > 2.6)[k == 0]; ti = np.interp(Q[:, 1], [p[1] for p in S.TAIL], [p[2] for p in S.TAIL])
    f[k == 7] = (Q[:, 2] > ti)[k == 7]
    f[k == 3] = (n @ S.PALM_N > .15)[k == 3]; f[k == 6] = (n[:, 2] < -.35)[k == 6]
    lab = k * 10 + f; lab += np.where(np.isin(k, [1, 3, 4, 6]), s * 100, 0)
    ear = (L["ear"][1] < .32) & (L["ear"][0] > .02) & head; lab[ear] = 200 + s[ear] * 10 + (n @ S.ear_frame()[:, 2] > 0)[ear]
    q = Q - S.EYE_C; z = q @ S.EYE_AX; r = np.linalg.norm(q - z[:, None] * S.EYE_AX, axis=1); lab[(r < .80) & (z < .70) & (z > -.3)] = 230
    lab[(230 == lab) & (s == 1)] = 231
    m = (S.mouth_slot(Q) < .035) & (Q[:, 1] > -8.15) & (Q[:, 1] < -5.1) & head; lab[m] = 240 + (n[:, 2] > 0)[m]
    return lab


def unwrap(ob):
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.normal_update()
    C = np.array([f.calc_center_median()[:] for f in bm.faces]); N = np.array([f.normal[:] for f in bm.faces]); lab = charts(C, N)
    nb = [[g.index for e in f.edges for g in e.link_faces if g is not f] for f in bm.faces]
    for _ in range(6):                                            # smooth chart borders, then absorb crumbs
        new = lab.copy()
        for i, a in enumerate(nb):
            v, c = np.unique(lab[a], return_counts=True); j = c.argmax()
            if c[j] >= 3 and v[j] != lab[i]: new[i] = v[j]
        lab = new
    for _ in range(4):
        seen = np.full(len(lab), -1); comp = []
        for i in range(len(lab)):
            if seen[i] >= 0: continue
            st, c = [i], []; seen[i] = len(comp)
            while st:
                x = st.pop(); c.append(x)
                for y in nb[x]:
                    if seen[y] < 0 and lab[y] == lab[i]: seen[y] = len(comp); st.append(y)
            comp.append(c)
        for c in comp:
            if len(c) < 28:
                o = [lab[y] for x in c for y in nb[x] if lab[y] != lab[c[0]]]
                if o: lab[c] = max(set(o), key=o.count)
    for e in bm.edges:
        a, b = [f.index for f in e.link_faces]; e.seam = lab[a] != lab[b]
        if lab[a] == lab[b] == 80 and all(abs(v.co.x) < 1e-4 for v in e.verts) and e.verts[0].co.y > -2.5 and e.verts[0].co.z < 67 and e.verts[1].co.y > -2.5: e.seam = True
    bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="MINIMUM_STRETCH", margin=.002, iterations=60, no_flip=True); bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode="OBJECT")
    # the face gets twice, hands and feet 1.4 times, the body's texel density
    lp = np.repeat(np.arange(len(me.polygons)), [p.loop_total for p in me.polygons]); uv = np.empty(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
    k = lab % 100 // 10; sc = np.where(lab >= 200, 1.5, np.where(k == 8, 1.75, np.where(np.isin(k, [3, 6]), 1.35, 1.0))); uv *= sc[lp][:, None]
    me.uv_layers[0].data.foreach_set("uv", uv.ravel())
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=.0025, shape_method="CONCAVE"); bpy.ops.object.mode_set(mode="OBJECT")
    me.uv_layers[0].data.foreach_get("uv", u2 := np.empty(len(me.loops) * 2)); u2 = u2.reshape(-1, 2)
    me.calc_loop_triangles(); T = np.array([t.loops[:] for t in me.loop_triangles]); a, b, c = u2[T[:, 0]], u2[T[:, 1]], u2[T[:, 2]]
    ar = .5 * ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]); V = np.array([v.co[:] for v in me.vertices]); TV = np.array([t.vertices[:] for t in me.loop_triangles])
    a3 = .5 * np.linalg.norm(np.cross(V[TV[:, 1]] - V[TV[:, 0]], V[TV[:, 2]] - V[TV[:, 0]]), axis=1); de = np.sqrt(np.abs(ar) / np.maximum(a3, 1e-9)) * 4096
    log("UV charts", len(set(lab)), "coverage %.0f%%" % (100 * np.abs(ar).sum()), "flipped", {int(k): int(((lab[np.array([t.polygon_index for t in me.loop_triangles])] == k) & (ar < 0)).sum()) for k in set(lab[np.array([t.polygon_index for t in me.loop_triangles])][ar < 0])}, "texels/cm (5,50,95%)", np.percentile(de, [5, 50, 95]).round(0))


def assemble():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new(); layer = bm.faces.layers.int.new("region")
    for ri, name in enumerate(REG):
        z = np.load(os.path.join(CACHE, f"reg_{name}.npz")); V, F = z["V"].copy(), z["F"]
        cnt = {}
        for f in F:
            f = [i for i in f if i >= 0]
            for a, b in zip(f, f[1:] + f[:1]): k = (min(a, b), max(a, b)); cnt[k] = cnt.get(k, 0) + 1
        bd = np.zeros(len(V), bool); bd[list({i for k, c in cnt.items() if c == 1 for i in k})] = True
        mid = np.zeros(len(V), bool)
        if name in ("body", "head"): mid = bd & (np.abs(V[:, 0]) < REG[name][1] * 1.2); V[mid, 0] = 0
        V = np.where(bd[:, None] & ~mid[:, None], V, snap(V, 7, mid))
        if name != "body": V = relax(V, [[int(i) for i in f if i >= 0] for f in F], fine_zone(V) & ~(bd & ~mid), mid)
        for s in (1, -1):
            vs = [bm.verts.new((v[0] * s, v[1], v[2])) for v in V]
            for f in F:
                f = [vs[i] for i in f if i >= 0]
                try: bm.faces.new(f if s > 0 else f[::-1])[layer] = ri
                except ValueError: pass
        bmesh.ops.remove_doubles(bm, verts=[v for v in bm.verts if abs(v.co.x) < 1e-5], dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # bridge the open rings pairwise
    loops = rings(bm)
    log("open rings", [(np.round(c, 1).tolist(), len(l)) for c, l in loops])
    small = [l for l in loops if len(l[1]) < 9]; loops = [l for l in loops if len(l[1]) >= 9]
    for c, l in small: bmesh.ops.holes_fill(bm, edges=l, sides=10)
    while len(loops) > 1:
        D = [(np.linalg.norm(a[0] - b[0]), i, j) for i, a in enumerate(loops) for j, b in enumerate(loops) if i < j]
        _, i, j = min(D); l2 = loops.pop(j)[1]; l = loops.pop(i)[1]
        n = bmesh.ops.bridge_loops(bm, edges=l + l2)["faces"]
        for f in n: f[layer] = 9
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    V = np.array([v.co[:] for v in bm.verts]); mid = np.abs(V[:, 0]) < 1e-4
    V = snap(V, 3, mid)
    for v, c in zip(bm.verts, V): v.co = c
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    if bm.calc_volume(signed=True) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("SK_Sifaka_Body"); bm.to_mesh(me)
    log("body mesh", len(bm.verts), "verts", len(bm.faces), "faces,", sum(len(f.verts) == 4 for f in bm.faces), "quads,", sum(len(f.verts) - 2 for f in bm.faces), "tris; open edges", sum(e.is_boundary for e in bm.edges), "bad edges", sum(not e.is_manifold for e in bm.edges))
    bm.free(); me.shade_smooth()
    ob = bpy.data.objects.new("SK_Sifaka_Body", me); bpy.context.scene.collection.objects.link(ob)
    unwrap(ob)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(CACHE, "mesh.blend"))


if STAGE == "assemble": assemble(); sys.exit(0)


# ---------------------------------------------------------------------------
# Paint: skin textures
# ---------------------------------------------------------------------------
def load_body():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(CACHE, "mesh.blend")); return bpy.data.objects["SK_Sifaka_Body"]


def save_png(a, name, sub=""):
    from PIL import Image
    d = os.path.join(OUT, sub); os.makedirs(d, exist_ok=True)
    im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8))
    if name.endswith(".jpg"): im.save(os.path.join(d, name), quality=94, subsampling=0)
    else: im.save(os.path.join(d, name + ".png"), compress_level=7)


def ambient(V, N):
    """Occlusion from the distance field: how much closer the surface is than open space, along the normal."""
    o = np.zeros(len(V))
    for h, w in ((.25, .9), (.6, .75), (1.3, .5), (2.6, .30), (4.5, .16)): o += w * np.clip(h - S.body_sdf(V + N * h), 0, h) / h
    return np.clip(1 - o * .62, .12, 1)


def bake(size):
    import sifaka_textures as TX
    from scipy.ndimage import gaussian_filter
    ob = load_body(); me = ob.data; me.calc_tangents(uvmap="UVMap"); me.calc_loop_triangles()
    n = len(me.loop_triangles); g = lambda c, a, k, t=np.float32: (lambda x: (c.foreach_get(a, x), x.reshape(-1, k) if k > 1 else x)[1])(np.empty(len(c) * k, t))
    tl, tv = g(me.loop_triangles, "loops", 3, np.int32), g(me.loop_triangles, "vertices", 3, np.int32)
    V, uv = g(me.vertices, "co", 3), g(me.uv_layers[0].data, "uv", 2); LN, LT, LS = g(me.loops, "normal", 3), g(me.loops, "tangent", 3), g(me.loops, "bitangent_sign", 1)
    VN = g(me.vertices, "normal", 3); ao_v = ambient(V.astype(float), VN.astype(float)).astype(np.float32)
    I, T, W = TX.rasterize(uv[tl].astype(float), None, size); log("texels", len(I))
    ip = lambda A: np.einsum("ij,ijk->ik", W, A[T])
    P = ip(V[tv]); N = ip(LN[tl]); N /= np.linalg.norm(N, axis=1, keepdims=True)
    # fur direction in texel space, from per-vertex flow and each triangle's UV mapping
    FL = S.flow(V.astype(float), VN.astype(float)).astype(np.float32); F = ip(FL[tv])
    e1, e2 = V[tv[:, 1]] - V[tv[:, 0]], V[tv[:, 2]] - V[tv[:, 0]]; d1, d2 = uv[tl[:, 1]] - uv[tl[:, 0]], uv[tl[:, 2]] - uv[tl[:, 0]]
    G11, G12, G22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1); det = np.maximum(G11 * G22 - G12 ** 2, 1e-12)
    fa, fb = np.einsum("ij,ij->i", F, e1[T]), np.einsum("ij,ij->i", F, e2[T])
    a, b = (G22[T] * fa - G12[T] * fb) / det[T], (G11[T] * fb - G12[T] * fa) / det[T]
    D = (a[:, None] * d1[T] + b[:, None] * d2[T]) * size; tex_cm = np.linalg.norm(D, axis=1); D /= np.maximum(tex_cm[:, None], 1e-6); D = D.astype(np.float32)
    scale = size / 4096
    fine = TX.strands(size, I, D, 64 * scale, [(0, 1.0, 1.0), (1.0 * scale, .8, 1.3)]); log("fine strands")
    streak = TX.strands(size, I, D, 60 * scale, [(4.5 * scale, 1.0, 1.2), (13 * scale, .7, 1.0)]); log("locks")
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex: parts = list(ex.map(lambda k: TX.base_color(P[k].astype(float), N[k].astype(float), .20 * streak[k]), np.array_split(np.arange(len(I)), max(1, len(I) // 300000))))
    col, bare, wet, nail = (np.concatenate([p[i] for p in parts]) for i in range(4)); log("colour")
    ao = np.einsum("ij,ij->i", W, ao_v[tv][T]); fur = 1 - bare
    lum = col.mean(1); amp = np.where(lum < .35, .20, .06) * (fur * .9 + .1)
    shade = 1 + amp * np.clip(fine, -2.6, 2.2) + .035 * streak * fur
    col = np.clip(col * shade[:, None], 0, 1) * (.80 + .20 * ao[:, None])
    img = np.zeros((size * size, 3), np.float32); mask = np.zeros(size * size, bool); mask[I] = True; img[I] = col
    M = mask.reshape(size, size); up = lambda a: np.flipud(a)
    save_png(up(TX.fill(img.reshape(size, size, 3), M)), "T_Sifaka_Body_BaseColor.jpg", "Textures"); log("base colour saved")
    # height: strands on fur, fine creases on skin
    H = np.zeros(size * size, np.float32); skin = np.zeros(size * size, np.float32)
    rng = np.random.default_rng(9); sk = gaussian_filter(rng.standard_normal((size, size)).astype(np.float32), 1.6 * scale); sk = (np.abs(sk / sk.std())).ravel()[I]
    H[I] = (fine * .0065 + streak * .012) * fur - sk * .0045 * bare * (1 - nail); H = TX.fill(H.reshape(size, size), M)
    px = np.zeros(size * size, np.float32); px[I] = tex_cm; px = TX.fill(px.reshape(size, size), M)
    gx, gy = np.gradient(H, axis=1) * px, np.gradient(H, axis=0) * px                    # slope per cm
    from concurrent.futures import ThreadPoolExecutor
    Qh = np.abs(P * [1, 0, 0]) + P * [0, 1, 1]; hi = np.flatnonzero((bare > .05) | ((P[:, 2] > 56) & (P[:, 1] < -5)))
    def exact(k):
        p = P[k].astype(float)
        for _ in range(2): g = S.grad(S.body_sdf, p, .012); p -= np.clip(S.body_sdf(p), -.15, .15)[:, None] * g
        return S.grad(S.body_sdf, p, .012)
    with ThreadPoolExecutor(4) as ex: G = np.concatenate(list(ex.map(exact, np.array_split(hi, max(1, len(hi) // 40000)))))
    Tg = ip(LT[tl])[hi]; Nh = N[hi]; Tg -= Nh * np.einsum("ij,ij->i", Tg, Nh)[:, None]; Tg /= np.maximum(np.linalg.norm(Tg, axis=1, keepdims=True), 1e-6); Bt = np.cross(Nh, Tg) * LS[tl][T[hi], 0][:, None]
    tz = np.clip(np.einsum("ij,ij->i", G, Nh), .25, 1); fade = np.clip(bare[hi] * 1.4 + .15, 0, 1); ok = (np.einsum("ij,ij->i", G, Nh) > .2) * fade
    ex_, ey_ = np.zeros(size * size, np.float32), np.zeros(size * size, np.float32); ex_[I[hi]] = -np.einsum("ij,ij->i", G, Tg) / tz * ok; ey_[I[hi]] = -np.einsum("ij,ij->i", G, Bt) / tz * ok
    gx += np.clip(ex_, -2, 2).reshape(size, size); gy += np.clip(ey_, -2, 2).reshape(size, size); log("surface detail", len(hi), "texels")
    nm = np.dstack([-gx, -gy, np.ones_like(gx)]); nm /= np.linalg.norm(nm, axis=2, keepdims=True); nm[~M] = nm[~M]
    half = lambda a: a.reshape(size // 2, 2, size // 2, 2, -1).mean((1, 3)) if size > 2048 else a          # these two ship at 2K
    dx = half(nm); dx /= np.linalg.norm(dx, axis=2, keepdims=True); dx[..., 1] *= -1; save_png(up(dx * .5 + .5), "T_Sifaka_Body_Normal", "Textures")      # DirectX style, as Unreal expects
    rough = .86 * fur + bare * .62; rough = rough * (1 - wet) + wet * .46; rough = np.where(nail > .5, .38, rough) + .03 * np.clip(fine, -2, 2) * fur
    rough = np.where((S.nostril(Qh) < .05) & (P[:, 1] < -7.6), .92, rough)
    orm = np.zeros((size * size, 3), np.float32); orm[I, 0] = ao; orm[I, 1] = rough
    save_png(up(half(TX.fill(orm.reshape(size, size, 3), M))), "T_Sifaka_Body_ORM", "Textures"); log("maps saved")


# ---------------------------------------------------------------------------
# Fur cards
# ---------------------------------------------------------------------------
def tile_of(P, N, rng):
    """Pick the atlas colour for a card rooted at P: 0 white, 1 cream, 2 tan, 3-5 chestnut dark to tip, 6 black, 7 grey."""
    import sifaka_textures as TX
    n = len(P); base = [t[1] * .4 + t[2] * .6 for t in TX.TILES]
    c, bare, _, _ = TX.base_color(P, N, rng.normal(0, .12, n)); d = np.stack([np.linalg.norm(c - b, axis=1) for b in base], 1) + rng.normal(0, .028, (n, len(base)))
    Q = np.abs(P[:, 0]); face = (P[:, 2] > 56.5) & (P[:, 1] < 0); d[face, 3:6] += 9; d[face & (c.mean(1) < .75), 1] += 9      # no browns on the face
    ear = S.ear_mask(P) > .2; d[~face & ~ear, 6] += 9                                             # and no mask colours off it
    dk, br = S.face_masks(P)[:2]; mask = np.maximum(dk, br); d[:, :3] += rng.normal(0, .05, (n, 3))      # dither the white-to-tan fade
    d[mask > .35, :6] += 9; digits = ((P[:, 2] < 34) & (Q > 9)) | (P[:, 2] < 3.2); d[(mask <= .35) & ~digits, 7] += 9; d[digits & (c.max(1) < .72), 1:3] += 9; d[(mask <= .35) & ~ear, 6] += 9
    return np.argmin(d, 1), bare


def cards(count):
    import sifaka_textures as TX
    from PIL import Image
    ob = load_body(); me = ob.data; me.calc_loop_triangles(); rng = np.random.default_rng(21)
    V = np.array([v.co[:] for v in me.vertices]); VN = np.array([v.normal[:] for v in me.vertices]); T = np.array([t.vertices[:] for t in me.loop_triangles])
    A = .5 * np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
    # oversample, then thin to an even spread that is denser where the fur is short
    k = rng.choice(len(T), 26 * count, p=A / A.sum()); r = rng.random((len(k), 2)); fl = r.sum(1) > 1; r[fl] = 1 - r[fl]; w = np.c_[1 - r.sum(1), r]
    P = np.einsum("ij,ijk->ik", w, V[T[k]]); N = np.einsum("ij,ijk->ik", w, VN[T[k]]); N /= np.linalg.norm(N, axis=1, keepdims=True)
    L = S.fur_length(P, N); tile, bare = tile_of(P, N, rng); ok = (L > .16) & (bare < .3) & (S.ear_mask(P) < .02); P, N, L, tile = P[ok], N[ok], L[ok], tile[ok]
    lo, hi = .05, 2.0
    from scipy.spatial import cKDTree
    def thin(q):
        rad = q * (.26 + .74 * np.clip(L / 1.6, 0, 1.1)); tr = cKDTree(P); alive = np.ones(len(P), bool); keep = []
        for i in range(len(P)):
            if alive[i]: keep.append(i); alive[tr.query_ball_point(P[i], rad[i])] = False
        return np.array(keep)
    for _ in range(9):
        q = (lo + hi) / 2; kp = thin(q); lo, hi = (q, hi) if len(kp) > count else (lo, q)
        if abs(len(kp) - count) < count * .02: break
    P, N, L, tile = P[kp], N[kp], L[kp], tile[kp]; n = len(P); log("cards", n, "spacing", round(q, 3))
    F = S.flow(P, N); L = L * rng.uniform(.82, 1.18, n); B = np.cross(N, F)
    tw = np.radians(rng.normal(0, 13, n))[:, None]; F = F * np.cos(tw) + B * np.sin(tw); B = np.cross(N, F)
    roll = np.radians(rng.normal(0, 17, n))[:, None]; X = B * np.cos(roll) + N * np.sin(roll)
    wd = np.clip(L * .74, .26, 1.2) * rng.uniform(.85, 1.2, n); row = rng.integers(0, 2, n)
    SEG = [0.0, .5, 1.0]; rise = [-.06, .18, .22]; VV, NN, UV, RT = [], [], [], []
    for t, h in zip(SEG, rise):
        p = P + F * (L * t)[:, None]; g = S.grad(S.body_sdf, p, .03); d = S.body_sdf(p)
        near = np.abs(d) < L * .8                                   # hug curved surfaces; leave free ends where it falls away
        p = p + np.where(near, L * h * 1.0 - d, L * h * .5)[:, None] * np.where(near[:, None], g, N)
        half = wd * (.5 if t < 1 else .44)
        for sgn in (-1, 1):
            VV.append(p + X * (sgn * half)[:, None]); nn = N * .6 + g * .4 + X * sgn * .08; NN.append(nn / np.linalg.norm(nn, axis=1, keepdims=True))
            UV.append(np.stack([(tile + .5 + sgn * .485) / TX.COLS, (row + .004 + t * .992) / TX.ROWS], 1)); RT.append(P)
    VV, NN, UV, RT = (np.stack(a, 1).reshape(-1, a[0].shape[1]) for a in (VV, NN, UV, RT))
    o = np.arange(n)[:, None] * 6; Fc = np.concatenate([o + [0, 1, 3, 2], o + [2, 3, 5, 4]]); order = np.argsort(np.r_[np.arange(n), np.arange(n)], kind="stable"); Fc = Fc[order]
    # wind every card so its face points away from the body
    fn = np.cross(VV[Fc[:, 1]] - VV[Fc[:, 0]], VV[Fc[:, 3]] - VV[Fc[:, 0]]); bad = np.einsum("ij,ij->i", fn, NN[Fc[:, 0]]) < 0; Fc[bad] = Fc[bad][:, ::-1]
    # short cards don't need to bend: drop their middle pair of vertices and use one quad
    short = L < 1.12; cid = np.repeat(np.arange(n), 6); kv = ~(short[cid] & np.isin(np.arange(n * 6) % 6, (2, 3))); new = np.cumsum(kv) - 1
    Fs = []
    for c in range(n):
        a, b = Fc[2 * c], Fc[2 * c + 1]
        if short[c]: q = c * 6 + np.array([0, 1, 5, 4]); a0 = list(a); Fs.append(q if a0[(a0.index(c * 6) + 1) % 4] == c * 6 + 1 else q[::-1])
        else: Fs += [a, b]
    Fc = new[np.array(Fs)]; VV, NN, UV, RT, cid = VV[kv], NN[kv], UV[kv], RT[kv], cid[kv]
    np.savez_compressed(os.path.join(CACHE, "cards.npz"), V=VV, N=NN, UV=UV, F=Fc, root=RT, card=cid)
    rgba, h = TX.card_atlas(2048); save_png(rgba, "T_Sifaka_Fur_BaseColor", "Textures"); save_png(TX.eye_texture(1024), "T_Sifaka_Eye_BaseColor", "Textures")
    log("atlases saved;", n, "cards", len(Fc) * 2, "tris; colours", np.bincount(tile, minlength=8).tolist())


# ---------------------------------------------------------------------------
# Scene objects: fur, eyes, mouth, materials
# ---------------------------------------------------------------------------
def tex(nt, name, noncolor=False):
    path = os.path.join(OUT, "Textures", name + (".jpg" if name == "T_Sifaka_Body_BaseColor" else ".png")); im = bpy.data.images.get(name) or bpy.data.images.load(path); im.name = name
    if noncolor: im.colorspace_settings.name = "Non-Color"
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = im; return n


def material(kind):
    name = {"body": "M_Sifaka_Body", "fur": "M_Sifaka_Fur", "eye": "M_Sifaka_Eye"}[kind]
    m = bpy.data.materials.new(name); nt = m.node_tree; b = nt.nodes["Principled BSDF"]; L = nt.links.new
    c = tex(nt, {"body": "T_Sifaka_Body_BaseColor", "fur": "T_Sifaka_Fur_BaseColor", "eye": "T_Sifaka_Eye_BaseColor"}[kind]); L(c.outputs[0], b.inputs["Base Color"])
    if kind == "body":
        o = tex(nt, "T_Sifaka_Body_ORM", True); sp = nt.nodes.new("ShaderNodeSeparateColor"); L(o.outputs[0], sp.inputs[0]); L(sp.outputs[1], b.inputs["Roughness"])
        nn = tex(nt, "T_Sifaka_Body_Normal", True); nm = nt.nodes.new("ShaderNodeNormalMap"); sg, cb, inv = nt.nodes.new("ShaderNodeSeparateColor"), nt.nodes.new("ShaderNodeCombineColor"), nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1; L(nn.outputs[0], sg.inputs[0]); L(sg.outputs[1], inv.inputs[1])        # the file is DirectX style; Blender wants green the other way up
        L(sg.outputs[0], cb.inputs[0]); L(inv.outputs[0], cb.inputs[1]); L(sg.outputs[2], cb.inputs[2]); L(cb.outputs[0], nm.inputs["Color"]); L(nm.outputs[0], b.inputs["Normal"])
        b.inputs["Specular IOR Level"].default_value = .35
    elif kind == "fur":
        L(c.outputs[1], b.inputs["Alpha"]); b.inputs["Roughness"].default_value = .78; b.inputs["Specular IOR Level"].default_value = .22; m.surface_render_method = "DITHERED"
    else:
        b.inputs["Roughness"].default_value = .06; b.inputs["Specular IOR Level"].default_value = .38
    return m


def eye_mesh(s):
    """Eyeball with a slight corneal bulge; UV distance from the centre is the angle from the gaze axis."""
    ax = S.EYE_AX * [s, 1, 1]; r = S.nrm(np.cross([0, 0, 1.0], ax)); u = np.cross(ax, r); V, UV, F = [], [], []; rings, seg = 15, 28
    A = np.concatenate([np.linspace(0, 60, 10), np.linspace(75, 180, 6)])
    for a in A:
        rad = S.EYE_R + .055 * np.exp(-(a / 30.0) ** 2)
        for k in range(seg):
            t = 2 * np.pi * k / seg; d = np.cos(np.radians(a)) * ax + np.sin(np.radians(a)) * (np.cos(t) * r + np.sin(t) * u)
            V.append(S.EYE_C * [s, 1, 1] + rad * d); UV.append((.5 + a / 360 * np.cos(t), .5 + a / 360 * np.sin(t)))
    for i in range(len(A) - 1):
        for k in range(seg):
            q = [i * seg + k, (i + 1) * seg + k, (i + 1) * seg + (k + 1) % seg, i * seg + (k + 1) % seg]
            F.append(q)
    return np.array(V), F, np.array(UV)


def mouth_meshes():
    """Tongue and a row of small teeth above and below (hidden until the jaw opens): [(V, F, uv, bone)]."""
    out = []; rings, seg = 9, 10; V, F = [], []
    for i in range(rings):
        t = i / (rings - 1); y = -5.3 - 2.55 * t; w = .74 * np.sqrt(max(1 - (t * 1.02 - .02) ** 6, .0)) + .02; h = .15 * np.sqrt(max(1 - t ** 5, 0)) + .02
        for k in range(seg): a = 2 * np.pi * k / seg; V.append((w * np.cos(a), y, S.MOUTH_Z - .18 + h * np.sin(a) - .06 * np.cos(a) ** 2))
    for i in range(rings - 1):
        for k in range(seg): F.append([i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k])
    F.append([(rings - 1) * seg + k for k in range(seg)]); out.append((S.unmuz(V), F, (.04, .04), "jaw"))
    for up, bone in ((-1, "head"), (1, "jaw")):
        V, F = [], []
        for x in np.linspace(-.8, .8, 9):
            y = -7.32 + 1.15 * (abs(x) / .9) ** 2.2; can = .62 < abs(x) < .78; ln = (.28 if can else .14); w = .085 if can else .075
            z = -S._mid_q(np.array([[x, y, 0.0]]))[0] - up * (.37 if can else .25); o = len(V)
            V += [(x - w, y - w, z), (x + w, y - w, z), (x + w, y + w, z), (x - w, y + w, z), (x, y - .02, z + up * ln)]
            f = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]; F += [[o + i for i in (t if up > 0 else t[::-1])] for t in f]
        out.append((S.unmuz(V), F, (.96, .04), bone))
    return out


def new_object(name, V, F, uv_v, mat, normals=None):
    me = bpy.data.meshes.new(name); me.from_pydata(np.asarray(V, float).tolist(), [], [list(map(int, f)) for f in F]); me.update(); me.shade_smooth()
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lv); u = me.uv_layers.new(name="UVMap"); u.data.foreach_set("uv", np.asarray(uv_v, np.float32)[lv].ravel())
    if normals is not None: me.normals_split_custom_set_from_vertices(np.asarray(normals, float).tolist())
    me.materials.append(mat); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); return ob


def eyes_object(mat):
    V, F, U, B = [], [], [], []; o = 0
    for side, s in S.SIDES:
        v, f, u = eye_mesh(s); f = [[i + o for i in (q if s > 0 else q)] for q in f]; V.append(v); U.append(u); F += f; B += [S.bn("eye", side)] * len(v); o += len(v)
    for v, f, c, bone in mouth_meshes(): V.append(v); U.append(np.tile(c, (len(v), 1))); F += [[i + o for i in q] for q in f]; B += [bone] * len(v); o += len(v)
    V = np.vstack(V); ob = new_object("SK_Sifaka_Eyes", V, F, np.vstack(U), mat)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.to_mesh(ob.data); bm.free()
    return ob, B


def look():
    ob = load_body(); ob.data.materials.append(material("body")); z = np.load(os.path.join(CACHE, "cards.npz"))
    new_object("SK_Sifaka_Fur", z["V"], z["F"], z["UV"], material("fur"), z["N"]); eyes_object(material("eye"))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(CACHE, "look.blend"))


# ---------------------------------------------------------------------------
# Rig
# ---------------------------------------------------------------------------
FACE = ("eye_", "eyelid_", "ear_", "jaw", "nose")
LID_CLOSE = dict(upper=-50.0, lower=33.0)            # degrees about the lid bones' local X that shut the eye


def make_rig():
    from mathutils import Vector
    sc = bpy.context.scene; sc.unit_settings.system = "METRIC"; sc.unit_settings.scale_length = .01; sc.render.fps = 30
    arm = bpy.data.armatures.new("Sifaka_Skeleton"); rig = bpy.data.objects.new("Armature", arm); sc.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
    for n, h, t, z, p, d in S.skeleton():
        b = arm.edit_bones.new(n); b.head, b.tail = Vector(h), Vector(t); b.align_roll(Vector(z)); b.use_deform = d
        if p: b.parent = arm.edit_bones[p]
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
    return rig


def body_weights(rig, ob):
    """Bone-heat weights for trunk and limbs, made symmetric and smoothed; hand-shaped weights for the face."""
    arm = rig.data; names = [b.name for b in arm.bones if b.use_deform]; ix = {n: i for i, n in enumerate(names)}
    for b in arm.bones: b.use_deform = b.name in ix and not b.name.startswith(FACE)
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); rig.select_set(True); bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    for b in arm.bones: b.use_deform = b.name in ix
    me = ob.data; V = np.array([v.co[:] for v in me.vertices]); W = np.zeros((len(V), len(names))); gi = {g.index: ix[g.name] for g in ob.vertex_groups if g.name in ix}
    for v in me.vertices:
        for g in v.groups:
            if g.group in gi: W[v.index, gi[g.group]] = g.weight
    from scipy.spatial import cKDTree
    tot = W.sum(1); bad = tot < 1e-4; log("heat weights:", int(bad.sum()), "vertices unreached")
    if bad.any(): W[bad] = W[~bad][cKDTree(V[~bad]).query(V[bad])[1]]
    W /= W.sum(1, keepdims=True)
    # symmetry: average with the mirrored vertex and mirrored bone
    d, mv = cKDTree(V).query(V * [-1, 1, 1]); sw = np.array([ix[n[:-2] + {"_l": "_r", "_r": "_l"}[n[-2:]]] if n[-2:] in ("_l", "_r") else ix[n] for n in names]); W = .5 * (W + W[mv][:, sw])
    E = np.array([e.vertices[:] for e in me.edges]); deg = np.bincount(E.ravel(), minlength=len(V))[:, None]
    Q = np.abs(V * [1, 0, 0]) + V * [0, 1, 1]; L = S.limb_dist(V); digits = (((Q - S.WRIST) @ S.HAND_D > 3.2) & (L["hand"][1] < 3)) | ((Q[:, 2] < 2.4) & (Q[:, 1] < S.ANKLE[1] - 3))
    for _ in range(5):
        A = np.zeros_like(W); np.add.at(A, E[:, 0], W[E[:, 1]]); np.add.at(A, E[:, 1], W[E[:, 0]]); k = np.where(digits, .12, .5)[:, None]; W = W * (1 - k) + k * A / deg
    # face: take each control's share from what it rides on
    def claim(bone, w): W[:] = W * (1 - w[:, None]); W[:, ix[bone]] += w
    hb = ix["head"]; hd = S.sst(56.4, 59.0, V[:, 2] - .35 * np.clip(V[:, 1], -4, 5)); W *= (1 - hd)[:, None]; W[:, hb] += hd
    h = S._mouth_mid(Q); y, z = V[:, 1], V[:, 2]; band = .05 + .7 * np.clip((y + 5.9) / 1.6, 0, 1)
    claim("jaw", S.sst(band, -band, h) * S.sst(-3.4, -5.7, y) * S.sst(54.8, 56.0, z) * (z < 58.6))
    claim("nose", S.sst(1.5, .3, np.linalg.norm(Q - S.NOSE, axis=1)) * (h > .1))
    for side, s in S.SIDES:
        m = np.array([s, 1, 1.0]); q = V * m - S.EYE_C; ax = S.EYE_AX; r = S.nrm(np.cross([0, 0, 1.0], ax)); u = np.cross(ax, r); zz, X, Y = q @ ax, q @ r, q @ u
        fall = S.sst(1.75, .82, np.hypot(X, Y)) * (zz > .05) * (V[:, 0] * s > 0); el = np.degrees(np.arctan2(Y, np.maximum(np.hypot(zz, 0), .3)))
        claim(S.bn("eyelid_upper", side), fall * np.clip(el / 42, 0, 1) * (Y > 0)); claim(S.bn("eyelid_lower", side), fall * np.clip(-el / 42, 0, 1) * (Y < 0))
        claim(S.bn("ear", side), S.sst(.9, .15, L["ear"][1]) * S.sst(-.05, .5, L["ear"][0]) * (V[:, 0] * s > 0))
    return names, limit(W)


def limit(W, k=4):
    o = np.argsort(-W, 1)[:, k:]; W = W.copy(); np.put_along_axis(W, o, 0, 1); W[W < .01] = 0; return W / W.sum(1, keepdims=True)


def close_lips(ob):
    """Bring the lips together at rest, overlapping by a hair so no light shows between them. The gap is modelled slightly open so the remesh and jaw weights stay clean."""
    me = ob.data; V = np.array([v.co[:] for v in me.vertices]); Q = np.abs(V * [1, 0, 0]) + V * [0, 1, 1]; h = S._mouth_mid(Q)
    lip = S.sst(.30, .16, np.abs(h)) * S.sst(S.MOUTH_BACK + .45, S.MOUTH_BACK + .05, V[:, 1]) * S.sst(-.05, .12, S.sd_ellipsoid(S.muz(Q), *S.CAVITY))
    V[:, 2] -= lip * (h + .014 * np.sign(h) * S.sst(.015, .05, np.abs(h))); me.vertices.foreach_set("co", V.ravel()); me.update(); log("lips closed:", int((lip > .5).sum()), "vertices")


def set_weights(ob, names, W, rig):
    for g in list(ob.vertex_groups): ob.vertex_groups.remove(g)
    for m in list(ob.modifiers): ob.modifiers.remove(m)
    for j, n in enumerate(names):
        g = ob.vertex_groups.new(name=n); nz = np.flatnonzero(W[:, j] > 0); q = np.round(W[nz, j], 4)
        for w in np.unique(q): g.add(nz[q == w].tolist(), float(w), "REPLACE")
    ob.parent = rig; ob.matrix_parent_inverse.identity(); ob.modifiers.new("Armature", "ARMATURE").object = rig


def controls(rig):
    """Blender-only animation controls: IK hands and feet with poles, a look target, curl handles for fingers, toes and
    tail, and blink / jaw sliders on the head control."""
    from mathutils import Vector
    arm = rig.data; bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT"); eb = arm.edit_bones
    def new(n, h, t, parent, roll=None):
        b = eb.new(n); b.head, b.tail = Vector(h), Vector(t); b.parent = eb[parent]; b.use_deform = False
        if roll is not None: b.roll = roll
        return b
    for side, s in S.SIDES:
        m = np.array([s, 1, 1.0]); b = lambda n: S.bn(n, side)
        for c, d in (("hand", "hand"), ("foot", "foot")): new(b("CTRL_" + c), eb[b(d)].head, eb[b(d)].tail, "root", eb[b(d)].roll)
        new(b("CTRL_elbow"), (S.ELBOW + [2, 14, -2]) * m, (S.ELBOW + [2, 16, -2]) * m, "root"); new(b("CTRL_knee"), (S.KNEE + [2, -16, 2]) * m, (S.KNEE + [2, -18, 2]) * m, "root")
        for c, d in (("fingers", "middle_01"), ("toes", "toe3_01")): x = new(b("CTRL_" + c), eb[b(d)].head, eb[b(d)].tail, b("hand" if c == "fingers" else "ball"), eb[b(d)].roll)
        new(b("CTRL_look"), (S.EYE_C + S.EYE_AX * 40) * m, (S.EYE_C + S.EYE_AX * 43) * m, "root")
    new("CTRL_look", (0, -45, S.EYE_Z), (0, -50, S.EYE_Z), "root")
    for side, _ in S.SIDES: eb[S.bn("CTRL_look", side)].parent = eb["CTRL_look"]
    new("CTRL_tail", S.TAIL[1], S.TAIL[2], "pelvis", eb["tail_02"].roll)
    bpy.ops.object.mode_set(mode="OBJECT"); P = rig.pose.bones
    for pb in P: pb.rotation_mode = "QUATERNION"
    def con(bone, kind, **k):
        c = P[bone].constraints.new(kind); c.target = rig
        for a, v in k.items(): setattr(c, a, v)
        return c
    def curl(bone, src, inf=1.0): con(bone, "COPY_ROTATION", subtarget=src, mix_mode="BEFORE", target_space="LOCAL", owner_space="LOCAL", influence=inf)
    for side, s in S.SIDES:
        b = lambda n: S.bn(n, side)
        for low, c, pole in (("lowerarm", "CTRL_hand", "CTRL_elbow"), ("calf", "CTRL_foot", "CTRL_knee")):
            k = con(b(low), "IK", subtarget=b(c), chain_count=2, use_stretch=False); k.pole_target = rig; k.pole_subtarget = b(pole); k.pole_angle = pole_angle(rig, b(low), b(pole))
        for d in ("hand", "foot"): con(b(d), "COPY_ROTATION", subtarget=b("CTRL_" + d))
        con(b("lowerarm_twist_01"), "COPY_ROTATION", subtarget=b("hand"), use_x=False, use_z=False, target_space="LOCAL", owner_space="LOCAL", influence=.5, euler_order="XZY")
        for f in S.HAND:
            for j in (1, 2, 3): curl(b(f"{f}_0{j}"), b("CTRL_fingers"), .55 if f == "thumb" else 1)
        for f in S.FOOT:
            for j in (1, 2, 3): curl(b(f"{f}_0{j}"), b("CTRL_toes"), .7 if f == "hallux" else 1)
        con(b("eye"), "DAMPED_TRACK", subtarget=b("CTRL_look"), track_axis="TRACK_Y")
    for i in range(2, len(S.TAIL)): curl(f"tail_{i:02d}", "CTRL_tail")
    for prop, doc in (("blink_l", "Close the left eye"), ("blink_r", "Close the right eye"), ("jaw_open", "Open the mouth")):
        rig[prop] = 0.0; rig.id_properties_ui(prop).update(min=0.0, max=1.0, description=doc)
    def drive(bone, prop, deg):
        P[bone].rotation_mode = "XYZ"; f = P[bone].driver_add("rotation_euler", 0).driver; v = f.variables.new(); v.name = "v"; v.targets[0].id = rig; v.targets[0].data_path = f'["{prop}"]'; f.expression = f"v*{math.radians(deg):.5f}"
    for side, _ in S.SIDES:
        for lid in ("upper", "lower"): drive(S.bn("eyelid_" + lid, side), "blink_" + side.lower(), LID_CLOSE[lid])
    drive("jaw", "jaw_open", -26.0)
    a, d = arm.collections.new("Controls (Blender only)"), arm.collections.new("Skeleton (exported)")
    for bn_ in arm.bones:
        (a if bn_.name.startswith("CTRL_") else d).assign(bn_)
        if bn_.name.startswith("CTRL_"): bn_.color.palette = "THEME09"
    arm.display_type = "STICK"; rig.show_in_front = True


def pole_angle(rig, low, pole):
    """Pole angle that leaves the bind pose exactly as it is."""
    arm = rig.data; lo = arm.bones[low]; up = lo.parent; a, k, e = (np.array(v) for v in (up.head_local, lo.head_local, lo.tail_local)); pl = np.array(arm.bones[pole].head_local)
    ax = S.nrm(e - a); perp = lambda v: S.nrm(v - ax * (v @ ax)); want = perp(pl - a)
    x = np.array(up.matrix_local.col[0][:3]); yb = np.array(up.matrix_local.col[1][:3])
    # Blender aims the upper bone's X axis at the pole; measure how far the rest X is from it, about the bone
    n = np.cross(e - a, pl - a); pr = np.cross(n, yb); ang = math.acos(np.clip(S.nrm(x) @ S.nrm(pr), -1, 1))
    return ang if np.cross(x, pr) @ yb < 0 else -ang


def export(objs, rig, path):
    bpy.ops.object.select_all(action="DESELECT"); rig.select_set(True)
    for o in objs: o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"}, global_scale=1, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
        axis_forward="X", axis_up="Z", use_space_transform=True, bake_space_transform=False, add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
        use_armature_deform_only=False, use_mesh_modifiers=False, mesh_smooth_type="FACE", use_tspace=False, bake_anim=False, path_mode="STRIP", embed_textures=False)


def merged(name, parts, body_ratio, card_keep, card_wide, eye_ratio):
    """One skeletal mesh for a level of detail: thinned body, fewer but wider cards, simpler eyes."""
    new = []
    for o in parts:
        if "Fur" in o.name and not card_keep: continue
        c = o.copy(); c.data = o.data.copy(); bpy.context.scene.collection.objects.link(c); new.append(c)
        if "Fur" in o.name:
            if card_keep < 1:
                card = np.load(os.path.join(CACHE, "cards.npz"))["card"]; n = card.max() + 1; rng = np.random.default_rng(4); keep = np.zeros(n, bool); keep[rng.permutation(n)[:int(n * card_keep)]] = True
                V = np.empty(len(card) * 3); c.data.vertices.foreach_get("co", V); V = V.reshape(-1, 2, 3); mid = V.mean(1, keepdims=True); V = mid + (V - mid) * card_wide; c.data.vertices.foreach_set("co", V.ravel())
                bm = bmesh.new(); bm.from_mesh(c.data); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.flatnonzero(~keep[card])], context="VERTS"); bm.to_mesh(c.data); bm.free()
        else:
            r = body_ratio if "Body" in o.name else eye_ratio
            if r < 1:
                for m in list(c.modifiers): c.modifiers.remove(m)
                md = c.modifiers.new("d", "DECIMATE"); md.ratio = r; bpy.context.view_layer.objects.active = c; bpy.ops.object.modifier_apply(modifier="d")
    bpy.ops.object.select_all(action="DESELECT")
    for c in new: c.select_set(True)
    bpy.context.view_layer.objects.active = new[0]; bpy.ops.object.join(); ob = bpy.context.object; ob.name = ob.data.name = name
    if body_ratio < 1:                                             # decimation mixes in extra influences: back to four per vertex
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4); bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    if not any(m.type == "ARMATURE" for m in ob.modifiers): ob.modifiers.new("Armature", "ARMATURE").object = bpy.data.objects["Armature"]
    return ob


LODS = [("SK_Sifaka", 1, 1, 1, 1), ("SK_Sifaka_LOD1", .5, .48, 1.4, .5), ("SK_Sifaka_LOD2", .22, .17, 2.2, .25), ("SK_Sifaka_LOD3", .09, .0, 1, .12)]


def rig_stage():
    from scipy.spatial import cKDTree
    import json
    ob = load_body(); rig = make_rig(); names, W = body_weights(rig, ob); close_lips(ob); set_weights(ob, names, W, rig); ob.data.materials.append(material("body")); log("body skinned")
    z = np.load(os.path.join(CACHE, "cards.npz")); fur = new_object("SK_Sifaka_Fur", z["V"], z["F"], z["UV"], material("fur"), z["N"])
    V = np.array([v.co[:] for v in ob.data.vertices]); d, j = cKDTree(V).query(z["root"], k=3); w = 1 / np.maximum(d, 1e-4); w /= w.sum(1, keepdims=True)
    fur.visible_shadow = False; set_weights(fur, names, limit((W[j] * w[..., None]).sum(1)), rig)            # a card moves rigidly with its root
    eyes, B = eyes_object(material("eye")); We = np.zeros((len(B), len(names))); We[np.arange(len(B)), [names.index(b) for b in B]] = 1; set_weights(eyes, names, We, rig); log("fur and eyes skinned")
    parts = [ob, fur, eyes]; stats = {}
    for name, *a in LODS:
        o = merged(name, parts, *a); export([o], rig, os.path.join(OUT, name + ".fbx")); me = o.data; me.calc_loop_triangles()
        stats[name] = dict(vertices=len(me.vertices), triangles=len(me.loop_triangles), materials=[m.name for m in me.materials]); log(name, stats[name]); bpy.data.objects.remove(o)
    json.dump(dict(bones=len(S.skeleton()), lods=stats, body_quads=sum(len(p.vertices) == 4 for p in ob.data.polygons), body_faces=len(ob.data.polygons), cards=int(z["card"].max()) + 1, lid_close_deg=LID_CLOSE), open(os.path.join(OUT, "source_stats.json"), "w"), indent=1)
    controls(rig)
    for im in bpy.data.images:
        if im.filepath: im.filepath = "//Textures/" + os.path.basename(im.filepath)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "Sifaka.blend"), relative_remap=False); log("saved")


if STAGE == "rig": rig_stage(); sys.exit(0)
if STAGE == "look": look(); sys.exit(0)
if STAGE == "bake": bake(2048 if "--draft" in argv else 4096); sys.exit(0)
if STAGE == "cards": cards(int(argv[argv.index("--cards") + 1]) if "--cards" in argv else 11200); sys.exit(0)
