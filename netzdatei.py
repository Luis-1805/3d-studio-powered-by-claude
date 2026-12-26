"""STL- und 3MF-Dateien lesen (ohne Zusatzpakete). lade(pfad) -> [{"name", "farbe", "v": (n,3), "f": (m,3)}] in mm."""
import json, math, os, posixpath, re, xml.etree.ElementTree as ET, zipfile
from xml.sax.saxutils import escape
import numpy as np

EINHEIT = {"micron": .001, "millimeter": 1, "centimeter": 10, "inch": 25.4, "foot": 304.8, "meter": 1000}
GRENZE = 1_500_000_000                                # entpackte Bytes, Schutz vor kaputten Archiven
ohne = lambda t: t.rsplit("}", 1)[-1]

def lade_stl(pfad):
    d = open(pfad, "rb").read(); n = int.from_bytes(d[80:84], "little") if len(d) >= 84 else 0
    if n and len(d) >= 84 + 50 * n:
        a = np.frombuffer(d, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84); p = a["v"].reshape(-1, 3).astype(float)
    else:
        z = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", d); p = np.array(z, dtype="S32").astype(float).reshape(-1, 3)
    if not len(p) or len(p) % 3: raise ValueError("Die STL-Datei ist leer oder beschädigt")
    v, i = np.unique(np.round(p, 5), axis=0, return_inverse=True)
    return [{"name": os.path.splitext(os.path.basename(pfad))[0], "farbe": None, "v": v, "f": i.reshape(-1, 3)}]

def _matrix(t):
    M = np.eye(4)
    if t: M[:, :3] = np.array(t.split(), float).reshape(4, 3)
    return M                                          # Zeilenvektoren: p' = p @ M

def _zahlen(block, tag, namen, typ):
    """Zahlen aller <tag a="1" b="2" c="3"/> eines Blocks. Schneller Weg, sonst Regex, sonst None (dann liest ET)."""
    n = block.count(b"<" + tag + b" ")
    if not n: return np.zeros((0, 3), typ)
    t = block.replace(b"<" + tag, b" ").replace(b"/>", b" ").replace(b"\n", b" ").replace(b"\r", b" ").replace(b"\t", b" ")
    for k in namen: t = t.replace(k + b'="', b" ")
    t = t.replace(b'"', b" ")
    if not re.search(rb"[^0-9eE+\-. ]", t):
        a = np.fromstring(t, float, sep=" ")
        if a.size == 3 * n: return a.reshape(-1, 3).astype(typ)
    m = re.findall(rb"<" + tag + rb"\s+" + rb"\s+".join(k + rb'="([^"]*)"' for k in namen), block)
    return np.array(m, dtype="S32").astype(float).astype(typ).reshape(-1, 3) if len(m) == n else None

def _modell(z, name):
    """Objekte und Druckliste einer .model-Datei."""
    roh = z.read(name); netze = []
    def raus(m):
        q = m.group(0); i = q.find(b"<triangles"); v = _zahlen(q[q.find(b">", q.find(b"<vertices")) + 1:q.find(b"</vertices")], b"vertex", (b"x", b"y", b"z"), float)
        t = _zahlen(q[q.find(b">", i) + 1:q.find(b"</triangles")], b"triangle", (b"v1", b"v2", b"v3"), np.int64) if i > 0 else None
        if v is None or t is None: return q
        mal = None
        if b"paint_color" in q:                       # in Bambu Studio aufgemalte Farben, je Dreieck
            mal = {}
            for n, d in enumerate(re.finditer(rb"<triangle\b[^>]*>", q[i:])):
                w = re.search(rb'paint_color="([0-9A-Fa-f]+)"', d.group(0))
                if w: mal[n] = w[1].decode()
        netze.append((v, t, mal)); return b'<mesh nr="%d"/>' % (len(netze) - 1)
    wurzel = ET.fromstring(re.sub(rb"<mesh\b.*?</mesh>", raus, roh, flags=re.S)); obj, bau = {}, []
    pf = lambda e: next((w for k, w in e.attrib.items() if ohne(k) == "path"), None)
    for e in wurzel.iter():
        t = ohne(e.tag)
        if t == "object":
            V, T, komp, mal = np.zeros((0, 3)), np.zeros((0, 3), np.int64), [], None
            for c in e.iter():
                u = ohne(c.tag)
                if u == "component": komp.append((pf(c), c.get("objectid"), _matrix(c.get("transform"))))
                if u == "mesh":
                    if c.get("nr") is not None: V, T, mal = netze[int(c.get("nr"))]
                    else:
                        V = np.array([[float(q.get(k)) for k in "xyz"] for q in c.iter() if ohne(q.tag) == "vertex"], float).reshape(-1, 3)
                        T = np.array([[int(q.get(k)) for k in ("v1", "v2", "v3")] for q in c.iter() if ohne(q.tag) == "triangle"], np.int64).reshape(-1, 3)
            obj[e.get("id")] = {"name": e.get("name"), "typ": e.get("type", "model"), "v": V, "f": T, "komp": komp, "mal": mal}
        elif t == "item": bau.append((pf(e), e.get("objectid"), _matrix(e.get("transform"))))
    return obj, bau, EINHEIT.get(wurzel.get("unit", "millimeter"), 1)

