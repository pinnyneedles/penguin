#!/usr/bin/env python3
"""Pose the sifaka with its control rig and render it.

    python tools/sifaka_pose.py cling out.png       # the reference photo's pose: clinging to a trunk, looking back
    python tools/sifaka_pose.py range out.png       # range of motion: blink, bite, fists, crouch, leap, tail curl
"""
import math, os, sys
import bpy, numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sifaka_geometry as S
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); BLEND = os.path.join(ROOT, "sifaka", "Sifaka.blend")
rig = None
upd = lambda: bpy.context.view_layer.update()


def load():
    global rig
    bpy.ops.wm.open_mainfile(filepath=BLEND); rig = bpy.data.objects["Armature"]


def reset():
    for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    for k in ("blink_l", "blink_r", "jaw_open"): rig[k] = 0.0
    rig.update_tag(); upd()


def turn(name, axis, deg):
    pb = rig.pose.bones[name]; h = pb.head.copy(); pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, Vector(axis)) @ Matrix.Translation(-h) @ pb.matrix; upd()


def put(name, pos, y=None, z=None):
    """Move a control; y and z give the bone's direction and up axis when it should turn too."""
    pb = rig.pose.bones[name]
    if y is None: R = pb.bone.matrix_local.to_3x3()
    else:
        y = Vector(y).normalized(); z = Vector(z); z = (z - y * z.dot(y)).normalized(); R = Matrix((y.cross(z), y, z)).transposed()
    pb.matrix = Matrix.Translation(Vector(pos)) @ R.to_4x4(); upd()


def bend(name, x=0, y=0, z=0):
    from mathutils import Euler
    rig.pose.bones[name].rotation_quaternion = Euler([math.radians(a) for a in (x, y, z)]).to_quaternion(); upd()


TRUNK = dict(p=np.array([0.0, -10.4, 30.0]), d=S.nrm([0, -.13, 1.0]), r=3.5)


def trunk_at(z): return TRUNK["p"] + TRUNK["d"] * (z - TRUNK["p"][2]) / TRUNK["d"][2]


def on_trunk(z, ang, off):
    """Point `off` cm above the bark at height z; ang 0 faces the animal, positive goes round toward its left."""
    a = math.radians(ang); n = np.array([math.sin(a), math.cos(a), 0]); return trunk_at(z) + n * (TRUNK["r"] + off), n


def cling():
    reset()
    turn("pelvis", (1, 0, 0), 14)
    for n, a in (("spine_01", -2), ("spine_02", 2), ("spine_03", 5), ("spine_04", 5), ("spine_05", 2)): turn(n, (1, 0, 0), a)
    for n, a in (("spine_03", -5), ("spine_04", -8), ("spine_05", -9), ("neck_01", -23), ("neck_02", -25), ("head", -27)): turn(n, (0, 0, 1), a)
    turn("head", (1, .1, 0), 4); turn("neck_01", (0, 1, 0), 6); turn("head", (0, 1, 0), 3)
    tan = lambda ang, s: np.array([math.cos(math.radians(ang)) * s, -math.sin(math.radians(ang)) * s, 0])
    # right hand reaches round the near side at chest height; left hand holds on above the head
    for side, z, ang, up in (("r", 41.5, -118, .25), ("l", 65.0, 100, .75)):
        s = -1 if side == "r" else 1; p, n = on_trunk(z, ang, 1.15); t = tan(ang, s)
        put(f"CTRL_hand_{side}", p, t + np.array([0, 0, up]), n); put(f"CTRL_elbow_{side}", (s * 22, 14, 14) if side == "r" else (24, 8, 46))
    # feet grip low on the trunk, knees out to the sides and up
    for side, z, ang in (("r", 27.0, -72), ("l", 25.0, 78)):
        s = -1 if side == "r" else 1; p, n = on_trunk(z, ang, 2.9); t = tan(ang, s)
        put(f"CTRL_foot_{side}", p, t + np.array([0, 0, .30]), n); put(f"CTRL_knee_{side}", (s * 34, 0, 47))
        bend(f"CTRL_fingers_{side}", -9 if side == "r" else -24); bend(f"CTRL_toes_{side}", -26)
    bend("CTRL_tail", -6.5)
    for n, a in (("tail_01", 26), ("tail_02", 20), ("tail_03", 14)): turn(n, (1, 0, 0), -a)
    e = np.array(rig.matrix_world @ rig.pose.bones["head"].matrix @ rig.data.bones["head"].matrix_local.inverted() @ Vector((0, -4.75, S.EYE_Z)))
    return e


