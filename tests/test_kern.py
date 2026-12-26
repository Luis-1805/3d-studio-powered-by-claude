"""Prüft den Kern gegen von Hand gerechnete Sollwerte. Aufruf: python tests/test_kern.py"""
import json, math, os, sys, tempfile, time
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..")); sys.path.append(os.path.join(H, "..", "_pakete")); import kern as k
from modell import *; import numpy as np
def S(id, typ, **p): return {"id": id, "typ": typ, "name": id, "aktiv": True, "p": p}
def B(*s, params=()): return k.a_bauen({"doc": {"name": "t", "params": [{"name": a, "wert": str(b)} for a, b in params], "schritte": list(s)}, "ordner": k.ORD})
k.ORD = tempfile.mkdtemp(); ok = 0; schlecht = []
def soll(name, ist, wert, tol=1e-2):
    global ok
    if abs(ist - wert) <= tol: ok += 1
    else: schlecht.append(f"{name}: {ist} statt {wert}")
def vol(name, r, wert, n=0, tol=0.5):
    if r["fehler"]: schlecht.append(f"{name}: {r['fehler']}"); return
    soll(name, r["koerper"][n]["volumen"], wert, tol)
Q = S("q", "quader", b="40", t="30", h="20"); pi = math.pi
def unten(p): return [{"rel": p}]
vol("Quader", B(Q), 24000); vol("Formel", B(S("q", "quader", b="B/2", t="max(B,3)", h="2,5"), params=[("B", 10)]), 125)
vol("Zylinder", B(S("q", "zylinder", d="10", h="10")), pi * 250); vol("Rohr", B(S("q", "rohr", d="10", di="8", h="10")), pi * 90)
vol("Kegel", B(S("q", "kegel", d="10", d2="0", h="12")), pi * 100); vol("Kugel", B(S("q", "kugel", d="10")), pi * 1000 / 6); vol("Ring", B(S("q", "torus", d="20", ds="4")), 2 * pi**2 * 40)
vol("Prisma", B(S("q", "prisma", n="6", sw="10", h="2")), 173.2); vol("Keil", B(S("q", "keil", b="10", t="20", h="6")), 600)
r = B(S("q", "keil", b="10", t="20", h="6"))["koerper"][0]["rahmen"]; soll("Keil Lage", r[0], -5); soll("Keil Lage", r[1], -10)
vol("Minus", B(Q, S("z", "zylinder", d="10", h="30", op="minus", ziel="q", z="-1")), 24000 - pi * 500); vol("Schnittmenge", B(Q, S("z", "quader", b="10", t="10", h="10", op="schnitt", ziel="q")), 1000)
vol("Loch", B(Q, S("l", "loch", ziel="q", d="5", z="20", nx="2", ax="20")), 24000 - 2 * pi * 6.25 * 20)
vol("Sackloch", B(Q, S("l", "loch", ziel="q", d="5", z="20", tiefe="8")), 24000 - pi * 6.25 * 8)
vol("Loch seitlich", B(Q, S("l", "loch", ziel="q", d="5", y="-15", z="10", rx="90")), 24000 - pi * 6.25 * 30)
vol("Senkkopf", B(Q, S("l", "loch", ziel="q", art="senk", d="4", dk="8", z="20")), 24000 - (pi * 4 * 18 + pi * 2 / 3 * (16 + 8 + 4)))
vol("Rundung 4 Kanten", B(Q, S("f", "rundung", ziel="q", wahl="senkrecht", r="5")), 24000 - (4 - pi) * 25 * 20)
vol("Fase gewählte Kante", B(Q, S("f", "fase", ziel="q", wahl="punkte", punkte=unten([0.5, 0, 1]), r="2")), 24000 - 2 * 40)
vol("Aushöhlen oben", B(Q, S("a", "aushoehlen", ziel="q", w="2")), 24000 - 36 * 26 * 18); vol("Aushöhlen vorne", B(Q, S("a", "aushoehlen", ziel="q", w="2", punkte=[{"rel": [.5, 0, .5], "n": [0, -1, 0]}])), 24000 - 36 * 28 * 16)
vol("Aushöhlen zu", B(Q, S("a", "aushoehlen", ziel="q", w="2", zu=True)), 24000 - 36 * 26 * 16)
for a in (5, -5): vol(f"Ziehen {a}", B(Q, S("a", "ziehen", ziel="q", a=str(a), punkte=[{"rel": [1, .5, .5], "n": [1, 0, 0]}])), 24000 + a * 600)
vol("Muster Körper", B(Q, S("m", "muster", ziel="q", nx="3", ax="50")), 72000); r = B(Q, S("m", "muster", ziel="q", nx="3", ax="50", einzeln=True)); soll("Muster einzeln", len(r["koerper"]), 3)
Z = S("z", "zylinder", d="4", h="30", op="minus", ziel="q", x="-15", z="-1")
vol("Muster Schritt", B(Q, Z, S("m", "muster", quelle="z", nx="3", ax="15")), 24000 - 3 * pi * 80); vol("Kreismuster", B(Q, S("z", "zylinder", d="4", h="30", op="minus", ziel="q", x="10", z="-1"), S("m", "kreismuster", quelle="z", n="6", achse="z")), 24000 - 6 * pi * 80)
vol("Spiegeln Schritt", B(Q, Z, S("m", "spiegeln", quelle="z", ebene="YZ", o="0")), 24000 - 2 * pi * 80); r = B(Q, S("m", "spiegeln", ziel="q", ebene="YZ", o="20")); vol("Spiegeln Körper", r, 48000); soll("Spiegel x", r["koerper"][0]["rahmen"][3], 60)
r = B(Q, S("v", "verschieben", ziel="q", x="5", rz="90", s="2")); vol("Verschieben", r, 192000); soll("Verschieben Rahmen", r["koerper"][0]["rahmen"][0], 5 - 30)
r = B(Q, S("s", "schneiden", ziel="q", ebene="XY", o="5")); vol("Schneiden oben", r, 18000); vol("Schneiden unten", r, 6000, 1)
vol("Verbinden mit Spiel", B(Q, S("w", "quader", b="10", t="10", h="40", op="neu", z="-10"), S("v", "verbinden", ziel="q", werkzeug="w", op="minus", spiel="0.5")), 24000 - 121 * 20, tol=5)
r = B(Q, S("a", "auflegen", ziel="q", n=[1, 0, 0], punkte=[{"rel": [1, .5, .5], "n": [1, 0, 0]}])); soll("Auflegen Höhe", r["koerper"][0]["rahmen"][5], 40); soll("Auflegen z0", r["koerper"][0]["rahmen"][2], 0)
FO = [{"typ": "rechteck", "x": "0", "y": "0", "b": "20", "h": "10", "r": "2"}, {"typ": "kreis", "x": "5", "y": "0", "d": "4", "aus": True}]
vol("Skizze", B(S("s", "skizze", formen=FO, h="3")), 3 * (200 - (4 - pi) * 4 - pi * 4)); vol("Skizze beidseitig", B(S("s", "skizze", formen=FO, h="3", beidseitig=True)), 3 * (200 - (4 - pi) * 4 - pi * 4))
vol("Vieleck rund", B(S("s", "skizze", h="1", formen=[{"typ": "vieleck", "punkte": [["0", "0", "3"], ["0", "10", "0"], ["10", "10", "0"], ["10", "0", "3"]]}])), 100 - 2 * 9 * (1 - pi / 4), tol=0.05)
vol("Drehteil", B(S("s", "skizze", art="drehen", winkel="360", formen=[{"typ": "rechteck", "x": "10", "y": "5", "b": "4", "h": "10"}])), 2 * pi * 10 * 40)
r = B(S("s", "skizze", formen=[{"typ": "rechteck", "x": "10", "y": "0", "b": "20", "h": "2"}], h="5", rx="90")); soll("Skizze vorne: Richtung -y", r["koerper"][0]["rahmen"][1], -5)
vol("Pfad", B(S("p", "pfad", punkte=[["0"] * 3, ["0", "0", "40"], ["30", "0", "40"]], r="10", d="6", wand="1")), pi * 5 * (30 + 20 + 5 * pi), tol=1); vol("Übergang", B(S("p", "uebergang", f1="kreis", b1="20", t1="0", f2="kreis", b2="10", t2="0", h="12")), pi * 12 / 3 * (100 + 50 + 25), tol=1)
vol("Code", B(S("c", "code", code="teil = box(0,0,0,B,2,3)"), params=[("B", 7)]), 42); soll("Text", B(S("t", "text", text="Größe", g="10", h="1"))["koerper"][0]["volumen"] > 20, 1)
vol("Tasche in Fläche", B(Q, S("z", "quader", b="10", t="10", h="3", op="minus", ziel="q", z="20", tief=True)), 24000 - 100 * 2.99)
# Lage: Reihenfolge der Winkel gleich für exakte Körper und Netze (three.js Euler XYZ)
M = k.matrix((1, 2, 3), (20, 30, 40)); e = k.setze(k.norm(k.box(0, 0, 0, 5, 7, 9)), (1, 2, 3), (20, 30, 40)); n = k.setze(k.mf(k.box(0, 0, 0, 5, 7, 9)), (1, 2, 3), (20, 30, 40)); P = (M @ np.array([5, 7, 9, 1]))
soll("Drehung exakt", min(np.linalg.norm(np.array(tuple(v)) - P) for v in e.vertices()), 0); soll("Drehung Netz", k.schnitt(k.mf(e), n), 315, 0.1)
# Netze, Import, Export-Rundreise
k.a_export({"doc": {"name": "Q", "params": [], "schritte": [Q]}, "ordner": k.ORD, "ziel": k.ORD, "koerper": [{"id": "q", "lage": "auto"}], "step": True, "mf3": True})
for d in ("q.stl", "q.step"): vol("Import " + d, B(S("i", "import", datei=d, s="2")), 192000)
r = B(S("i", "import", datei="q.stl")); h = r["koerper"][0]["rahmen"][5]; soll("Beste Lage: große Fläche unten", h, 20)
vol("Netz bearbeiten", B(S("i", "import", datei="q.stl"), S("l", "loch", ziel="i", d="5", z="20")), 24000 - pi * 6.25 * 20, tol=5)
# Fehler brechen nicht alles ab, spätere Schritte laufen weiter
r = B(Q, S("f", "rundung", ziel="q", wahl="alle", r="50"), S("l", "loch", ziel="q", d="5", z="20")); soll("Fehler gemeldet", "f" in r["fehler"] and "l" not in r["fehler"], 1); print("Meldung:", r["fehler"].get("f"))
r = B(S("q", "quader", b="Foo", t="1", h="1")); soll("Unbekannter Parameter", "Foo" in r["fehler"].get("q", ""), 1)
for x in ("__import__('os')", "().__class__", "9**9**9"):
    try: k.formel(x, {}); schlecht.append("Formel erlaubt: " + x)
    except ValueError: ok += 1
