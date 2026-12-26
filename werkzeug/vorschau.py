import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); from spec import objekte
# Erzeugt eine OpenSCAD-Szene aus einer 3MF-Spezifikation (Farbe je Filament) und rendert ein PNG.
import json, sys, subprocess, os
spec = json.load(open(sys.argv[1])); out = sys.argv[2]; d = os.path.dirname(os.path.abspath(sys.argv[1]))
farbe = {i + 1: f["farbe"] for i, f in enumerate(spec["filamente"])}
lines = []
for o in objekte(spec):
    x, y = o["pos"]
    for t in o["teile"]:
        lines.append(f'translate([{x},{y},{0.02 if t["filament"] > 1 else 0}]) color("{farbe[t["filament"]]}") import("{os.path.join(d, t["stl"]).replace(os.sep, "/")}");')
scad = os.path.join(d, "_vorschau.scad"); open(scad, "w").write("\n".join(lines))
import shutil
exe = os.environ.get("OPENSCAD") or shutil.which("openscad") or r"C:\Program Files\OpenSCAD\openscad.exe"
pre = ["xvfb-run", "-a"] if sys.platform.startswith("linux") and shutil.which("xvfb-run") else []
subprocess.run(pre + [exe, "-o", out, "--imgsize=512,512", "--viewall", "--autocenter",
                "--camera=0,0,0,55,0,25,0", "--colorscheme=Tomorrow", scad], capture_output=True)
print(out, os.path.exists(out))
