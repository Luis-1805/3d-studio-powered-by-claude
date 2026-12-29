"""CAD-Kern von 3D Studio: rechnet ein Projekt (Parameter + Bauschritte) in Körper um.
Nutzt die CAD-Werkzeuge (orte.py) (modell.py, pruef.py). Läuft als eigener Prozess, siehe dienst.py.

Projekt: {"name", "params": [{"name", "wert"}], "schritte": [{"id", "typ", "name", "aktiv", "p": {...}}]}
Zahlen in "p" sind Text und dürfen Formeln mit Parametern sein ("B/2 - W").
"""
import ast, base64, copy, hashlib, json, math, operator, os, re, sys, traceback
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import orte; sys.path.insert(0, orte.WERKZEUG)
import modell as md
from modell import *
import netzdatei

# ---------- Formeln ----------
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow,
       ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}
grad = math.radians
FN = {"min": min, "max": max, "abs": abs, "sqrt": math.sqrt, "wurzel": math.sqrt, "round": round, "runden": round, "floor": math.floor, "ceil": math.ceil,
      "sin": lambda x: math.sin(grad(x)), "cos": lambda x: math.cos(grad(x)), "tan": lambda x: math.tan(grad(x))}

def formel(text, werte):
    if isinstance(text, (int, float)): return float(text)
    s = str(text).strip()
    if s == "": raise ValueError("Ein Zahlenfeld ist leer")
    if "(" not in s: s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    def r(n):
        if isinstance(n, ast.Expression): return r(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float): return n.value
        if isinstance(n, ast.Name):
            if n.id in werte: return werte[n.id]
            if n.id == "pi": return math.pi
            raise ValueError(f"Parameter „{n.id}“ gibt es nicht")
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            a, b = r(n.left), r(n.right)
            if isinstance(n.op, ast.Pow) and (abs(a) > 1e6 or abs(b) > 20): raise ValueError("Potenz zu groß")
            return OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS: return OPS[type(n.op)](r(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FN and not n.keywords: return FN[n.func.id](*[r(a) for a in n.args])
        raise ValueError(f"Formel „{text}“ verstehe ich nicht")
    try: w = float(r(ast.parse(s, mode="eval")))
    except SyntaxError: raise ValueError(f"Formel „{text}“ verstehe ich nicht")
    except ZeroDivisionError: raise ValueError(f"Formel „{text}“ teilt durch null")
    if not math.isfinite(w): raise ValueError(f"Formel „{text}“ ergibt keine Zahl")
    return w

def parameter(liste):
    werte, fehler = {}, {}
    for q in liste:
        try:
            if not str(q["name"]).isidentifier(): raise ValueError("Name nur aus Buchstaben, Ziffern und _")
            if q["name"] in werte: raise ValueError("Name doppelt vergeben")
            werte[q["name"]] = formel(q["wert"], werte)
        except Exception as e: fehler[q["name"]] = str(e)
    return werte, fehler

# ---------- Körper: exakt (build123d) oder Netz (Manifold) ----------
netzk = lambda s: isinstance(s, m3.Manifold)

def norm(s):
    if netzk(s):
        if s.is_empty(): raise ValueError("Es bleibt kein Material übrig")
        return s
    if s is None: raise ValueError("Es bleibt kein Material übrig")
    sol = [x for t in s for x in t.solids()] if isinstance(s, (list, tuple)) else list(s.solids())
    if not sol: raise ValueError("Es bleibt kein Material übrig")
    return Part(Compound(sol).wrapped)

def verkn(a, b, op):
    if netzk(a) or netzk(b):
        a, b = mf(a), mf(b); return norm(a + b if op == "plus" else a - b if op == "minus" else a ^ b)
    return norm(a + b if op == "plus" else a - b if op == "minus" else a & b)

def matrix(pos, rot):
    a, b, c = map(grad, rot)
    X = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Y = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return np.c_[X @ Y @ Z, pos]

def tiefer(s, p):
    """Schneidkörper von der angeklickten Fläche ins Material hinein statt heraus."""
    return setze(s, (0, 0, 0.01 - rahmen(s)[5])) if p.get("tief") and p.get("op") in ("minus", "schnitt") else s

def setze(s, pos, rot=(0, 0, 0)):
    if netzk(s): return s.transform(matrix(pos, rot))
    return norm(Pos(*pos) * Rot(*rot) * s)

def rahmen(s):
    b = s.bounding_box()
    return np.array(b, float) if netzk(s) else np.array([*tuple(b.min), *tuple(b.max)], float)

def relativ(c, r): return (np.array(tuple(c)) - r[:3]) / np.maximum(r[3:] - r[:3], 1e-6)

EBENE = {"XY": Plane.XY, "XZ": Plane.XZ, "YZ": Plane.YZ}
NORMALE = {"XY": (0, 0, 1), "XZ": (0, 1, 0), "YZ": (1, 0, 0)}

def spiegel(s, ebene, o):
    n = np.array(NORMALE[ebene], float)
    if netzk(s): return s.mirror(tuple(n)).translate(tuple(2 * o * n))
    return norm(Pos(*(2 * o * n)) * mirror(s, about=EBENE[ebene]))

def halbiere(s, ebene, o):
    n = np.array(NORMALE[ebene], float)
    if netzk(s): return s.trim_by_plane(tuple(n), o), s.trim_by_plane(tuple(-n), -o)
    pl = Plane(origin=tuple(n * o), z_dir=tuple(n))
    def h(k):
        try: return norm(split(s, bisect_by=pl, keep=k))
        except ValueError: return None
    return h(Keep.TOP), h(Keep.BOTTOM)

# ---------- 2D-Skizze ----------
def ecken(punkte):
    """Vieleck mit Eckradien: [(x, y, r)] -> Fläche."""
    n = len(punkte)
    if n < 3: raise ValueError("Ein Vieleck braucht mindestens 3 Punkte")
    P = [np.array(p[:2], float) for p in punkte]; k = []; ein, aus, mitte = [], [], []
    for i in range(n):
        a, b, c, r = P[i - 1], P[i], P[(i + 1) % n], punkte[i][2]
        u, v = a - b, c - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 1e-6 or lv < 1e-6: raise ValueError("Zwei Punkte des Vielecks liegen aufeinander")
        u, v = u / lu, v / lv; w = math.acos(max(-1, min(1, float(u @ v))))
        if r <= 0 or w > math.pi - 1e-3 or w < 1e-3: ein.append(b); aus.append(b); mitte.append(None); continue
        d = r / math.tan(w / 2)
        if d > min(lu, lv) + 1e-9: raise ValueError(f"Eckradius {r:g} ist zu groß für die Ecke")
        m = (u + v) / np.linalg.norm(u + v); z = b + m * r / math.sin(w / 2)
        ein.append(b + u * d); aus.append(b + v * d); mitte.append(z - m * r)
    for i in range(n):
        if mitte[i] is not None: k.append(ThreePointArc(tuple(ein[i]), tuple(mitte[i]), tuple(aus[i])))
        if np.linalg.norm(ein[(i + 1) % n] - aus[i]) > 1e-6: k.append(Line(tuple(aus[i]), tuple(ein[(i + 1) % n])))
    f = make_face(k).face()
    return Sketch() + (f if tuple(f.normal_at())[2] > 0 else -f)

def flaeche(formen, z):
    if not formen: raise ValueError("Die Skizze ist leer")
    plus, minus = [], []
    for f in formen:
        t = f["typ"]
        if t == "rechteck":
            b, h, r = z(f["b"]), z(f["h"]), z(f.get("r", 0)); mass(b, h)
            if r > 0 and 2 * r >= min(b, h): r = min(b, h) / 2 - 1e-3
            s = RectangleRounded(b, h, r) if r > 0 else Rectangle(b, h)
        elif t == "kreis": mass(z(f["d"])); s = Circle(z(f["d"]) / 2)
        elif t == "langloch":
            l, b = z(f["l"]), z(f["b"]); mass(l, b); s = SlotOverall(l, b) if l > b + 1e-6 else Circle(b / 2)
        elif t == "neck": mass(z(f["sw"])); s = RegularPolygon(z(f["sw"]) / 2, max(3, int(z(f["n"]))), major_radius=False)
        elif t == "vieleck": s = ecken([[z(q) for q in p] for p in f["punkte"]])
        else: raise ValueError(f"Unbekannte Form {t}")
        if t != "vieleck": s = Pos(z(f["x"]), z(f["y"])) * Rot(0, 0, z(f.get("w", 0))) * s
        (minus if f.get("aus") else plus).append(s)
    if not plus: raise ValueError("Die Skizze hat nur Ausschnitte, kein Material")
    g = Sketch() + plus
    return g - minus if minus else g

def mass(*w):
    if any(x <= 0 for x in w): raise ValueError("Maße müssen größer als 0 sein")

# ---------- Bauschritte, die einen Körper erzeugen (lokal, ohne Lage) ----------
def b_quader(p, z):
    b, t, h, r = z(p["b"]), z(p["t"]), z(p["h"]), z(p.get("r", 0)); mass(b, t, h)
    if r > 0 and 2 * r >= min(b, t): raise ValueError(f"Eckradius muss kleiner als {min(b, t) / 2:g} sein")
    return extrude(RectangleRounded(b, t, r), h) if r > 0 else Box(b, t, h, align=UNTEN)
def b_zylinder(p, z): mass(z(p["d"]), z(p["h"])); return Cylinder(z(p["d"]) / 2, z(p["h"]), align=UNTEN)
def b_rohr(p, z):
    a, i, h = z(p["d"]), z(p["di"]), z(p["h"]); mass(a, i, h)
    if i >= a: raise ValueError("Innen-Ø muss kleiner als Außen-Ø sein")
    return Cylinder(a / 2, h, align=UNTEN) - Pos(0, 0, -1) * Cylinder(i / 2, h + 2, align=UNTEN)
def b_kegel(p, z):
    a, b, h = z(p["d"]), z(p["d2"]), z(p["h"]); mass(max(a, b), h)
    if min(a, b) < 0: raise ValueError("Durchmesser dürfen nicht negativ sein")
    return Cylinder(a / 2, h, align=UNTEN) if abs(a - b) < 1e-6 else Cone(a / 2, b / 2, h, align=UNTEN)
def b_kugel(p, z): mass(z(p["d"])); return Sphere(z(p["d"]) / 2)
def b_torus(p, z):
    d, s = z(p["d"]), z(p["ds"]); mass(d, s)
    if s >= d: raise ValueError("Der Ringquerschnitt ist zu dick für den Durchmesser")
    return Torus(d / 2, s / 2)
def b_prisma(p, z): mass(z(p["sw"]), z(p["h"])); return extrude(RegularPolygon(z(p["sw"]) / 2, max(3, int(z(p["n"]))), major_radius=False), z(p["h"]))
def b_keil(p, z):
    b, t, h = z(p["b"]), z(p["t"]), z(p["h"]); mass(b, t, h)
    return Pos(b / 2, 0, 0) * extrude(Plane.YZ * Polygon((-t / 2, 0), (t / 2, 0), (t / 2, h), align=None), -b)
def b_text(p, z):
    if not str(p["text"]).strip(): raise ValueError("Der Text ist leer")
    mass(z(p["g"]), z(p["h"]))
    return extrude(Text(p["text"], z(p["g"]), font=p.get("schrift") or "Arial", font_style=FontStyle.BOLD if p.get("fett") else FontStyle.REGULAR), z(p["h"]))
def b_gewinde(p, z):
    d, s, l = z(p["d"]), z(p["s"]), z(p["l"]); mass(d, s, l)
    if p.get("innen"): return gewinde(d + 2 * z(p.get("spiel", 0)), s, l + 2 * s, tiefe=0.3 * s, fasen=False).translate([0, 0, -s])
    return gewinde(d, s, l)
def b_skizze(p, z):
    f = flaeche(p["formen"], z)
    if p.get("art") == "drehen":
        w = z(p.get("winkel", 360)); r = f.bounding_box()
        if r.min.X < -1e-6: raise ValueError("Zum Drehen muss die Skizze ganz rechts der senkrechten Achse liegen (x ≥ 0)")
        return revolve(Plane.XZ * f, Axis.Z, min(w, 360))
    h = z(p["h"])
    if abs(h) < 1e-6: raise ValueError("Die Höhe darf nicht 0 sein")
    return extrude(f, h / 2 if p.get("beidseitig") else h, both=bool(p.get("beidseitig")), taper=z(p.get("schraege", 0)))
def b_pfad(p, z):
    pk = [tuple(z(q) for q in k) for k in p["punkte"]]; r = z(p.get("r", 0))
    if len(pk) < 2: raise ValueError("Der Pfad braucht mindestens 2 Punkte")
    bahn = FilletPolyline(*pk, radius=r) if r > 0 and len(pk) > 2 else Polyline(*pk) if len(pk) > 2 else Line(*pk)
    w = z(p.get("wand", 0))
    if p.get("profil") == "rechteck":
        b, h = z(p["b"]), z(p["h"]); mass(b, h); f = Rectangle(b, h)
        if w > 0: f -= Rectangle(b - 2 * w, h - 2 * w)
    else:
        d = z(p["d"]); mass(d); f = Circle(d / 2)
        if w > 0: f -= Circle(d / 2 - w)
    return sweep(f, path=bahn, transition=Transition.ROUND if r <= 0 else Transition.TRANSFORMED)
def b_uebergang(p, z):
    def f(i):
        b, t = z(p["b" + i]), z(p["t" + i])
        if p["f" + i] == "kreis": mass(b); return Circle(b / 2)
        mass(b, t); r = z(p.get("r" + i, 0)); return RectangleRounded(b, t, r) if r > 0 else Rectangle(b, t)
    mass(z(p["h"])); return loft([f("1"), Pos(z(p.get("vx", 0)), z(p.get("vy", 0)), z(p["h"])) * f("2")])
GELESEN = [None, None]
def lade_netz(pfad):
    """Zuletzt gelesene Datei behalten: Bearbeitungen holen viele Teile aus derselben 3MF."""
    st = os.stat(pfad); k = (pfad, st.st_mtime_ns, st.st_size)
    if GELESEN[0] != k: GELESEN[:] = [None, None]; GELESEN[:] = [k, netzdatei.lade(pfad)]
    return GELESEN[1]
def b_import(p, z):
    pfad = p["datei"]
    if not os.path.isabs(pfad): pfad = os.path.join(p["_ordner"], pfad)
    if not os.path.exists(pfad): raise ValueError(f"Datei fehlt: {os.path.basename(pfad)}")
    s = z(p.get("s", 1)); mass(s)
    if pfad.lower().endswith((".step", ".stp")):
        t = norm(import_step(pfad)); return mittig(norm(scale(t, s)) if s != 1 else t, p)
    teile = lade_netz(pfad)
    if p.get("teil") not in (None, "") or p.get("tn") and len(teile) > 1:       # tn: Name des Teils, damit es nach dem Neubauen wiedergefunden wird
        n = int(p.get("teil") or 0); g = [k for k, t in enumerate(teile) if t["name"] == p["tn"]] if p.get("tn") else list(range(len(teile)))
        if not g or n >= len(teile) and len(g) != 1: raise ValueError(f"Das Teil „{p.get('tn') or n + 1}“ gibt es in {os.path.basename(pfad)} nicht mehr")
        teile = [teile[n if n in g else g[0]]]
    out = [netzdatei.manifold(t["v"], t["f"], t["name"]) for t in teile]
    m = out[0] if len(out) == 1 else m3.Manifold.batch_boolean(out, m3.OpType.Add)
    return mittig(m.scale([s] * 3) if s != 1 else m, p)
def mittig(s, p):
    """mitte: Teil mittig auf z = 0 stellen, damit seine Lage auf der Druckplatte keine Rolle spielt."""
    if not p.get("mitte"): return s
    r = rahmen(s); return setze(s, (-(r[0] + r[3]) / 2, -(r[1] + r[4]) / 2, -r[2]))
def b_code(p, z):
    ns = {k: v for k, v in vars(md).items() if not k.startswith("__")}; ns.update(z.werte)
    exec(compile(p["code"], "Code-Schritt", "exec"), ns)
    if ns.get("teil") is None: raise ValueError("Der Code muss am Ende die Variable „teil“ setzen")
    return ns["teil"]

def bohrer(p, z, laenge):
    d, t = z(p["d"]), z(p.get("tiefe", 0)); mass(d); t = t if t > 0 else laenge; art = p.get("art", "glatt")
    w = Pos(0, 0, -t) * Cylinder(d / 2, t + 0.1, align=UNTEN)
    if art == "senk":
        k = z(p["dk"])
        if k <= d: raise ValueError("Kopf-Ø muss größer als das Loch sein")
        w = w + Pos(0, 0, -(k - d) / 2) * Cone(d / 2, k / 2, (k - d) / 2, align=UNTEN) + Cylinder(k / 2, 0.1, align=UNTEN)
    if art in ("zylinder", "mutter"):
        k, tk = z(p["dk"]), z(p["tk"]); mass(k, tk)
        kopf = Cylinder(k / 2, tk + 0.1, align=UNTEN) if art == "zylinder" else extrude(RegularPolygon(k / 2, 6, major_radius=False), tk + 0.1)
        w = w + Pos(0, 0, -tk) * kopf
    nx, ny = max(1, int(z(p.get("nx", 1)))), max(1, int(z(p.get("ny", 1))))
    if nx * ny > 400: raise ValueError("Höchstens 400 Löcher je Schritt")
    if nx * ny > 1: return norm([o * w for o in GridLocations(z(p.get("ax", 10)), z(p.get("ay", 10)), nx, ny)])
    return norm(w)

ERZEUGER = {k[2:]: v for k, v in list(globals().items()) if k.startswith("b_")}

# ---------- Auswahl per Lage (bleibt gültig, wenn sich Maße ändern) ----------
WEIT = [5.]                                                                # so weit darf eine gewählte Kante oder Fläche gewandert sein (Anteil der Körpergröße)
def waehle(menge, punkte, r, was):
    menge = list(menge); C = np.array([relativ(k.center(), r) for k in menge]); idx = []
    if not punkte: raise ValueError(f"Keine {was} gewählt")
    for q in punkte:
        if "m" in q:
            m = np.array(q["m"], float); e = [float(np.linalg.norm(np.array(tuple(k.center())) - m)) for k in menge]
            if min(e) > 1: raise ValueError(f"Bei {q['m']} liegen keine {was}, die nächste Mitte ist {[round(float(x), 2) for x in tuple(menge[int(np.argmin(e))].center())]}")
            q["rel"] = [round(float(x), 5) for x in relativ(q.pop("m"), r)]
        d = np.linalg.norm(C - np.array(q["rel"]), axis=1)
        if "n" in q: d = d + np.array([0 if np.dot(tuple(k.normal_at()), q["n"]) > 0.9 else 10 for k in menge])
        if "l" in q: d = d + 0.05 * np.array([abs(k.length - q["l"]) / max(k.length, q["l"]) for k in menge])
        i = int(np.argmin(d))
        if d[i] >= WEIT[0] and WEIT[0] < 1: raise ValueError(f"Die Form hat sich geändert, eine der gewählten {was} gibt es nicht mehr. Bitte neu auswählen oder den Schritt löschen")
        if d[i] < WEIT[0] and i not in idx: idx.append(i)
    if not idx: raise ValueError(f"Die gewählten {was} gibt es nicht mehr")
    return [menge[i] for i in idx]

def exakt(s, was):
    if netzk(s): raise ValueError(f"{was} geht nur an exakten Körpern. Dieser Körper ist ein Netz (aus STL/3MF oder mit Gewinde)")
    return s

def kanten(s, p, r):
    w = p.get("wahl", "punkte")
    if w == "punkte": return waehle(s.edges(), p.get("punkte", []), r, "Kanten")
    if w == "alle": return s.edges()
    if w == "senkrecht": return s.edges().filter_by(Axis.Z)
    return s.edges().group_by(Axis.Z)[-1 if w == "oben" else 0]

# ---------- Rechnen ----------
class Werte:
    def __init__(s, werte): s.werte = werte
    def __call__(s, t): return formel(t, s.werte)

LAGE = lambda p, z: ([z(p.get(k, 0)) for k in ("x", "y", "z")], [z(p.get(k, 0)) for k in ("rx", "ry", "rz")])
_stand, _netz_cache = {}, {}

def schritt(st, zustand, z):
    """Ein Bauschritt: (koerper {id: {form, name, key}}, werkzeuge {schritt: (form, op, ziel)}) -> neuer Zustand."""
    K, W = dict(zustand[0]), dict(zustand[1]); t, p, sid = st["typ"], st["p"], st["id"]
    def ziel(k="ziel"):
        i = p.get(k) or (list(K)[-1] if K else None)
        if i not in K: raise ValueError("Der Zielkörper fehlt. Bitte einen Körper auswählen")
        return i
    def neu(i, form, name): K[i] = {"form": form, "name": name}
    def aendere(i, form): K[i] = {**K[i], "form": norm(form)}; K[i].pop("key", None)
    def anwenden(form, op):
        if op == "neu" or not K:
            if op in ("minus", "schnitt"): raise ValueError("Es gibt noch keinen Körper zum Abziehen")
            neu(sid, form, st["name"]); W[sid] = (form, "neu", sid)
        else: i = ziel(); aendere(i, verkn(K[i]["form"], form, op)); W[sid] = (form, op, i)
    def quelle():
        q = p.get("quelle") or p.get("ziel") or (list(K)[-1] if K else None)
        if q in W and W[q][1] != "neu": return W[q]
        if q in K: return K[q]["form"], None, q
        raise ValueError("Die Vorlage für diesen Schritt fehlt")
    def kopien(formen, form, op, i):
        if op: s = K[i]["form"]; [s := verkn(s, f, op) for f in formen]; aendere(i, s)
        elif p.get("einzeln"):
            for n, f in enumerate(formen, 2): neu(f"{sid}.{n}", f, f"{K[i]['name']} {n}")
        else: s = K[i]["form"]; [s := verkn(s, f, "plus") for f in formen]; aendere(i, s)

    if t in ERZEUGER: anwenden(setze(tiefer(norm(ERZEUGER[t](p, z)), p), *LAGE(p, z)), p.get("op", "neu"))
    elif t == "loch":
        i = ziel(); r = rahmen(K[i]["form"]); pos, rot = LAGE(p, z)
        w = setze(bohrer(p, z, float(np.linalg.norm(r[3:] - r[:3])) * 1.1 + 1), pos, rot)
        aendere(i, verkn(K[i]["form"], w, "minus")); W[sid] = (w, "minus", i)
    elif t in ("rundung", "fase"):
        i = ziel(); s = exakt(K[i]["form"], "Runden und Fasen"); m = z(p["r"]); mass(m)
        aendere(i, (rund if t == "rundung" else fase)(s, kanten(s, p, rahmen(s)), m, 1.0))
    elif t == "aushoehlen":
        i = ziel(); s = exakt(K[i]["form"], "Aushöhlen"); w = z(p["w"]); mass(w)
        off = waehle(s.faces(), p["punkte"], rahmen(s), "Flächen") if p.get("punkte") else [] if p.get("zu") else [s.faces().sort_by(Axis.Z)[-1]]
        aendere(i, offset(s, amount=-w, openings=off) if off else s - offset(s, amount=-w))
    elif t == "ziehen":
        i = ziel(); s = exakt(K[i]["form"], "Drücken/Ziehen"); f = waehle(s.faces(), p.get("punkte", []), rahmen(s), "Flächen"); a = z(p["a"])
        if abs(a) < 1e-6: return K, W
        for g in f:
            if g.geom_type != GeomType.PLANE: raise ValueError("Drücken/Ziehen geht nur an ebenen Flächen")
            s = verkn(s, extrude(g, a, dir=tuple(g.normal_at())), "plus" if a > 0 else "minus")
        aendere(i, s)
    elif t == "muster":
        f, op, i = quelle(); n = [max(1, int(z(p.get(k, 1)))) for k in ("nx", "ny", "nz")]; a = [z(p.get(k, 0)) for k in ("ax", "ay", "az")]
        if math.prod(n) > 400: raise ValueError("Höchstens 400 Kopien")
        kopien([setze(f, (x * a[0], y * a[1], q * a[2])) for x in range(n[0]) for y in range(n[1]) for q in range(n[2]) if x + y + q], f, op, i)
    elif t == "kreismuster":
        f, op, i = quelle(); n = int(z(p["n"])); w = z(p.get("w", 360)); c = np.array([z(p.get(k, 0)) for k in ("cx", "cy", "cz")]); ax = "xyz".index(p.get("achse", "z"))
        if not 2 <= n <= 400: raise ValueError("Anzahl zwischen 2 und 400")
        sw = w / n if abs(w - 360) < 1e-6 else w / (n - 1); out = []
        for k in range(1, n):
            rot = [0, 0, 0]; rot[ax] = k * sw; R = matrix((0, 0, 0), rot)[:, :3]; out.append(setze(f, tuple(c - R @ c), rot))
        kopien(out, f, op, i)
    elif t == "spiegeln":
        f, op, i = quelle(); g = spiegel(f, p.get("ebene", "YZ"), z(p.get("o", 0)))
        if op is None and p.get("ersetzen"): aendere(i, g)
        else: kopien([g], f, op, i)
    elif t == "verschieben":
        i = ziel(); s = K[i]["form"]; f = z(p.get("s", 1)); mass(f)
        if f != 1: s = s.scale([f] * 3) if netzk(s) else norm(scale(s, f))
        s = setze(s, *LAGE(p, z))
        if p.get("kopie"): neu(sid, s, st["name"])
        else: aendere(i, s)
    elif t == "auflegen":
        i = ziel(); s = K[i]["form"]; n = np.array(p["n"], float)
        if not netzk(s) and p.get("punkte"): n = np.array(tuple(waehle(s.faces(), p["punkte"], rahmen(s), "Flächen")[0].normal_at()))
        n = n / np.linalg.norm(n); v = np.cross(n, (0, 0, -1)); c = -n[2]
        if c > 1 - 1e-9: M = np.eye(3)
        elif c < -1 + 1e-9: M = np.diag([1., -1., -1.])
        else: V = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); M = np.eye(3) + V + V @ V / (1 + c)
        b = math.asin(max(-1, min(1, M[0, 2])))                         # Drehmatrix -> Winkel XYZ
        w = (math.atan2(-M[1, 2], M[2, 2]), b, math.atan2(-M[0, 1], M[0, 0])) if abs(M[0, 2]) < 1 - 1e-9 else (math.atan2(M[2, 1], M[1, 1]), b, 0)
        s = setze(s, (0, 0, 0), [math.degrees(q) for q in w]); aendere(i, setze(s, (0, 0, -rahmen(s)[2])))
    elif t == "schneiden":
        i = ziel(); o, u = halbiere(K[i]["form"], p.get("ebene", "XY"), z(p.get("o", 0))); b = p.get("behalten", "beide")
        leer = lambda q: q is None or (netzk(q) and q.is_empty())
        if (b != "unten" and leer(o)) or (b != "oben" and leer(u)): raise ValueError("Die Schnittebene trifft den Körper nicht")
        aendere(i, u if b == "unten" else o)
        if b == "beide": neu(sid, u, K[i]["name"] + " (Teil 2)")
    elif t == "verbinden":
        i, j = ziel(), ziel("werkzeug")
        if i == j: raise ValueError("Zwei verschiedene Körper wählen")
        w = K[j]["form"]; sp = z(p.get("spiel", 0))
        if sp > 0: w = norm(offset(exakt(w, "Spiel"), amount=sp))
        aendere(i, verkn(K[i]["form"], w, p.get("op", "plus")))
        if not p.get("behalten"): K.pop(j)
    elif t == "loeschen": K.pop(ziel())
    else: raise ValueError(f"Unbekannter Schritt {t}")
    for k, v in K.items(): v.setdefault("key", f"{z.key}:{k}")
    return K, W

def deutsch(e):
    t = str(e) or type(e).__name__
    if re.match(r"(fillet|chamfer) ", t):
        return ("Der Radius" if t.startswith("fillet") else "Die Fase") + " ist für diese Kanten zu groß oder die Ecke zu verwinkelt. Kleineres Maß oder weniger Kanten versuchen"
    if isinstance(e, (ValueError, AssertionError)): return t
    if isinstance(e, KeyError): return f"Angabe fehlt: {e}"
    return f"Der CAD-Kern schafft das nicht ({type(e).__name__}: {t[:160]})"

def baue(doc, ordner="", z_aktiv=None):
    global _stand
    auf = doc.get("art") == "aufsatz"; WEIT[0] = .1 if auf else 5.          # auf Teilen aus Skripten streng, denn dort kann sich die ganze Form ändern
    werte, pf = parameter(doc.get("params", [])); zust = ({}, {}); h = "a" if auf else "0"; fehler = {}; benutzt = {}
    for st in doc["schritte"]:
        if not st.get("aktiv", True): continue
        txt = json.dumps([st["typ"], st["id"], st["name"], st["p"]], ensure_ascii=False, sort_keys=True)
        nutzt = {k: v for k, v in werte.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", txt)}
        if st["typ"] == "import":
            st = {**st, "p": {**st["p"], "_ordner": ordner}}; q = os.path.join(ordner, st["p"].get("datei", "")); txt += q + (str(os.path.getmtime(q)) if os.path.exists(q) else "")
        h = hashlib.sha1((h + txt + repr(nutzt)).encode()).hexdigest()[:16]
        if h not in _stand or '"m": [' in txt:
            z = Werte(werte); z.key = h
            try: _stand[h] = (schritt(st, zust, z), None)
            except Exception as e:
                if not isinstance(e, ValueError): traceback.print_exc()
                _stand[h] = (zust, deutsch(e))
        zust, f = _stand[h]; benutzt[h] = _stand[h]
        if f: fehler[st["id"]] = f
    if len(_stand) > 300: _stand = dict(benutzt)
    return zust[0], zust[1], werte, pf, fehler

# ---------- Netze für die Anzeige ----------
b64 = lambda a, t: base64.b64encode(np.ascontiguousarray(a, t).tobytes()).decode()

def anzeige(s, fein=True):
    """Dreiecke mit Flächennummer, Kanten mit Nummer und Kennwerten."""
    if netzk(s):
        me = s.to_mesh(); v = np.asarray(me.vert_properties)[:, :3][np.asarray(me.tri_verts)]
        n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        return {"pos": b64(v.reshape(-1, 3), "<f4"), "nor": b64(np.repeat(n, 3, 0), "<f4"), "netz": True}
    from nanocct.BRepMesh import BRepMesh_IncrementalMesh
    from nanocct.BRep import BRep_Tool
    from nanocct.TopLoc import TopLoc_Location
    from nanocct.TopAbs import TopAbs_REVERSED
    r = rahmen(s); g = float(np.linalg.norm(r[3:] - r[:3])); tol = min(max(g / 3000, 0.01), 0.1)
    BRepMesh_IncrementalMesh(s.wrapped, tol, False, 0.2, True)
    P, N, F, fl, nr, ek = [], [], [], [], 0, {}
    kant = s.edges(); ek = {k: i for i, k in enumerate(kant)}
    for i, f in enumerate(s.faces()):
        loc = TopLoc_Location(); tr = BRep_Tool.Triangulation_s(f.wrapped, loc); T = loc.Transformation()
        info = {"art": f.geom_type.name, "c": [round(float(q), 4) for q in tuple(f.center())], "a": round(f.area, 2), "k": [ek[k] for k in f.edges() if k in ek]}
        try: info["n"] = [round(float(q), 5) for q in tuple(f.normal_at())]
        except Exception: info["n"] = [0, 0, 1]
        if f.geom_type in (GeomType.CYLINDER, GeomType.SPHERE): info["r"] = round(f.radius, 3)
        if f.geom_type == GeomType.CYLINDER:
            try: x = f.axis_of_rotation; info["achse"] = [[round(float(q), 5) for q in tuple(x.position)], [round(float(q), 6) for q in tuple(x.direction)]]
            except Exception: pass
        fl.append(info)
        if tr is None: continue
        v = np.array([(q.X(), q.Y(), q.Z()) for q in (tr.Node(j).Transformed(T) for j in range(1, tr.NbNodes() + 1))])
        t = np.array(tr.InternalTriangles()).reshape(-1, 3).astype(np.int64) - 1
        if f.wrapped.Orientation() == TopAbs_REVERSED: t = t[:, ::-1]
        w = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); n = np.zeros_like(v)
        for j in range(3): np.add.at(n, t[:, j], w)
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        P.append(v[t].reshape(-1, 3)); N.append(n[t].reshape(-1, 3)); F.append(np.full(len(t), i))
    ks, kn, ki = [], [], []
    for i, k in enumerate(kant):
        gerade = k.geom_type == GeomType.LINE; q = [0, 1] if gerade else np.linspace(0, 1, 33 if k.geom_type == GeomType.CIRCLE else 25)
        pk = np.array([tuple(x) for x in k.positions(q)]); inf = {"l": round(k.length, 3), "m": [round(float(x), 4) for x in tuple(k.center())], "art": k.geom_type.name}
        if k.geom_type == GeomType.CIRCLE: inf["r"] = round(k.radius, 3); inf["z"] = [round(float(x), 4) for x in tuple(k.arc_center)]
        inf["naht"] = len({hash(f) for f in topo_explore_connected_faces(k, s)}) == 1
        ki.append(inf); seg = np.stack([pk[:-1], pk[1:]], 1).reshape(-1, 3); ks.append(seg); kn.append(np.full(len(pk) - 1, i))
    return {"pos": b64(np.vstack(P), "<f4"), "nor": b64(np.vstack(N), "<f4"), "fnr": b64(np.concatenate(F), "<u4"), "flaechen": fl,
            "kpos": b64(np.vstack(ks), "<f4") if ks else "", "knr": b64(np.concatenate(kn), "<u4") if kn else "", "kanten": ki, "netz": False}

def netz_fuer(key, s):
    if key not in _netz_cache:
        if len(_netz_cache) > 80: _netz_cache.clear()
        _netz_cache[key] = anzeige(s)
    return _netz_cache[key]

def a_bauen(q):
    K, W, werte, pf, fehler = baue(q["doc"], q.get("ordner", "")); bek = set(q.get("bekannt", [])); out = []
    for i, k in K.items():
        s = k["form"]; e = {"id": i, "name": k["name"], "key": k["key"], "rahmen": [round(float(x), 4) for x in rahmen(s)], "art": "netz" if netzk(s) else "exakt",
                            "volumen": round(float(s.volume() if netzk(s) else s.volume), 2), "stuecke": len(s.decompose() if netzk(s) else s.solids())}
        if k["key"] not in bek and not q.get("ohne_netz"): e["netz"] = netz_fuer(k["key"], s)
        out.append(e)
    r = {"koerper": out, "werte": werte, "paramfehler": pf, "fehler": fehler}
    if q.get("mit_doc"): r["doc"] = q["doc"]
    st = next((s for s in q["doc"]["schritte"] if s["id"] == q.get("aktiv")), None)
    if st and st.get("aktiv", True) and (st["typ"] in ERZEUGER or st["typ"] == "loch"):
        try:
            z = Werte(werte); p = {**st["p"], "_ordner": q.get("ordner", "")}; pos, rot = LAGE(p, z)
            if st["typ"] == "loch":
                i = p.get("ziel") if p.get("ziel") in K else (list(K)[-1] if K else None)
                rr = rahmen(K[i]["form"]) if i else np.array([0, 0, 0, 10, 10, 10.]); f = bohrer(p, z, float(np.linalg.norm(rr[3:] - rr[:3])))
            else: f = tiefer(norm(ERZEUGER[st["typ"]](p, z)), p) if st["typ"] != "import" else None
            if f is not None: a = anzeige(f); r["geist"] = {"pos": a["pos"], "nor": a["nor"], "lage": pos, "rot": rot, "op": p.get("op", "minus" if st["typ"] == "loch" else "neu")}
            else: r["geist"] = {"lage": pos, "rot": rot, "op": p.get("op", "neu")}
        except Exception: pass
    return r

def a_ansicht(q):
    """Kontrollbild (5 Ansichten + Schnitt) als PNG für Claude."""
    import tempfile
    K = baue(q["doc"], q.get("ordner", ""))[0]; F = ["#7fa7c9", "#c9b27f", "#8fbf8f", "#b88fc4", "#c98f8f"]
    T = {k["name"] + f" {i}": (k["form"], F[i % 5]) for i, k in enumerate(K.values()) if not q.get("koerper") or list(K)[i] in q["koerper"]}
    if not T: raise ValueError("Es gibt noch keinen Körper zum Ansehen")
    with tempfile.TemporaryDirectory() as d:
        blatt(T, os.path.join(d, "b.png"), schnitt=(q.get("achse", "y"), q.get("bei")), px=360)
        return {"png": base64.b64encode(open(os.path.join(d, "b.png"), "rb").read()).decode()}

def _roh(pfad):
    """Ecken und Dreiecke einer Netzdatei, wie sie sind: Zur Ansicht muss nichts wasserdicht sein."""
    if pfad.lower().endswith(".b64.txt"):                                          # Einbau-Ansichten aus Claude Code
        q = np.frombuffer(base64.b64decode(open(pfad, encoding="ascii").read()), np.uint8); n = int.from_bytes(q[80:84].tobytes(), "little")
        if len(q) != 84 + 50 * n: raise ValueError(f"„{os.path.basename(pfad)}“ ist unvollständig")
        return [("", np.frombuffer(q[84:].tobytes(), np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("a", "<u2")]))["p"].reshape(-1, 3).astype(float), np.arange(3 * n).reshape(-1, 3))]
    return [(t["name"], np.asarray(t["v"], float), np.asarray(t["f"], np.int64)) for t in netzdatei.lade(pfad)]

