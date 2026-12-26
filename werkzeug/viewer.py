"""Drehbare 3D-Vorschau (three.js) als Artifact-Ordner: index.html + STLs als base64-.txt.
Aufruf: python viewer.py <spec.json> <ausgabeordner> [extra_tabs.json]
Tab 1 = ganze Druckplatte (Teile an ihrer Position, Farbe = Filament), dann ein Tab je Objekt (erstes Vorkommen).
extra_tabs.json: [{"name": "...", "layers": [{"stl": "...", "color": "#...", "opacity": 1, "pos": [x, y, z]}]}]
Danach mit dem Artifact-Werkzeug index.html (root = Ausgabeordner, files = *.txt) veröffentlichen.
"""
import json, os, sys, base64, re, trimesh, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from spec import objekte

spec_p, out = sys.argv[1], sys.argv[2]
d = os.path.dirname(os.path.abspath(spec_p)); spec = json.load(open(spec_p, encoding="utf-8"))
extra = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 else []
os.makedirs(out, exist_ok=True)
for f in os.listdir(out):
    if f.endswith(".b64.txt"): os.remove(os.path.join(out, f))
farbe = [f["farbe"] for f in spec["filamente"]]
dateien = {}

def datei(stl, pos):
    key = (stl, tuple(pos))
    if key not in dateien:
        m = trimesh.load(os.path.join(d, stl)); m.apply_translation(list(pos) + [0] * (3 - len(pos)))
        name = f"m{len(dateien)}.stl.b64.txt"
        open(os.path.join(out, name), "w").write(base64.b64encode(m.export(file_type="stl")).decode())
        dateien[key] = name
    return dateien[key]

models = [{"name": "Druckplatte", "layers": [{"file": datei(t["stl"], o["pos"]), "color": farbe[t["filament"] - 1], "opacity": 1}
                                            for o in objekte(spec) for t in o["teile"]]}]
gesehen = set()
for o in objekte(spec):
    typ = re.sub(r"\s*\(\d+\)$", "", o["name"])
    if typ in gesehen: continue
    gesehen.add(typ)
    models.append({"name": typ, "layers": [{"file": datei(t["stl"], [0, 0]), "color": farbe[t["filament"] - 1], "opacity": 1} for t in o["teile"]]})
for tab in extra:
    models.append({"name": tab["name"], "legend": tab.get("legend"),
                   "layers": [{"file": datei(l["stl"], l.get("pos", [0, 0])), "color": l["color"], "opacity": l.get("opacity", 1)} for l in tab["layers"]]})
html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "viewer_vorlage.html"), encoding="utf-8").read()
html = html.replace("__MODELS__", json.dumps(models, ensure_ascii=False)).replace("__TITLE__", spec["titel"])
open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(html)
print(out, len(models), "Ansichten,", len(dateien), "Dateien")