def face_open():
    reset(); rig["jaw_open"] = 1.0; rig["blink_l"] = 1.0; rig["blink_r"] = .5; rig.update_tag(); upd()


def fists():
    reset()
    for s in "lr": bend(f"CTRL_fingers_{s}", -68); bend(f"CTRL_toes_{s}", -38)


def crouch():
    reset(); pb = rig.pose.bones["pelvis"]; pb.matrix = Matrix.Translation((0, 2, -15)) @ pb.matrix; upd(); turn("pelvis", (1, 0, 0), 12)
    for n in ("spine_02", "spine_03", "spine_04"): turn(n, (1, 0, 0), 9)
    turn("neck_01", (1, 0, 0), -16); turn("head", (1, 0, 0), -22)
    for s, k in (("l", 1), ("r", -1)): put(f"CTRL_hand_{s}", (k * 9, -17, 4), (k * .15, -1, -.35), (0, 0, 1)); put(f"CTRL_elbow_{s}", (k * 24, 8, 20)); put(f"CTRL_knee_{s}", (k * 20, -34, 26))
    bend("CTRL_tail", 9)


def leap():
    reset(); pb = rig.pose.bones["pelvis"]; pb.matrix = Matrix.Translation((0, 0, 9)) @ pb.matrix; upd(); turn("spine_03", (1, 0, 0), -9); turn("spine_05", (1, 0, 0), -8)
    for s, k in (("l", 1), ("r", -1)):
        put(f"CTRL_hand_{s}", (k * 11, -14, 74), (k * .1, -.35, 1), (0, .9, .4)); put(f"CTRL_elbow_{s}", (k * 26, 6, 60))
        put(f"CTRL_foot_{s}", (k * 6.5, 13, 11), (k * .1, -.35, -.95), (0, -.95, .35)); put(f"CTRL_knee_{s}", (k * 9, -30, 24)); bend(f"CTRL_fingers_{s}", -8)
    bend("CTRL_tail", -5)


def reach():
    reset()
    for s, k in (("l", 1), ("r", -1)): put(f"CTRL_hand_{s}", (k * 26, 0, 57), (k, -.1, .25), (0, .2, 1)); put(f"CTRL_elbow_{s}", (k * 16, 22, 40))
    turn("head", (0, 0, 1), 55); turn("neck_01", (0, 0, 1), 20); bend("CTRL_tail", 26)


def add_trunk():
    rng = np.random.default_rng(2); d = TRUNK["d"]; x = np.array([1.0, 0, 0]); y = np.cross(d, x); V, F = [], []; seg, n = 72, 130
    g = rng.normal(size=(12, 4))
    for i in range(n):
        z = -30 + 130 * i / (n - 1); c = trunk_at(z)
        for k in range(seg):
            a = 2 * math.pi * k / seg; r = TRUNK["r"] - .15 + .11 * sum(g[j, 0] * math.sin((j + 2) * a + g[j, 1] + z * .05 * g[j, 2]) for j in range(12)) * .5; V.append(c + r * (math.cos(a) * x + math.sin(a) * y))
    for i in range(n - 1):
        for k in range(seg): F.append([i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k])
    me = bpy.data.meshes.new("Trunk"); me.from_pydata([v.tolist() for v in V], [], F); me.shade_smooth(); o = bpy.data.objects.new("Trunk (preview prop)", me); bpy.context.scene.collection.objects.link(o)
    m = bpy.data.materials.new("Preview bark"); nt = m.node_tree; b = nt.nodes["Principled BSDF"]; tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (.9, .9, .12)
    no = nt.nodes.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 1.3; no.inputs["Detail"].default_value = 9; no.inputs["Roughness"].default_value = .68; rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = .32, .72; rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = (.045, .022, .014, 1), (.36, .26, .19, 1)
    bu = nt.nodes.new("ShaderNodeBump"); bu.inputs["Distance"].default_value = .6; L = nt.links.new
    L(tc.outputs["Object"], mp.inputs[0]); L(mp.outputs[0], no.inputs["Vector"]); L(no.outputs[0], rp.inputs[0]); L(rp.outputs[0], b.inputs[0]); L(no.outputs[0], bu.inputs["Height"]); L(bu.outputs[0], b.inputs["Normal"]); b.inputs["Roughness"].default_value = .95
    me.materials.append(m); return o


