"""Alles aus einer spec.json in einem Aufruf: Thumbnail, 3MF, Vorschau-STL, drehbare 3D-Vorschau (Artifact-Ordner).
Aufruf: python ausgabe.py <spec.json> <name> [tabs.json]
Erzeugt neben der spec: <name>.3mf, <name>_vorschau.stl, vorschau.png und den Ordner _viewer/ (index.html + m*.stl.b64.txt).
Danach: Artifact publish file_path=_viewer/index.html, root=_viewer, files=[alle m*.stl.b64.txt] (bei Updates gleicher Pfad).
"""
import os, sys, subprocess, json, glob
H = os.path.dirname(os.path.abspath(__file__)); py = sys.executable
spec, name = os.path.abspath(sys.argv[1]), sys.argv[2]; d = os.path.dirname(spec)
tabs = [os.path.abspath(sys.argv[3])] if len(sys.argv) > 3 else []
def run(*a):
    r = subprocess.run([py, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode: sys.exit(f"FEHLER {a[0]}:\n{r.stderr[-1500:]}")
    return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
if os.path.exists(r"C:\Program Files\OpenSCAD\openscad.exe"): run(os.path.join(H, "vorschau.py"), spec, os.path.join(d, "vorschau.png"))
print(run(os.path.join(H, "make3mf.py"), spec, os.path.join(d, name + ".3mf")))
print(run(os.path.join(H, "vorschau_stl.py"), spec, os.path.join(d, name + "_vorschau.stl")))
v = os.path.join(d, "_viewer"); print(run(os.path.join(H, "viewer.py"), spec, v, *tabs))
print("ARTIFACT files:", json.dumps(sorted(os.path.basename(f) for f in glob.glob(os.path.join(v, "*.b64.txt")))))
