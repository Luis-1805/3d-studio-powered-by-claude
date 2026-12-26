"""Bambu-Studio-3MF (X2D) aus einer spec.json. Aufruf: python make3mf.py <spec.json> <ziel.3mf>
spec: {"titel", "duese": "0.4"|"0.2", "filamente": [{"farbe": "#RRGGBB"}],   (Profil: Bambu PETG Basic, siehe profil.py)
       "einstellungen": {...Projekt-Overrides, z. B. "enable_support": "0"},
       "objekte": [{"name", "pos": [x, y], "drehung": 0, "einstellungen": {"wall_loops": "3", ...},
                    "teile": [{"name", "stl", "filament": 1}]}]       # STLs schon in Drucklage, relativ zur spec
       oder statt "objekte": "platten": [{"name", "objekte": [...]}]}   # mehrere Druckplatten
Prüft: Teile innerhalb 256x256 (2 mm Rand). Namen werden XML-escaped. Vorschaubild: spec["vorschau"] (PNG) falls vorhanden.
"""
import json, sys, zipfile, uuid, io, os, math, trimesh
from xml.sax.saxutils import escape
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); import profil
X = lambda t: escape(str(t), {'"': "&quot;"})
U = lambda: str(uuid.uuid4())
BED = 256.0; STRIDE = BED * 1.2

spec = json.load(open(sys.argv[1], encoding="utf-8")); out = os.path.abspath(sys.argv[2])
os.chdir(os.path.dirname(os.path.abspath(sys.argv[1])))
TPL = zipfile.ZipFile(os.path.join(H, "vorlage", "bambu_vorlage_x2d.3mf"))
farben = [f["farbe"] for f in spec["filamente"]]
proj = profil.baue(json.loads(TPL.read("Metadata/project_settings.config")), str(spec.get("duese", "0.4")), len(farben))
proj["filament_colour"] = farben; proj["filament_multi_colour"] = farben
proj.update(spec.get("einstellungen", {}))
platten = spec.get("platten") or [{"name": "", "objekte": spec["objekte"]}]
cols = math.ceil(math.sqrt(len(platten)))
NS = ('unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
      'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"')
def mesh_xml(i, m):
    v = "".join(f'<vertex x="{a:.6f}" y="{b:.6f}" z="{c:.6f}"/>' for a, b, c in m.vertices)
    t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
    return f'<object id="{i}" p:UUID="{U()}" type="model"><mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh></object>'
def tf(th, x, y):
    c, s = math.cos(math.radians(th)), math.sin(math.radians(th))
    return f"{c:.8f} {s:.8f} 0 {-s:.8f} {c:.8f} 0 0 0 1 {x:.4f} {y:.4f} 0"