def studio(size, spp, sky=(.60, .68, .72), sun=((.75, .25, .55), 2.0)):
    sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.samples = spp; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4; sc.cycles.transparent_max_bounces = 24
    sc.view_settings.view_transform = "Standard"; sc.render.resolution_x, sc.render.resolution_y = size
    w = bpy.data.worlds.new("w"); sc.world = w; b = w.node_tree.nodes["Background"]; b.inputs[0].default_value = (*sky, 1); b.inputs[1].default_value = .8
    for rot, e, a in ((*sun, .12), ((1.2, 0, -2.4), 1.0, .3)):
        l = bpy.data.lights.new("Preview sun", "SUN"); l.energy = e; l.angle = a; o = bpy.data.objects.new("Preview sun", l); o.rotation_euler = rot; sc.collection.objects.link(o)
    c = bpy.data.cameras.new("Preview camera"); c.type = "ORTHO"; c.clip_end = 3000; co = bpy.data.objects.new("Preview camera", c); sc.collection.objects.link(co); sc.camera = co; return co


def shoot(cam, d, t, width, path):
    d = Vector(d).normalized(); cam.location = Vector(t) + d * 300; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    r = bpy.context.scene.render; cam.data.ortho_scale = width * max(1, r.resolution_y / r.resolution_x); r.filepath = path; bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    what, out = sys.argv[1:3]; load()
    if what == "cling":
        e = cling(); add_trunk(); spp = int(sys.argv[3]) if len(sys.argv) > 3 else 20
        d = Vector((-1, .30, .02)); cam = studio((500, 750), spp, (.62, .68, .58), ((.55, -.62, .2), 2.3)); put("CTRL_look", np.array(e) + np.array(d) * 42)
        for s in ("l", "r"): put(f"CTRL_look_{s}", np.array(e) + np.array(d) * 60 + np.array([0, 0, 0]))
        right = Vector((0, 0, 1)).cross(d.normalized()).normalized(); k = 4.46 / 53.5             # cm per photo pixel, from the eye spacing
        shoot(cam, d, Vector(e) + right * ((250 - 261) * k) - Vector((0, 0, 1)) * ((375 - 159) * k), 500 * k, out)
    else:
        Z = S.EYE_Z; J = dict(face=(face_open, (.45, -1, .05), (0, -2, 60), 16), fist=(fists, (-.35, -1, .05), (17, -9, 30), 14), feet=(fists, (.4, -1, .7), (9, -6, 2), 17), crouch=(crouch, (.8, -1, .15), (0, 0, 24), 62), leap=(leap, (1, -.35, .05), (0, 3, 41), 88), leapf=(leap, (.2, -1, .1), (0, 0, 41), 88), reach=(reach, (.3, -1, .1), (0, 0, 36), 82), reachb=(reach, (-.5, 1, .2), (0, 6, 34), 82))
        cam = studio((480, 480), 14); from PIL import Image; names = what.split(","); names = list(J) if names == ["range"] else names; ims = []
        for n in names: f, d, t, w = J[n]; f(); shoot(cam, d, t, w, out + "_.png"); ims.append(Image.open(out + "_.png").convert("RGB"))
        sh = Image.new("RGB", (480 * min(4, len(ims)), 480 * -(-len(ims) // 4)))
        for i, im in enumerate(ims): sh.paste(im, (480 * (i % 4), 480 * (i // 4)))
        sh.save(out); os.remove(out + "_.png")
