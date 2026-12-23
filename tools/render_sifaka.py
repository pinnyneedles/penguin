#!/usr/bin/env python3
"""Render views of the sifaka: python tools/render_sifaka.py file.blend out.png view[,view...] [--size 500] [--spp 24] [--nofur]"""
import os, sys
import bpy, numpy as np
from mathutils import Vector
from PIL import Image
f, out, views = sys.argv[1:4]; opt = lambda k, d: type(d)(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
SIZE, SPP = opt("--size", 500), opt("--spp", 24)
VIEWS = {   # direction to the camera, target, width (cm), aspect
    "front": ((0, -1, .06), (0, 5, 33), 72), "side": ((1, 0, .06), (0, 18, 33), 76), "back": ((.35, 1, .15), (0, 8, 33), 74), "hero": ((.75, -1, .18), (1, 4, 34), 70),
    "face": ((0, -1, .03), (0, 0, 61), 15.5), "face34": ((.8, -1, .08), (0, -2, 60.5), 16), "profile": ((1, 0, 0), (0, -2.5, 60.5), 17),
    "lipp": ((1, -.12, .0), (0, -7, 57.6), 5), "lips": ((.50, -1, .0), (.3, -8, 57.3), 3.4), "lipf": ((0, -1, .1), (0, -8, 57.3), 3.4), "nose": ((.50, -1, .04), (.2, -8, 58.6), 5.2), "ref2": ((.50, -1, .04), (.4, -2, 60.9), 13.2), "ear": ((.42, -.9, .08), (4.7, 0, 63.1), 5.5),
    "hand": ((.75, -1, .25), (17, -8.5, 31), 14), "palm": ((-.7, .6, -.35), (17, -8.5, 31), 14), "foot": ((.75, -.9, .8), (9, -7, 2), 18), "chest": ((.3, -1, .1), (1, 0, 46), 34), "leg": ((.7, -1, .2), (7, 0, 20), 34),
}
bpy.ops.wm.open_mainfile(filepath=f); sc = bpy.context.scene
for o in bpy.data.objects:
    if o.type == "MESH" and ((("LOD" in o.name) or ("Fur" in o.name and "--nofur" in sys.argv))): o.hide_render = True
sc.render.engine = "CYCLES"; sc.cycles.samples = SPP; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 4; sc.cycles.transparent_max_bounces = 24; sc.cycles.use_adaptive_sampling = True
sc.view_settings.view_transform = "Standard"; sc.render.use_persistent_data = True
w = bpy.data.worlds.new("w"); sc.world = w; w.node_tree.nodes["Background"].inputs[0].default_value = (.60, .68, .72, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .62
for rot, e, a in (((.75, .25, .55), 2.6, .12), ((1.2, 0, -2.4), 1.2, .3)):
    l = bpy.data.lights.new("s", "SUN"); l.energy = e; l.angle = a; o = bpy.data.objects.new("s", l); o.rotation_euler = rot; sc.collection.objects.link(o)
c = bpy.data.cameras.new("c"); c.type = "ORTHO"; c.clip_end = 2000; co = bpy.data.objects.new("c", c); sc.collection.objects.link(co); sc.camera = co
names = views.split(","); cols = min(3, len(names)); rows = -(-len(names) // cols); sheet = Image.new("RGB", (cols * SIZE, rows * SIZE))
sc.render.resolution_x = sc.render.resolution_y = SIZE
for i, n in enumerate(names):
    d, t, s = VIEWS[n]; co.location = Vector(t) + Vector(d).normalized() * 300; co.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler(); c.ortho_scale = s
    sc.render.filepath = out + "_.png"; bpy.ops.render.render(write_still=True); sheet.paste(Image.open(out + "_.png").convert("RGB"), (SIZE * (i % cols), SIZE * (i // cols)))
sheet.save(out); os.remove(out + "_.png")