def a_vorschau(q):
    """Zusammenstellung aus Körpern des Modells, Dateien und Umgebung. Teile können gefärbt, durchsichtig und verschoben sein."""
    o = q.get("ordner", ""); doc = q.get("doc") or {"params": [], "schritte": []}; mit = any(t.get("koerper") for t in q["teile"]); K, _, werte, _, _ = baue(doc if mit else {**doc, "schritte": []}, o); z = Werte(werte); out, hinweise = [], []
    for n, t in enumerate(q["teile"]):
        pos, rot = ([z(x) for x in (t.get(k) or [0, 0, 0])] for k in ("pos", "drehung")); fest = any(pos) or any(rot); lage = repr((pos, rot)) if fest else ""; F = []
        for i in t.get("koerper") or []:
            if i in K: F.append((K[i]["key"], K[i]["form"]))
            else: hinweise.append(f"{t['name']}: Den Körper „{i}“ gibt es nicht mehr")
        if t.get("schritte"):
            U, _, _, pf, fe = baue({"name": "", "params": doc.get("params", []) + (t.get("params") or []), "schritte": t["schritte"]}, o)
            if fe or pf: raise ValueError(f"{t['name']}: " + "; ".join([*fe.values(), *pf.values()]))
            F += [(u["key"], u["form"]) for u in U.values()]
        g = {"nr": n, "name": t["name"], "farbe": t["farbe"], "deckkraft": t["deckkraft"], "fremd": t["fremd"]}
        for m, (key, s) in enumerate(F):
            if fest: s = setze(s, pos, rot); key += hashlib.sha1(lage.encode()).hexdigest()[:8]
            out.append({**g, "id": f"v{n}_{m}", "key": key, "rahmen": [round(float(x), 3) for x in rahmen(s)], "art": "netz" if netzk(s) else "exakt", "netz": netz_fuer(key, s), "_f": s})
        V, D, ab = [], [], 0
        for p in t.get("dateien") or []:
            if not os.path.isfile(p): hinweise.append(f"{t['name']}: Die Datei „{os.path.basename(p)}“ fehlt"); continue
            if p.lower().endswith((".step", ".stp")):
                s = setze(norm(import_step(p)), pos, rot); key = hashlib.sha1((p + str(os.path.getmtime(p)) + lage).encode()).hexdigest()[:16]
                out.append({**g, "id": f"v{n}_s{len(out)}", "key": key, "rahmen": [round(float(x), 3) for x in rahmen(s)], "art": "exakt", "netz": netz_fuer(key, s), "_f": s}); continue
            for name, v, f in _roh(p):
                if t.get("nur") and not any(w.lower() in name.lower() for w in t["nur"]): continue
                V.append(v); D.append(f + ab); ab += len(v)
        if t.get("dateien") and t.get("nur") and not V: raise ValueError(f"{t['name']}: In der Datei gibt es kein Teil mit diesem Namen")
        if V:
            v = np.vstack(V); f = np.vstack(D); M = matrix(pos, rot); v = v @ M[:, :3].T + M[:, 3]
            out.append({**g, "id": f"v{n}_n", "key": f"v{n}", "rahmen": [*map(float, v.min(0)), *map(float, v.max(0))], "art": "netz", "netz": {"vb": b64(v, "<f4"), "fb": b64(f, "<u4")}, "_f": (v, f)})
    if not out: raise ValueError("In dieser Vorschau ist nichts mehr zu sehen" + (". " + "; ".join(hinweise) if hinweise else ""))
    r = {"hinweise": hinweise}
    if q.get("bild"): r["png"] = vorschaubild([(k["_f"], k["farbe"], k["deckkraft"]) for k in out])
    for k in out:
        del k["_f"]
        if q.get("ohne_netz"): del k["netz"]
    return {**r, "koerper": out}

