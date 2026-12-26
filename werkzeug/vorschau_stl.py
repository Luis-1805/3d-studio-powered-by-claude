import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__))); from spec import objekte
import json, sys, os, trimesh
spec = json.load(open(sys.argv[1])); d = os.path.dirname(os.path.abspath(sys.argv[1])); ms = []
for o in objekte(spec):
    for t in o["teile"]:
        m = trimesh.load(os.path.join(d, t["stl"])); m.apply_translation([o["pos"][0], o["pos"][1], 0]); ms.append(m)
trimesh.util.concatenate(ms).export(sys.argv[2]); print(sys.argv[2], round(os.path.getsize(sys.argv[2]) / 1e6, 1), "MB")