# Vorlagen, auch mit geänderten Maßen
for v in json.load(open(os.path.join(H, "..", "web", "vorlagen.json"), encoding="utf-8")):
    for f in (1, 1.3):
        d = json.loads(json.dumps(v)); d["params"][0]["wert"] = str(float(d["params"][0]["wert"]) * f); t = time.time(); r = k.a_bauen({"doc": d, "ordner": k.ORD})
        if r["fehler"] or r["paramfehler"]: schlecht.append(f"Vorlage {v['name']} x{f}: {r['fehler']}")
        else: ok += 1
        soll(f"{v['name']}: ein Stück je Körper", all(q["stuecke"] == 1 for q in r["koerper"] if q["name"] != "Schrift"), 1)
        print(f"{v['name']} x{f}: {[(q['name'], q['volumen'], q['art']) for q in r['koerper']]} {time.time() - t:.2f}s")
    ganz = sum(q["volumen"] for q in k.a_bauen({"doc": v, "ordner": k.ORD})["koerper"])
    for s in v["schritte"]:                                        # jedes Loch muss wirklich Material wegnehmen
        if s["typ"] == "loch":
            d = json.loads(json.dumps(v)); d["schritte"] = [x for x in d["schritte"] if x["id"] != s["id"]]; z = {q["name"]: float(q["wert"]) for q in v["params"]}; n = max(1, int(s["p"].get("nx", 1))) * max(1, int(s["p"].get("ny", 1)))
            weg = sum(q["volumen"] for q in k.a_bauen({"doc": d, "ordner": k.ORD})["koerper"]) - ganz; mind = n * pi / 4 * z[s["p"]["d"]] ** 2 * z.get("S", 5) * .98
            if weg > mind: ok += 1
            else: schlecht.append(f"{v['name']}: „{s['name']}“ nimmt nur {weg:.0f} statt mindestens {mind:.0f} mm³ weg")
    pr = k.a_pruefen({"doc": v}); print("   ", [(q["name"], q["wand"], q["lagen"][0]["text"]) for q in pr["koerper"]], [(p["kollision"], p["spalt"]) for p in pr["paare"]])