def vorschaubild(teile, px=440):
    """Vier Blicke nebeneinander als PNG. Durchsichtiges liegt als Schleier über dem, was dahinter steckt."""
    import io
    from PIL import Image, ImageDraw
    fest, alle = [], []; E = np.vstack([[s[0].min(0), s[0].max(0)] if isinstance(s, tuple) else rahmen(s).reshape(2, 3) for s, _, _ in teile])
    lo, hi = E.min(0), E.max(0); fein = float(max(hi - lo)) / px / 3; ecken = np.array([[(lo, hi)[i >> k & 1][k] for k in range(3)] for i in range(8)]); halt = (ecken, np.zeros((0, 3), np.int64), np.zeros((0, 3)), np.zeros(3))   # hält beide Bilder im selben Ausschnitt
    for s, farbe, dk in teile:
        if isinstance(s, tuple):
            v, t = s; _, e, j = np.unique(np.round(v, 4), axis=0, return_index=True, return_inverse=True); t = j.ravel()[t]; v = v[e]; m = None
            try: m = m3.Manifold(m3.Mesh(v.astype(np.float32), t.astype(np.uint32))); m = None if m.is_empty() else m
            except Exception: pass
        else: m = mf(s)
        if m is not None: v, t, n, _ = md._netz(m.simplify(fein))
        else:
            n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); l = np.linalg.norm(n, axis=1); ok = l > 1e-9; t = t[ok]; n = n[ok] / l[ok][:, None]
        k = (v, t, n, np.array([int(farbe[i:i + 2], 16) for i in (1, 3, 5)], float)); alle.append((k, dk))
        if dk >= 0.95: fest.append(k)
    d = hi - lo; B = Image.new("RGB", (2 * px, 2 * px), "white"); D = ImageDraw.Draw(B)
    for i, (bl, au, txt) in enumerate([((-1, 1.4, -0.9), (0, 0, 1), f"Iso  {d[0]:.0f} x {d[1]:.0f} x {d[2]:.0f} mm"), ((0, 1, 0), (0, 0, 1), "Vorne"), ((-1, 0, 0), (0, 0, 1), "Rechts"), ((0, 0, -1), (0, 1, 0), "Oben")]):
        b = md._bild([halt, *fest], bl, au, px).astype(float) if fest else np.full((px, px, 3), 255.0)
        for k, dk in sorted((a for a in alle if a[1] < 0.95), key=lambda a: -a[1]): s = md._bild([halt, k], bl, au, px).astype(float); da = (s < 254).any(2); b[da] = b[da] * (1 - dk) + s[da] * dk
        x, y = i % 2 * px, i // 2 * px; B.paste(Image.fromarray(b.clip(0, 255).astype(np.uint8)), (x, y)); D.text((x + 6, y + 4), txt, fill="black"); D.rectangle((x, y, x + px - 1, y + px - 1), outline="#cccccc")
    s = io.BytesIO(); B.save(s, "PNG"); return base64.b64encode(s.getvalue()).decode()