FEIN = .5                                                                  # mm: kleinere Farbdreiecke fasst die Ansicht zusammen
def _malen(v, f, mal):
    """Aufgemalte Farben auflösen: teilt bemalte Dreiecke wie Bambu Studio. Ergebnis: v, f, Filamentnummer je Dreieck (0 = wie das Teil)."""
    V = [tuple(p) for p in v.tolist()]; F, N, mitte, merk = [], [], {}, {}; g = FEIN * FEIN
    def mi(a, b):
        k = (a, b) if a < b else (b, a); m = mitte.get(k)
        if m is None: p, q = V[a], V[b]; m = mitte[k] = len(V); V.append(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2))
        return m
    def lies(z):
        """Baum aus Zahlen: Blatt = Filament, sonst (Seiten, Ecke, Kinder, häufigste Farbe)."""
        c = next(z, 0); s = c & 3
        if not s:
            w = c >> 2
            if w == 3:
                e = next(z, 0); w = 3 + e
                while e == 15: e = next(z, 0); w += e
            return w
        K = [lies(z) for _ in range(s + 1)]
        if all(k.__class__ is int and k == K[0] for k in K): return K[0]
        G = [k if k.__class__ is int else k[3] for k in K]; return s, (c >> 2) % 3, K[::-1], max(G, key=G.count)      # gespeichert ist die Reihenfolge rückwärts
    def male(b, d):
        if b.__class__ is not int:
            p, q, r = V[d[0]], V[d[1]], V[d[2]]
            if max((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2, (q[0] - r[0]) ** 2 + (q[1] - r[1]) ** 2 + (q[2] - r[2]) ** 2, (p[0] - r[0]) ** 2 + (p[1] - r[1]) ** 2 + (p[2] - r[2]) ** 2) < g: b = b[3]
        if b.__class__ is int: F.append(d); N.append(b); return
        s, j, K, _ = b; a, b, e = d[j], d[(j + 1) % 3], d[(j + 2) % 3]
        if s == 1: m = mi(b, e); T = ((a, b, m), (m, e, a))
        elif s == 2: m, o = mi(a, b), mi(e, a); T = ((a, m, o), (m, b, o), (b, e, o))
        else: m, o, p = mi(a, b), mi(b, e), mi(e, a); T = ((a, m, p), (m, b, o), (o, e, p), (m, o, p))
        for k, t in zip(K, T): male(k, t)
    for n, d in enumerate(f.tolist()):
        c = mal.get(n)
        if c is None: F.append(d); N.append(0); continue
        if c not in merk: merk[c] = lies(iter([int(x, 16) for x in reversed(c)]))
        male(merk[c], d)
    return np.array(V), np.array(F, np.int64), np.array(N)

def lade_3mf(pfad): return voll_3mf(pfad)["teile"]
def voll_3mf(pfad, malen=False):
    """teile (mit Platte und Filamentnummer), platten (Name, Ursprung), filamente, Bettmaß, Drucker. Lage wie in Bambu Studio."""
    with zipfile.ZipFile(pfad) as z:
        if sum(i.file_size for i in z.infolist()) > GRENZE: raise ValueError("Die 3MF-Datei ist entpackt zu groß")
        namen = {n.lower(): n for n in z.namelist()}; haupt = namen.get("3d/3dmodel.model") or next((n for n in z.namelist() if n.lower().endswith(".model")), None)
        if not haupt: raise ValueError("In der 3MF-Datei steckt kein Modell")
        cache = {}; hol = lambda n: cache.setdefault(n, None) or cache.__setitem__(n, _modell(z, n)) or cache[n]
        cfg, bez, pl, wo = {}, {}, [], {}
        try: cfg = json.loads(z.read("Metadata/project_settings.config"))
        except Exception: pass
        farben = cfg.get("filament_colour") or []
        try:
            ms = ET.fromstring(z.read("Metadata/model_settings.config"))
            for o in ms.iter("object"):
                md = {m.get("key"): m.get("value") for m in o.findall("metadata")}; bez[(o.get("id"), None)] = md
                for p in o.findall("part"): bez[(o.get("id"), p.get("id"))] = {**{m.get("key"): m.get("value") for m in p.findall("metadata")}, "subtype": p.get("subtype")}
                if len(o.findall("part")) == 1 and (md.get("extruder") or "0") != "0": bez[(o.get("id"), o.find("part").get("id"))]["extruder"] = md["extruder"]      # so liest es auch Bambu Studio
            for p in ms.iter("plate"):
                md = {m.get("key"): m.get("value") for m in p.findall("metadata")}
                for i in p.findall("model_instance"): x = {m.get("key"): m.get("value") for m in i.findall("metadata")}; wo[(x.get("object_id"), int(x.get("instance_id") or 0))] = len(pl)
                pl.append({"nr": len(pl) + 1, "name": (md.get("plater_name") or "").strip()})
        except Exception: pass
        out = []
        try: xy = np.array([[float(k) for k in p.split("x")] for p in cfg["printable_area"]]); bett = (xy.max(0) - xy.min(0)).tolist()
        except Exception: bett = [256.0, 256.0]
        sp = math.ceil(math.sqrt(len(pl))) or 1       # Bambu Studio legt die Platten im Raster mit 20 % Abstand aus
        for i, p in enumerate(pl): p["x"], p["y"] = (i % sp) * bett[0] * 1.2, -(i // sp) * bett[1] * 1.2
        def nummer(*e):
            for x in e:
                if x and (x.get("extruder") or "0") != "0": return int(x["extruder"])
            return 1
        def farbe(*e):
            for x in e:
                if x and x.get("extruder", "0") not in ("0", None):
                    try: return farben[int(x["extruder"]) - 1][:7]
                    except (IndexError, ValueError): return None
        def geh(datei, oid, M, wurzel, tiefe, stueck):
            if tiefe > 8: return
            o = hol(datei)[0].get(oid)
            if o is None: return
            oben, teil = bez.get((wurzel, None), {}), bez.get((wurzel, oid), {})
            if teil.get("subtype", "normal_part") not in ("normal_part", None) or o["typ"] not in ("model", "solidsupport", "surface"): return   # Modifizierer weglassen
            if len(o["f"]):
                v, f, n = o["v"], o["f"], None
                if malen and o["mal"]: v, f, n = _malen(v, f, o["mal"])
                v = np.c_[v, np.ones(len(v))] @ M
                if np.linalg.det(M[:3, :3]) < 0: f = f[:, ::-1]
                out.append({"name": teil.get("name") or oben.get("name") or o["name"] or f"Teil {len(out) + 1}", "farbe": farbe(teil, oben), "v": v[:, :3], "f": f, "filament": nummer(teil, oben), "platte": wo.get(stueck), "instanz": stueck[1], "objekt": wurzel, "teil": oid, "mal": n})
            for pf, i, T in o["komp"]: geh(namen.get(pf.lstrip("/").lower(), haupt) if pf else datei, i, T @ M, wurzel, tiefe + 1, stueck)
        obj, bau, eh = hol(haupt)
        zahl = {}
        for pf, i, M in bau or [(None, i, np.eye(4)) for i in obj]: zahl[i] = zahl.get(i, -1) + 1; geh(namen.get(pf.lstrip("/").lower(), haupt) if pf else haupt, i, M, i, 0, (i, zahl[i]))
        for t in out: t["v"] = t["v"] * eh
    if not out: raise ValueError("Diese 3MF-Datei enthält nur fertige Druckdaten (G-Code), kein Modell" if ".gcode" in pfad.lower() else "Die 3MF-Datei enthält keine Körper")
    lo = np.vstack([t["v"].min(0) for t in out]).min(0)
    for t in out: t["v"] = t["v"] - [0, 0, lo[2]]
    for t in out:                                     # nicht eingetragen: nach der Lage zuordnen
        if t["platte"] is None and pl:
            m = (t["v"].min(0) + t["v"].max(0)) / 2; t["platte"] = next((k for k, p in enumerate(pl) if p["x"] <= m[0] <= p["x"] + bett[0] and p["y"] <= m[1] <= p["y"] + bett[1]), None)
    for k, p in enumerate(pl):
        if not p["name"]:
            n = list(dict.fromkeys(bez.get((t["objekt"], None), {}).get("name") or t["name"] for t in out if t["platte"] == k)); p["inhalt"] = n[0] if len(n) == 1 else f"{len(n)} Teile" if n else "leer"
    g = lambda k, i: (cfg.get(k) or [""] * (i + 1))[i] if i < len(cfg.get(k) or []) else ""
    fil = [{"nr": i + 1, "farbe": c[:7] or "#8A949E", "typ": g("filament_type", i), "profil": g("filament_settings_id", i).split(" @")[0]} for i, c in enumerate(farben)]
    return {"teile": out, "platten": pl, "filamente": fil, "bett": bett, "drucker": (cfg.get("printer_settings_id") or "").replace("Bambu Lab ", "").replace(" nozzle", " mm")}

def auf_bett(g, bett, drucker):
    """Zeigt eine für einen anderen Drucker eingerichtete 3MF auf dem eigenen Bett: jede Platte bleibt mittig, die Teile wandern mit."""
    alt = g["bett"]; d = re.sub(r" [\d.]+ mm$", "", g["drucker"]); g["fremd"] = d if d and d != drucker else ""
    if [round(x) for x in alt] == [round(x) for x in bett]: return
    sp = math.ceil(math.sqrt(len(g["platten"]))) or 1; V = []
    for i, p in enumerate(g["platten"]):
        x, y = (i % sp) * bett[0] * 1.2, -(i // sp) * bett[1] * 1.2; V.append([x + bett[0] / 2 - p["x"] - alt[0] / 2, y + bett[1] / 2 - p["y"] - alt[1] / 2, 0]); p["x"], p["y"] = x, y
    for t in g["teile"]: t["v"] = t["v"] + V[t["platte"] or 0] if V else t["v"]
    g["bett"] = bett

def stl_schreiben(pfad, v, f):
    d = np.zeros(len(f), np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("a", "<u2")])); d["p"] = np.asarray(v, np.float32)[np.asarray(f)]
    with open(pfad, "wb") as h: h.write(b"\0" * 80 + len(f).to_bytes(4, "little") + d.tobytes())
def schreibe(pfad, art, teile):
    """Teile [{name, farbe, v, f}] als stl, obj, 3mf oder glb schreiben, in ihrer jetzigen Lage. STL kennt nur ein gemeinsames Netz ohne Farben."""
    import trimesh; T = [{**t, "farbe": (t.get("farbe") or "#8A949E")[:7], "v": np.asarray(t["v"], float), "f": np.asarray(t["f"], np.int64)} for t in teile]; x = lambda s: escape(str(s or "Teil"), {'"': "&quot;"})
    if art == "stl":
        ab = np.cumsum([0] + [len(t["v"]) for t in T]); return stl_schreiben(pfad, np.vstack([t["v"] for t in T]), np.vstack([t["f"] + a for t, a in zip(T, ab)]))
    if art == "obj":
        mtl = os.path.splitext(pfad)[0] + ".mtl"; F = list(dict.fromkeys(t["farbe"] for t in T)); n = 1
        with open(mtl, "w", encoding="utf-8") as h: h.writelines(f"newmtl farbe{i}\nKd {' '.join(f'{int(f[j:j + 2], 16) / 255:.4f}' for j in (1, 3, 5))}\n" for i, f in enumerate(F))
        with open(pfad, "w", encoding="utf-8") as h:
            h.write(f"mtllib {os.path.basename(mtl)}\n")
            for t in T: h.write("o " + re.sub(r"\s+", "_", t["name"] or "Teil") + "\n" + "".join("v %.5f %.5f %.5f\n" % tuple(p) for p in t["v"]) + f"usemtl farbe{F.index(t['farbe'])}\n" + "".join("f %d %d %d\n" % tuple(d) for d in t["f"] + n)); n += len(t["v"])
        return
    if art == "3mf":
        F = list(dict.fromkeys(t["farbe"] for t in T)); o = []
        for i, t in enumerate(T): o.append(f'<object id="{i + 2}" type="model" name="{x(t["name"])}" pid="1" pindex="{F.index(t["farbe"])}"><mesh><vertices>' + "".join('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(p) for p in t["v"]) + "</vertices><triangles>" + "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(d) for d in t["f"]) + "</triangles></mesh></object>")
        with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
            z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
            z.writestr("3D/3dmodel.model", '<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="de" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><basematerials id="1">' + "".join(f'<base name="Farbe {i + 1}" displaycolor="{f}FF"/>' for i, f in enumerate(F)) + "</basematerials>" + "".join(o) + "</resources><build>" + "".join(f'<item objectid="{i + 2}"/>' for i in range(len(T))) + "</build></model>")
        return
    s = trimesh.Scene()                                                     # glTF rechnet in Metern, y zeigt nach oben
    for i, t in enumerate(T):
        m = trimesh.Trimesh(t["v"][:, [0, 2, 1]] * [.001, .001, -.001], t["f"], process=False); c = [int(t["farbe"][j:j + 2], 16) for j in (1, 3, 5)]
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[*c, 255], metallicFactor=0.0, roughnessFactor=0.6)); s.add_geometry(m, geom_name=f"{t['name'] or 'Teil'} {i + 1}", node_name=f"{t['name'] or 'Teil'} {i + 1}")
    with open(pfad, "wb") as h: h.write(s.export(file_type="glb"))
def lade(pfad): return lade_stl(pfad) if pfad.lower().endswith(".stl") else lade_3mf(pfad)

def bild_3mf(pfad):
    with zipfile.ZipFile(pfad) as z:
        n = z.namelist()
        for k in ("Metadata/plate_1.png", "Metadata/thumbnail.png", ".thumbnails/thumbnail_middle.png", "Auxiliaries/.thumbnails/thumbnail_middle.png"):
            if k in n and 2000 < z.getinfo(k).file_size < 20_000_000: return z.read(k)

def _richte(f):
    """Dreht einzelne falsch herum liegende Dreiecke. Jede zusammenhängende Fläche behält die Richtung ihrer Mehrheit."""
    n = len(f); E = np.r_[f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]; wer = np.tile(np.arange(n), 3); s = np.sort(E, axis=1); vor = E[:, 0] < E[:, 1]
    _, k, z = np.unique(s, axis=0, return_inverse=True, return_counts=True); k = k.ravel(); o = np.argsort(k, kind="stable"); o = o[z[k[o]] == 2].reshape(-1, 2); nach = [[] for _ in range(n)]
    for a, b, g in zip(wer[o[:, 0]].tolist(), wer[o[:, 1]].tolist(), (vor[o[:, 0]] == vor[o[:, 1]]).tolist()): nach[a].append((b, g)); nach[b].append((a, g))
    dreh = np.full(n, -1, np.int8)
    for a in range(n):
        if dreh[a] >= 0: continue
        dreh[a] = 0; T = [a]
        for x in T:
            for y, g in nach[x]:
                if dreh[y] < 0: dreh[y] = dreh[x] ^ g; T.append(y)
        T = np.array(T)
        if dreh[T].mean() > .5: dreh[T] ^= 1
    f = f.copy(); d = dreh == 1; f[d] = f[d][:, ::-1]; return f

def _loecher(v, f):
    """(Dreiecke, Fläche), die alle offenen Ränder schließen: Randkanten zu Ringen verbinden, jeden Ring mit kleinster Fläche füllen."""
    E = np.r_[f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]; n = len(v); a, z = np.unique(E[:, 0] * n + E[:, 1], return_counts=True); g = a % n * n + a // n; p = np.searchsorted(a, g).clip(0, len(a) - 1)
    rest = z - np.where(a[p] == g, z[p], 0); nach, F, A = {}, [], 0.0
    for k, r in zip(a[rest > 0].tolist(), rest[rest > 0].tolist()): nach.setdefault(k % n, []).extend([k // n] * r)          # Gegenrichtung
    while nach:
        weg = [next(iter(nach))]; wo = {weg[0]: 0}
        while weg:
            x = weg[-1]; L = nach.get(x)
            if not L: return None, 0.0                                       # Rand nicht geschlossen
            y = L.pop()
            if not L: del nach[x]
            if y not in wo: wo[y] = len(weg); weg.append(y); continue
            ring = weg[wo[y]:]
            for q in ring[1:]: del wo[q]
            del weg[wo[y] + 1:]
            if len(ring) > 2:
                t, fl = _fuelle(v, ring); A += fl; F += t
                if t is None or len(ring) > 400: return None, 0.0
            if len(weg) == 1 and weg[0] not in nach: break
    return np.array(F, np.int64).reshape(-1, 3), A

def _fuelle(v, ring):
    n = len(ring)
    if n > 400: return [], 0.0
    P = v[ring]; W = np.zeros((n, n)); K = np.zeros((n, n), int)
    for l in range(2, n):
        for i in range(n - l):
            j = i + l; m = np.arange(i + 1, j); w = W[i, m] + W[m, j] + np.linalg.norm(np.cross(P[m] - P[i], P[j] - P[i]), axis=1) / 2; b = int(w.argmin()); W[i, j] = w[b]; K[i, j] = m[b]
    out, st = [], [(0, n - 1)]
    while st:
        i, j = st.pop()
        if j - i > 1: k = int(K[i, j]); out.append([ring[i], ring[k], ring[j]]); st += [(i, k), (k, j)]
    return out, float(W[0, n - 1])

def manifold(v, f, name="Teil"):
    """Netz -> Manifold. Risse und kleine Löcher werden geschlossen, falsch gedrehte Dreiecke gewendet; bei großen Löchern klare Meldung."""
    import manifold3d as m3
    def bau(v, f):
        me = m3.Mesh64(vert_properties=np.array(v, np.float64, order="C"), tri_verts=np.array(f, np.uint64, order="C")); me.merge(); return m3.Manifold(me)
    gut = lambda m: m.status() == m3.Error.NoError and not m.is_empty()
    m = bau(v, f)
    for genau in (5, 3, 2):                                                  # Punkte immer gröber verschweißen
        if gut(m): break
        _, wo, i = np.unique(np.round(v, genau), axis=0, return_index=True, return_inverse=True); V = v[wo]; g = i.ravel()[f].astype(np.int64); g = g[(g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])]
        if not len(g): continue
        g = g[np.unique(np.sort(g, axis=1), axis=0, return_index=True)[1]]; ganz = np.linalg.norm(np.cross(V[g[:, 1]] - V[g[:, 0]], V[g[:, 2]] - V[g[:, 0]]), axis=1).sum() / 2
        for h in (g, _richte(g)):
            zu, fl = _loecher(V, h)
            if zu is None or fl > .02 * ganz: continue                       # mehr als 2 % der Oberfläche fehlt: nicht raten
            m = bau(V, np.r_[h, zu])
            if gut(m): break
    if not gut(m): raise ValueError(f"„{name}“ hat Löcher im Netz und lässt sich nicht bearbeiten, nur ansehen. In Bambu Studio „Modell reparieren“ hilft oft")
    if m.volume() < 0: me = m.to_mesh64(); m = bau(me.vert_properties[:, :3], me.tri_verts[:, ::-1])
    D = m.decompose()                                                       # überlappende Hüllen sind ein Stück, wie beim Slicen
    if 1 < len(D) <= 300 and all(d.volume() > 0 for d in D):
        u = m3.Manifold.batch_boolean(D, m3.OpType.Add)
        if gut(u) and len(u.decompose()) < len(D): m = u
    return m

def anordnen(teile, breite, luecke=10):
    """Verschiebung (x, y) je Teil für den Import: Platten rücken zusammen, alles liegt um den Nullpunkt. Teile einer Platte behalten ihre Lage zueinander."""
    G = {}
    for i, t in enumerate(teile): G.setdefault(t.get("platte"), []).append(i)
    K, x, y, zeile = [], 0.0, 0.0, 0.0
    for L in G.values():
        a = np.vstack([teile[i]["v"] for i in L])[:, :2]; lo, m = a.min(0), np.ptp(a, axis=0)
        if x and x + m[0] > breite: x, y, zeile = 0.0, y + zeile + luecke, 0.0
        K.append((L, lo, x, y, m)); x += m[0] + luecke; zeile = max(zeile, m[1])
    mx = max(k[2] + k[4][0] for k in K) / 2; my = max(k[3] + k[4][1] for k in K) / 2; r = [None] * len(teile)
    for L, lo, x, y, _ in K:
        for i in L: r[i] = [round(float(x - lo[0] - mx), 3), round(float(y - lo[1] - my), 3)]
    return r
