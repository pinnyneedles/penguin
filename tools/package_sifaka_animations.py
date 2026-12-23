#!/usr/bin/env python3
"""Check and zip the sifaka's animation clips: python tools/package_sifaka_animations.py  (writes dist/Sifaka_Animations.zip)"""
import json, os, re, shutil, subprocess, sys, zipfile
import markdown
from PIL import Image
TOOLS = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(TOOLS); SRC = os.path.join(ROOT, "sifaka"); PKG = os.path.join(ROOT, "dist", "Sifaka_Animations")
r = subprocess.run([sys.executable, os.path.join(TOOLS, "verify_sifaka.py"), SRC], capture_output=True, text=True)
if r.returncode: sys.exit(r.stdout[-1500:] + r.stderr[-1500:])
guide = open(os.path.join(SRC, "ANIMATION_GUIDE.md")).read(); plan = json.load(open(os.path.join(SRC, "anim_report.json")))
for name, c in plan.items():                                                                        # the guide's table must match the files
    row = re.search(rf"^\| `{name}` \| ([\d.]+) s \| (yes|no) \| ([^|]*)\|", guide, re.M); v = max(map(abs, c.get("speed", [0])))
    if not row or abs(float(row[1]) - c["frames"] / 30) > .006 or (row[2] == "yes") != c["loop"] or (v and f"{v:g} cm/s" not in row[3]): sys.exit(f"ANIMATION_GUIDE.md: check the row for {name}")
shutil.rmtree(PKG, ignore_errors=True)
for d in ("Content/Animations", "Reference", "Previews", "Source_Blender"): os.makedirs(os.path.join(PKG, d))
cp = lambda f, d: shutil.copy2(os.path.join(SRC, f), os.path.join(PKG, d))
for name in plan: cp(name + ".fbx", "Content/Animations")
cp("Sifaka_Moves.mp4", "Previews"); cp("Sifaka_Anims.mp4", "Previews"); cp("anim_report.json", "Reference"); cp("verify_report.json", "Reference")
os.makedirs(os.path.join(PKG, "Source_Blender", "Textures"))
for f in sorted(os.listdir(os.path.join(SRC, "Textures"))): im = Image.open(os.path.join(SRC, "Textures", f)); im.resize((im.width // 2, im.height // 2), Image.LANCZOS).save(os.path.join(PKG, "Source_Blender", "Textures", f), **({"quality": 90} if f.endswith("jpg") else {}))      # half size: only for viewing the .blend
code = "import bpy,os,sys\nbpy.ops.wm.open_mainfile(filepath=sys.argv[1])\nfor i in bpy.data.images:\n  if i.filepath: i.filepath='//Textures/'+os.path.basename(i.filepath)\nbpy.ops.wm.save_as_mainfile(filepath=sys.argv[2],relative_remap=False,compress=True)\nbad=[i.name for i in bpy.data.images if i.filepath and not os.path.exists(bpy.path.abspath(i.filepath))]\nprint('BLEND_OK' if not bad else bad)"
q = subprocess.run([sys.executable, "-c", code, os.path.join(SRC, "Sifaka_Anims.blend"), os.path.join(PKG, "Source_Blender", "Sifaka_Anims.blend")], capture_output=True, text=True); assert "BLEND_OK" in q.stdout, q.stdout + q.stderr
open(os.path.join(PKG, "ANIMATION_GUIDE.md"), "w").write(guide)
css = "body{font:16px/1.6 system-ui,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#1d2420;background:#fafaf7}table{border-collapse:collapse;display:block;overflow-x:auto}td,th{border:1px solid #d8dbd2;padding:6px 9px;text-align:left}th,code{background:#eef0e8}img{max-width:100%;border-radius:6px}blockquote{border-left:4px solid #8a3d1f;margin-left:0;padding-left:1em;color:#565d56}@media(prefers-color-scheme:dark){body{color:#e8ebe4;background:#171a17}td,th{border-color:#343a34}th,code{background:#242924}blockquote{color:#a5ada4}}"
body = markdown.markdown(guide, extensions=["tables", "sane_lists"]).replace("</h1>", '</h1><p><video src="Previews/Sifaka_Moves.mp4" controls loop muted autoplay playsinline style="max-width:100%;border-radius:6px"></video></p>', 1)
open(os.path.join(PKG, "ANIMATION_GUIDE.html"), "w").write(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Sifaka animation guide</title><style>{css}</style>{body}</html>')
z = PKG + ".zip"
with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
    for dp, _, fs in sorted(os.walk(PKG)):
        for n in sorted(fs): p = os.path.join(dp, n); f.write(p, os.path.relpath(p, os.path.dirname(PKG)))
print("wrote", z, round(os.path.getsize(z) / 2 ** 20, 1), "MiB", "bad:", zipfile.ZipFile(z).testzip())