def a_geometrie(q):
    """Kanten und Flächen eines Körpers mit Mittelpunkten, zum Auswählen in Schritten."""
    K = baue(q["doc"], q.get("ordner", ""))[0]; i = q.get("koerper") or (list(K)[-1] if K else None)
    if i not in K: raise ValueError("Diesen Körper gibt es nicht. Vorhanden: " + ", ".join(K))
    s = exakt(K[i]["form"], "Kanten und Flächen auflisten"); t3 = lambda v: [round(float(x), 2) + 0.0 for x in tuple(v)]; out = []
    for f in s.faces():
        z = f"Fläche {f.geom_type.name.lower()} m={t3(f.center())} n={t3(f.normal_at())} {f.area:.0f} mm²"; out.append(z + (f" r={f.radius:.2f}" if f.geom_type == GeomType.CYLINDER else ""))
    for k in s.edges():
        if len({hash(f) for f in topo_explore_connected_faces(k, s)}) == 1: continue
        out.append(f"Kante {k.geom_type.name.lower()} m={t3(k.center())} l={k.length:.1f}" + (f" r={k.radius:.2f}" if k.geom_type == GeomType.CIRCLE else ""))
    return {"zeilen": out[:260], "mehr": max(0, len(out) - 260)}

DICHTE = {"PETG": 1.27, "PLA": 1.24, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "PA": 1.14}