import netzdatei as nd, manifold3d as m3
_m = m3.Manifold.sphere(10, 64).to_mesh(); _v, _f = np.array(_m.vert_properties[:, :3], float), np.array(_m.tri_verts, int); _w = m3.Manifold.sphere(10, 64).volume()
soll("Netz mit Rissen", nd.manifold(_v, np.delete(_f, [5, 6, 7, 100, 300], 0)).volume(), _w, 1); _g = _f.copy(); _g[::50] = _g[::50][:, ::-1]; soll("Netz mit gedrehten Dreiecken", nd.manifold(_v, _g).volume(), _w, 1); soll("Netz von innen", nd.manifold(_v, _f[:, ::-1]).volume(), _w, 1)
try: nd.manifold(_v, _f[_v[_f][:, :, 2].min(1) < 5]); schlecht.append("Großes Loch hätte abgelehnt werden müssen")
except ValueError: ok += 1
_a, _b = m3.Manifold.cube([10, 10, 10]), m3.Manifold.cube([10, 10, 10]).translate([8, 0, 0]); _x, _y = _a.to_mesh(), _b.to_mesh()
_m = nd.manifold(np.r_[_x.vert_properties[:, :3], _y.vert_properties[:, :3]].astype(float), np.r_[_x.tri_verts, _y.tri_verts + 8].astype(int)); soll("Überlappende Hüllen sind ein Stück", len(_m.decompose()), 1); soll("und ihr Volumen", _m.volume(), 1800)
_t = [{"platte": 0, "v": np.array([[100., 100, 0], [120, 140, 5]])}, {"platte": 1, "v": np.array([[400., 100, 0], [420, 140, 5]])}]; _o = nd.anordnen(_t, 256); soll("Platten rücken zusammen", max(abs(t["v"][:, 0] + o[0]).max() for t, o in zip(_t, _o)), 25)
# Sperrfläche vorne links (P1, X1) bleibt frei
import json as _j
_e = lambda g, sp: k.a_export({"doc": {"name": "S", "params": [], "schritte": [S("s", "quader", b=str(g), t=str(g), h="2")]}, "ordner": k.ORD, "ziel": k.ORD, "koerper": [{"id": "s", "lage": "x+y+z"}], "mf3": True, "bett": [256, 256, 250], "gesperrt": sp}) and _j.load(open(os.path.join(k.ORD, "spec.json"), encoding="utf-8"))["platten"][0]["objekte"][0]["pos"]
soll("Ohne Sperrfläche mittig", _e(220, [0, 0]) == [128, 128], 1); soll("Sperrfläche frei", _e(220, [18, 28])[1] - 110 >= 29, 1); soll("Kleines Teil bleibt mittig", _e(100, [18, 28]) == [128, 128], 1)
print(ok, "Prüfungen ok"); print("\n".join("FEHLER " + s for s in schlecht)); sys.exit(bool(schlecht))