files, res, build, cfg, asm, plates = {}, [], [], ['<?xml version="1.0" encoding="UTF-8"?>\n<config>'], [], []
nid, k, cache = 1, 0, {}
for pi, pl in enumerate(platten):
    ox, oy = (pi % cols) * STRIDE, -(pi // cols) * STRIDE; inst = []
    for o in pl["objekte"]:
        k += 1; path = f"3D/Objects/object_{k}.model"; meshes, comps, parts = [], [], []
        x, y = o["pos"]; th = o.get("drehung", 0); c, s = math.cos(math.radians(th)), math.sin(math.radians(th))
        for p in o["teile"]:
            if p["stl"] not in cache: cache[p["stl"]] = trimesh.load(p["stl"])
            m = cache[p["stl"]]; meshes.append(mesh_xml(nid, m)); parts.append((nid, p, len(m.faces)))
            xy = m.vertices[:, :2] @ [[c, s], [-s, c]] + [x, y]
            assert xy.min() >= 2 and xy.max() <= BED - 2, f'{o["name"]} ragt über das Bett: {xy.min(0)}..{xy.max(0)}'
            comps.append(f'<component p:path="/{path}" objectid="{nid}" p:UUID="{U()}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'); nid += 1
        files[path] = f'<?xml version="1.0" encoding="UTF-8"?>\n<model {NS}><metadata name="BambuStudio:3mfVersion">1</metadata><resources>{"".join(meshes)}</resources><build/></model>'
        oid = nid; nid += 1; T = tf(th, x + ox, y + oy)
        res.append(f'<object id="{oid}" p:UUID="{U()}" type="model"><components>{"".join(comps)}</components></object>')
        build.append(f'<item objectid="{oid}" p:UUID="{U()}" transform="{T}" printable="1"/>')
        ovr = "".join(f'\n    <metadata key="{a}" value="{X(b)}"/>' for a, b in o.get("einstellungen", {}).items())
        cfg.append(f'  <object id="{oid}">\n    <metadata key="name" value="{X(o["name"])}"/>\n    <metadata key="extruder" value="{parts[0][1]["filament"]}"/>{ovr}')
        for pid, p, fc in parts:
            cfg.append(f'    <part id="{pid}" subtype="normal_part" uuid="{U()}">\n      <metadata key="name" value="{X(p["name"])}"/>\n'
                       f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n      <metadata key="extruder" value="{p["filament"]}"/>\n'
                       f'      <mesh_stat face_count="{fc}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n    </part>')
        cfg.append('  </object>')
        inst.append(f'    <model_instance>\n      <metadata key="object_id" value="{oid}"/>\n      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="{1000 + k}"/>\n    </model_instance>')
        asm.append(f'   <assemble_item object_id="{oid}" instance_id="0" transform="{T}" offset="0 0 0" />')
    n = pi + 1
    plates.append(f'  <plate>\n    <metadata key="plater_id" value="{n}"/>\n    <metadata key="plater_name" value="{X(pl.get("name", ""))}"/>\n'
                  '    <metadata key="locked" value="false"/>\n    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
                  f'    <metadata key="thumbnail_file" value="Metadata/plate_{n}.png"/>\n    <metadata key="thumbnail_no_light_file" value="Metadata/plate_no_light_{n}.png"/>\n'
                  f'    <metadata key="top_file" value="Metadata/top_{n}.png"/>\n    <metadata key="pick_file" value="Metadata/pick_{n}.png"/>\n'
                  + "\n".join(inst) + '\n  </plate>')
cfg.append("\n".join(plates) + '\n  <assemble>\n' + "\n".join(asm) + '\n  </assemble>\n</config>\n')
main = TPL.read("3D/3dmodel.model").decode()
head = main[:main.index("<resources>")].replace('<metadata name="Title"></metadata>', f'<metadata name="Title">{X(spec["titel"])}</metadata>')
main = head + f'<resources>{"".join(res)}</resources><build p:UUID="{U()}">{"".join(build)}</build></model>'
mrels = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         + "".join(f'<Relationship Target="/{p}" Id="rel-{i + 1}" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>' for i, p in enumerate(files)) + '</Relationships>')
vp = spec.get("vorschau", "")
big = open(vp, "rb").read() if vp and os.path.exists(vp) else TPL.read("Metadata/plate_1.png")
b = io.BytesIO(); Image.open(io.BytesIO(big)).resize((128, 128)).save(b, "PNG"); small = b.getvalue()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for n in ("[Content_Types].xml", "_rels/.rels", "Metadata/slice_info.config", "Metadata/filament_sequence.json", "Metadata/cut_information.xml"):
        z.writestr(n, TPL.read(n))
    z.writestr("3D/3dmodel.model", main); z.writestr("3D/_rels/3dmodel.model.rels", mrels)
    for p, c in files.items(): z.writestr(p, c)
    z.writestr("Metadata/model_settings.config", "\n".join(cfg))
    z.writestr("Metadata/project_settings.config", json.dumps(proj, indent=4))
    for n in range(1, len(platten) + 1):
        for f in ("plate", "plate_no_light", "top", "pick"): z.writestr(f"Metadata/{f}_{n}.png", big)
        z.writestr(f"Metadata/plate_{n}_small.png", small)
import xml.dom.minidom as md
with zipfile.ZipFile(out) as z:
    for n in z.namelist():
        if n.endswith((".model", "model_settings.config")): md.parseString(z.read(n))
print(out, len(platten), "Platte(n),", k, "Objekte,", nid - 1 - k, "Teile, XML ok")