def a_pruefen(q):
    K, _, _, _, fehler = baue(q["doc"], q.get("ordner", "")); out, M = [], {}
    for i, k in K.items():
        s = k["form"]; m = M[i] = mf(s); r = rahmen(s); g = r[3:] - r[:3]; w = wand(m)
        lg = [{"lage": l, "text": md.LAGEN[l], "ueberhang": u, "inseln": n, "auflage": a, "hoehe": h} for l, u, n, a, h in lagen(m, False)]
        out.append({"id": i, "name": k["name"], "masse": [round(float(x), 2) for x in g], "volumen": round(m.volume(), 1), "gramm": round(m.volume() / 1000 * DICHTE.get(q.get("material"), 1.27), 1),
                    "wand": w and {"mm": w[0], "ort": w[1]}, "stuecke": len(m.decompose()), "bett": bool(np.all(np.sort(g) <= np.sort(np.subtract(q.get("bett") or [256, 256, 261], [4, 4, 0])))), "lagen": lg,
                    "loecher": [] if netzk(s) else [{"d": b[0], "l": b[3]} for b in bohrungen(s)]})
    ids = list(M); paare = []
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            v = schnitt(M[ids[a]], M[ids[b]]); paare.append({"a": K[ids[a]]["name"], "b": K[ids[b]]["name"], "kollision": round(v, 2), "spalt": 0 if v > 0.01 else spalt(M[ids[a]], M[ids[b]])})
    return {"koerper": out, "paare": paare[:60], "fehler": len(fehler)}

