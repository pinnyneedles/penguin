#!/usr/bin/env python3
"""Check and zip the sifaka for Unreal: python tools/package_sifaka_unreal.py  (writes dist/Sifaka_Unreal.zip)"""
import csv, json, os, shutil, subprocess, sys, zipfile
import markdown
from PIL import Image
TOOLS = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(TOOLS); SRC = os.path.join(ROOT, "sifaka"); PKG = os.path.join(ROOT, "dist", "Sifaka_Unreal")
sys.path.insert(0, TOOLS); import sifaka_geometry as S
r = subprocess.run([sys.executable, os.path.join(TOOLS, "verify_sifaka.py"), SRC], capture_output=True, text=True)
if r.returncode: sys.exit(r.stdout[-1500:] + r.stderr[-1500:])
guide = open(os.path.join(SRC, "IMPORT_GUIDE.md")).read(); rep = json.load(open(os.path.join(SRC, "verify_report.json")))["files"]
for k, v in rep.items():
    if k.startswith("SK_") and f"{v['triangles']:,}" not in guide: sys.exit(f"IMPORT_GUIDE.md: {k} has {v['triangles']:,} triangles")
shutil.rmtree(PKG, ignore_errors=True)
for d in ("Content/Meshes", "Content/Animations", "Content/Textures", "Reference", "Previews", "Source_Blender"): os.makedirs(os.path.join(PKG, d))
cp = lambda f, d: shutil.copy2(os.path.join(SRC, f), os.path.join(PKG, d))
for k in rep:
    if k.startswith("SK_"): cp(k + ".fbx", "Content/Meshes")
    if k.startswith("AN_"): cp(k + ".fbx", "Content/Animations")
cp("Sifaka_Anims.mp4", "Previews")
for f in sorted(os.listdir(os.path.join(SRC, "Textures"))): cp("Textures/" + f, "Content/Textures")
for f in sorted(os.listdir(SRC)):
    if f.startswith("Preview_"): Image.open(os.path.join(SRC, f)).convert("RGB").save(os.path.join(PKG, "Previews", f[:-4] + ".jpg"), quality=84)
for f in ("anim_report.json", "verify_report.json", "source_stats.json"): cp(f, "Reference")
with open(os.path.join(PKG, "Reference", "bones.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["bone", "parent", "x_cm", "y_cm", "z_cm", "skinned"])
    for n, h, t, z, p, d in S.skeleton(): w.writerow([n, p or "", *[round(float(c), 2) + 0.0 for c in h], "yes" if d else "no"])
code = "import bpy,os,sys\nbpy.ops.wm.open_mainfile(filepath=sys.argv[1])\nfor i in bpy.data.images:\n  if i.filepath: i.filepath='//../Content/Textures/'+os.path.basename(i.filepath)\nbpy.ops.wm.save_as_mainfile(filepath=sys.argv[2],relative_remap=False,compress=True)\nbad=[i.name for i in bpy.data.images if i.filepath and not os.path.exists(bpy.path.abspath(i.filepath))]\nprint('BLEND_OK' if not bad else bad)"
q = subprocess.run([sys.executable, "-c", code, os.path.join(SRC, "Sifaka_Anims.blend"), os.path.join(PKG, "Source_Blender", "Sifaka.blend")], capture_output=True, text=True); assert "BLEND_OK" in q.stdout, q.stdout + q.stderr
open(os.path.join(PKG, "IMPORT_GUIDE.md"), "w").write(guide)
css = "body{font:16px/1.6 system-ui,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#1d2420;background:#fafaf7}table{border-collapse:collapse;display:block;overflow-x:auto}td,th{border:1px solid #d8dbd2;padding:6px 9px;text-align:left}th,code{background:#eef0e8}img{max-width:100%;border-radius:6px}blockquote{border-left:4px solid #8a3d1f;margin-left:0;padding-left:1em;color:#565d56}@media(prefers-color-scheme:dark){body{color:#e8ebe4;background:#171a17}td,th{border-color:#343a34}th,code{background:#242924}blockquote{color:#a5ada4}}"
body = markdown.markdown(guide, extensions=["tables", "sane_lists"]).replace("</h1>", '</h1><p><img src="Previews/Preview_Reference_Pose.jpg" alt="The sifaka clinging to a trunk"></p>', 1)
open(os.path.join(PKG, "IMPORT_GUIDE.html"), "w").write(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Sifaka import guide</title><style>{css}</style>{body}</html>')
z = PKG + ".zip"
with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
    for dp, _, fs in sorted(os.walk(PKG)):
        for n in sorted(fs): p = os.path.join(dp, n); f.write(p, os.path.relpath(p, os.path.dirname(PKG)))
print("wrote", z, round(os.path.getsize(z) / 2 ** 20, 1), "MiB", "bad:", zipfile.ZipFile(z).testzip())