def a_export(q):
    """Schreibt STL (Drucklage), STEP und die spec.json für make3mf.py."""
    K, _, _, _, fehler = baue(q["doc"], q["ordner"]); z = q["ziel"]; os.makedirs(z, exist_ok=True); wahl = q["koerper"]; dateien, teile, hinweise = [], [], []
    if fehler: raise ValueError("Das Projekt hat noch Schritte mit Fehlern. Bitte zuerst beheben")
    sicher = lambda t: re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", t).strip(" .") or "Teil"; vergeben = set()
    zusammen = q.get("zusammen"); alle = [mf(K[w["id"]]["form"]) for w in wahl if w["id"] in K]
    if not alle: raise ValueError("Kein Körper zum Exportieren gewählt")
    def lage(m, l): return lagen(m, False)[0][0] if l == "auto" else l
    gem = lage(m3.Manifold.batch_boolean(alle, m3.OpType.Add), wahl[0].get("lage", "x+y+z")) if zusammen else None; roh = []
    for w in wahl:
        if w["id"] not in K: continue
        k = K[w["id"]]; n = sicher(k["name"]); i = 2
        while n.lower() in vergeben: n = f"{sicher(k['name'])} {i}"; i += 1
        vergeben.add(n.lower()); m = mf(k["form"]); l = gem or lage(m, w.get("lage", "x+y+z")); roh.append((n, k["form"], drucklage(m, l) if l != "x+y+z" else m, (w.get("farbe", "#8A949E").upper(), w.get("profil", ""), w.get("typ", ""))))
    if zusammen:
        b = np.array([r[2].bounding_box() for r in roh]); o = [-(b[:, 0].min() + b[:, 3].max()) / 2, -(b[:, 1].min() + b[:, 4].max()) / 2, -b[:, 2].min()]
        roh = [(n, s, m.translate(o), f) for n, s, m, f in roh]
    for n, s, m, f in roh:
        if not zusammen: b = m.bounding_box(); m = m.translate([-(b[0] + b[3]) / 2, -(b[1] + b[4]) / 2, -b[2]])
        pfad = os.path.join(z, n + ".stl"); t = stl(m, pfad)
        if not t.is_watertight: raise ValueError(f"„{n}“ ist nicht wasserdicht")
        dateien.append(pfad); b = m.bounding_box(); teile.append({"name": n, "stl": n + ".stl", "farbe": f, "g": [b[3] - b[0], b[4] - b[1]], "b": b})
        if q.get("step"):
            if netzk(s): hinweise.append(f"„{n}“ ist ein Netz, deshalb keine STEP-Datei")
            else: export_step(s, os.path.join(z, n + ".step")); dateien.append(os.path.join(z, n + ".step"))
    if q.get("mf3"):
        BX, BY, BZ = q.get("bett") or [256, 256, 261]; EX, EY = q.get("gesperrt") or [0, 0]
        for t in teile:
            if t["b"][5] - t["b"][2] > BZ: raise ValueError(f"„{t['name']}“ ist mit {t['b'][5] - t['b'][2]:.0f} mm zu hoch für den Drucker ({BZ:.0f} mm)")
        farben = list(dict.fromkeys(t["farbe"] for t in teile)); fi = lambda t: farben.index(t["farbe"]) + 1
        if zusammen:
            B = np.array([t["b"] for t in teile])
            if B[:, 3].max() - B[:, 0].min() > BX - 4 or B[:, 4].max() - B[:, 1].min() > BY - 4: raise ValueError(f"Das Teil ist größer als das Druckbett ({BX:.0f} × {BY:.0f} mm)")
            platten = [{"name": sicher(q["doc"]["name"]), "objekte": [{"name": sicher(q["doc"]["name"]), "pos": [BX / 2, BY / 2], "teile": [{"name": t["name"], "stl": t["stl"], "filament": fi(t)} for t in teile]}]}]
        else:
            R = L = 5
            def packe(unten):
                """Reihen von vorne nach hinten, jede Platte mittig im Bereich ab unten."""
                platten, x, y, zeile, akt, art = [], 0, 0, 0, None, None
                for t in sorted(teile, key=lambda t: (t["farbe"][2], -t["g"][1])):              # verschiedene Kunststoffe nie auf dieselbe Platte
                    a, b = t["g"]
                    if a > BX - 2 * R or b > BY - 2 * R: raise ValueError(f"„{t['name']}“ ist mit {a:.0f} × {b:.0f} mm größer als das Druckbett ({BX:.0f} × {BY:.0f} mm)")
                    if akt is None or art != t["farbe"][2] or (x + a > BX - R and y + zeile + L + b > BY - R) or y + b > BY - R: art = t["farbe"][2]; akt = []; platten.append(akt); x = R; y = unten; zeile = 0
                    elif x + a > BX - R: x = R; y += zeile + L; zeile = 0
                    akt.append([t, x + a / 2, y + b / 2]); x += a + L; zeile = max(zeile, b)
                for pl in platten:
                    dx = BX / 2 - (min(c - t["g"][0] / 2 for t, c, _ in pl) + max(c + t["g"][0] / 2 for t, c, _ in pl)) / 2; dy = (unten - R + BY) / 2 - (min(c - t["g"][1] / 2 for t, _, c in pl) + max(c + t["g"][1] / 2 for t, _, c in pl)) / 2
                    for p in pl: p[1] += dx; p[2] += dy
                return platten
            platten = packe(R)
            if EX and any(a - t["g"][0] / 2 < EX + 1 and b - t["g"][1] / 2 < EY + 1 for pl in platten for t, a, b in pl) and all(t["g"][1] <= BY - R - EY - 1 for t in teile): platten = packe(EY + 1)      # Sperrfläche vorne links (P1, X1) freihalten
            for i, pl in enumerate(platten):
                n = [t["name"] for t, _, _ in pl]; platten[i] = {"name": (" + ".join(n) if len(n) < 3 and len(" + ".join(n)) < 48 else f"{n[0]} + {len(n) - 1} weitere"), "objekte": [{"name": t["name"], "pos": [round(a, 2), round(b, 2)], "teile": [{"name": t["name"], "stl": t["stl"], "filament": fi(t)}]} for t, a, b in pl]}
        json.dump({"titel": q["doc"]["name"], "filamente": [{"farbe": f, "profil": p, "typ": y} for f, p, y in farben], "platten": platten}, open(os.path.join(z, "spec.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"dateien": dateien, "hinweise": hinweise, "platten": len(platten) if q.get("mf3") else 0}

def a_wandeln(q):
    """Körper eines Projekts (doc) in ihrer jetzigen Lage in eine Datei schreiben: stl, obj, 3mf, glb oder step."""
    K, _, _, _, fehler = baue(q["doc"], q.get("ordner", "")); W = q.get("koerper") or [{"id": i} for i in K]; hinweise = []
    if fehler: raise ValueError("Das Projekt hat noch Schritte mit Fehlern. Bitte zuerst beheben")
    W = [w for w in W if w["id"] in K]
    if not W: raise ValueError("Es gibt noch keinen Körper")
    if q["art"] == "step":
        gut = [w for w in W if not netzk(K[w["id"]]["form"])]
        if not gut: raise ValueError("Diese Körper sind Netze. Für STEP braucht es genaue Flächen, nimm stattdessen STL oder 3MF")
        if len(gut) < len(W): hinweise.append(", ".join(K[w["id"]]["name"] for w in W if w not in gut) + " fehlt, weil Netze nicht als STEP gehen")
        T = []
        for w in gut:
            f = K[w["id"]]["form"]; f = Compound(children=list(f)) if isinstance(f, (list, ShapeList)) else copy.copy(f); f.label = K[w["id"]]["name"]; c = w.get("farbe") or "#8A949E"; f.color = Color(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))); T.append(f)
        export_step(T[0] if len(T) == 1 else Compound(label=q["doc"].get("name") or "Modell", children=T), q["ziel"]); return {"hinweise": hinweise}
    T = []
    for w in W: m = mf(K[w["id"]]["form"]).to_mesh(); T.append({"name": K[w["id"]]["name"], "farbe": w.get("farbe"), "v": np.asarray(m.vert_properties)[:, :3], "f": np.asarray(m.tri_verts)})
    netzdatei.schreibe(q["ziel"], q["art"], T); return {"hinweise": hinweise}

def prozess(rohr):
    """Endlosschleife des Kernprozesses. Antwortet mit (ok, Ergebnis)."""
    rohr.send((True, "bereit"))
    while True:
        try: art, q = rohr.recv()
        except EOFError: return
        try: rohr.send((True, {"bauen": a_bauen, "pruefen": a_pruefen, "export": a_export, "wandeln": a_wandeln, "ansicht": a_ansicht, "geometrie": a_geometrie, "vorschau": a_vorschau}[art](q)))
        except Exception as e:
            if not isinstance(e, ValueError): traceback.print_exc()
            rohr.send((False, deutsch(e)))
