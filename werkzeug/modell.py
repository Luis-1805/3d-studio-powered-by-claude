"""Modellieren mit build123d (exakter CAD-Kern): Verrundungen, Fasen, Hohlkörper, Lofts, Sweeps, STEP. Brücke zu cad.py/pruef.py.
    from modell import *
Nicht zusammen mit "from cad import *" (gleiche Namen: box, zyl, M). pruef.py passt dazu.
box(x0,y0,z0,x1,y1,z1), zyl(r,h,z0,x,y)   wie in cad.py, aber als build123d-Teil. Operatoren: a + b, a - b, a & b
rund(teil, kanten, r) / fase(teil, kanten, l)   verkleinert schrittweise, wenn der Kern das Maß verweigert, und meldet es
mf(teil)                 -> Manifold für cad.py/pruef.py (stl, weg, halt, inseln, ueberhang, drucklage, bambu)
pruefe(name, teil, masse=(x,y,z), koerper=1, loecher={d: n}, wand_min=0.8) -> Manifold; bricht bei Abweichung ab
bohrungen(teil), wand(m), spalt(a, b)      gemessene Löcher, dünnste Wand, engster Abstand zweier Teile
gewinde(d, steigung, laenge) -> Manifold   Außengewinde (druckbar); Mutter = mf(teil) - gewinde(d + 2*Spiel, ...)
lagen(m)                 6 Drucklagen bewertet, beste zuerst (Text passt in drucklage(m, text))
blatt({name: (teil, farbe)}, "x.png", schnitt=("y", 0))   ein Kontrollbild: 5 Ansichten + Schnitt
speichern(teil, pfad_ohne_endung, m=None, lage="x+y+z")   STL in Drucklage (z = 0) + STEP
"""
import math, os, sys
import numpy as np, manifold3d as m3
if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Umlaute unter Windows
from build123d import *
from build123d.topology import topo_explore_connected_faces
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cad import schnitt, ueberhang, stl
from pruef import weg, halt, inseln, drucklage, bambu

UNTEN = (Align.CENTER, Align.CENTER, Align.MIN)   # Körper steht auf z = 0 statt mittig zu sitzen

def box(x0, y0, z0, x1, y1, z1): return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=(Align.MIN,) * 3)
def zyl(r, h, z0=0.0, x=0.0, y=0.0): return Pos(x, y, z0) * Cylinder(r, h, align=UNTEN)

def _kante(art, teil, kanten, mass, min_anteil):
    kanten = [k for k in kanten if len({hash(f) for f in topo_explore_connected_faces(k, teil)}) != 1]   # Nahtkanten von Zylindern weg
    if not kanten: raise ValueError(f"{art.__name__}: keine (echten) Kanten ausgewählt")
    for f in (1.0, 0.98, 0.9, 0.8, 0.7, 0.6, 0.5):
        if f < min_anteil: break
        try:
            t = art(kanten, mass * f)
            if t.is_valid and t.volume > 0:
                if f < 1: print(f"HINWEIS {art.__name__}: {mass} geht nicht, {mass * f:.2f} verwendet ({len(kanten)} Kanten)")
                return t
        except Exception: pass
    raise ValueError(f"{art.__name__} {mass} an {len(kanten)} Kanten unmöglich, auch verkleinert. Kanten einzeln oder früher im Ablauf runden.")
def rund(teil, kanten, r, min_anteil=0.5): return _kante(fillet, teil, kanten, r, min_anteil)
def fase(teil, kanten, l, min_anteil=0.5): return _kante(chamfer, teil, kanten, l, min_anteil)

def mf(teil, tol=0.01, winkel=0.12):
    if isinstance(teil, m3.Manifold): return teil
    out = []
    for s in teil.solids():
        v, t = s.tessellate(tol, winkel)
        v = np.array([tuple(p) for p in v], np.float64); t = np.array(t, np.int64)
        _, erst, inv = np.unique(np.round(v, 5), axis=0, return_index=True, return_inverse=True)
        v, t = v[erst], inv.reshape(-1)[t]
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
        me = m3.Mesh64(vert_properties=np.ascontiguousarray(v), tri_verts=np.ascontiguousarray(t.astype(np.uint64)))
        me.merge(); m = m3.Manifold(me)
        if m.status() != m3.Error.NoError or abs(m.volume() - s.volume) > max(0.02 * s.volume, 0.5):
            raise ValueError(f"Netz nicht geschlossen oder falsches Volumen: {m.status()}, Netz {m.volume():.1f} / CAD {s.volume:.1f} mm³")
        out.append(m)
    if not out: raise ValueError("Teil enthält keinen Volumenkörper")
    return out[0] if len(out) == 1 else m3.Manifold.batch_boolean(out, m3.OpType.Add)

# ---------- Messen & Prüfen ----------
def bohrungen(teil):
    """Runde Löcher: [(Durchmesser, (x, y, z) Mitte, Achse, Länge)]. Senkungen erscheinen als eigener, größerer Durchmesser."""
    g = {}
    for f in teil.faces().filter_by(GeomType.CYLINDER):
        a = f.axis_of_rotation; d = np.array(tuple(a.direction)); p0 = np.array(tuple(a.position))
        if d[np.argmax(abs(d))] < 0: d = -d
        c = np.array(tuple(f.center())); n = np.array(tuple(f.normal_at(f.center()))); r = c - p0; r = r - d * (r @ d)
        if n @ r > 0: continue                                   # Außenfläche (Zapfen)
        u0, u1 = f._uv_bounds()[:2]; e = [np.array(tuple(v)) @ d for v in f.vertices()]
        fuss = p0 - d * (p0 @ d); key = (round(f.radius, 3), tuple(np.round(fuss, 2) + 0.0), tuple(np.round(d, 3) + 0.0))
        x = g.setdefault(key, [0.0, 1e9, -1e9]); x[0] += abs(u1 - u0); x[1] = min([x[1], *e]); x[2] = max([x[2], *e])
    return [(round(2 * k[0], 2), tuple(round(float(q), 2) for q in np.array(k[1]) + np.array(k[2]) * (a + b) / 2), k[2], round(float(b - a), 2))
            for k, (w, a, b) in g.items() if w > 1.9 * math.pi]   # nur volle Kreise, keine Verrundungen

def _netz(m):
    me = m.to_mesh64(); v = np.asarray(me.vert_properties)[:, :3]; t = np.asarray(me.tri_verts).astype(np.int64)
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); l = np.linalg.norm(n, axis=1); ok = l > 1e-9
    return v, t[ok], n[ok] / l[ok][:, None], l[ok] / 2

def wand(m, n=3000):
    """Dünnste Wand zwischen (fast) parallelen Flächen, stichprobenartig: (mm, (x, y, z)) oder None."""
    m = mf(m); v, t, nn, a = _netz(m); rng = np.random.default_rng(0); L = float(np.linalg.norm(np.ptp(v, axis=0))) + 1
    i = np.r_[np.arange(len(t))[:n], rng.choice(len(t), n, p=a / a.sum())]
    b = rng.dirichlet((1, 1, 1), len(i)); b[:min(len(t), n)] = 1 / 3
    p = (v[t[i]] * b[:, :, None]).sum(1); best = None
    for q, r in zip(p, nn[i]):
        for h in m.ray_cast(tuple(q - r * 1e-3), tuple(q - r * L))[:1]:
            d = float(np.linalg.norm(np.array(tuple(h.position)) - q))
            if d > 0.02 and np.array(tuple(h.normal)) @ r < -0.94 and (best is None or d < best[0]): best = (round(d, 2), tuple(round(float(x), 1) for x in q))
    return best

def spalt(a, b, bis=5.0):
    """Engster Abstand zweier Teile in mm (Passungsspiel); 0 = Berührung oder Überschneidung (dann schnitt() ansehen)."""
    return round(mf(a).min_gap(mf(b), bis), 3)

def pruefe(name, teil, masse=None, koerper=1, loecher=None, wand_min=0.8, tol=0.05):
    f = []; n = len(teil.solids())
    if n != koerper: f.append(f"{n} Körper statt {koerper} (Teile berühren sich nicht?)")
    if not teil.is_valid: f.append("CAD-Körper ungültig")
    g = tuple(teil.bounding_box().size)
    for ax, ist, soll in zip("xyz", g, masse or (None,) * 3):
        if soll is not None and abs(ist - soll) > tol: f.append(f"Maß {ax}: {ist:.2f} statt {soll}")
    b = bohrungen(teil); ds = [x[0] for x in b]
    for d, soll in (loecher or {}).items():
        ist = sum(abs(x - d) <= 0.02 for x in ds)
        if ist != soll: f.append(f"Löcher Ø{d}: {ist} statt {soll}")
    m = mf(teil); w = wand(m)
    if w and w[0] < wand_min: f.append(f"Wand {w[0]} mm < {wand_min} bei {w[1]}")
    print(f"{name}: {g[0]:.2f} x {g[1]:.2f} x {g[2]:.2f} mm, {teil.volume / 1000:.2f} cm³, Löcher {sorted(ds)}, dünnste Wand {w[0] if w else '-'}")
    if f: raise AssertionError(f"{name}: " + "; ".join(f))
    return m

# ---------- Gewinde ----------
def gewinde(d, steigung, laenge, tiefe=None, fasen=True, fn=96):
    """Außengewinde um z ab z = 0, Nenn-Ø d außen, trapezförmig mit steilen Flanken (stehend ohne Stützen druckbar)."""
    t = tiefe or min(0.3 * steigung, 0.3 * d); fl = 1.15 * t; k = (steigung - 2 * fl) / 2   # fl = Flankenhöhe (~49°), k = Kopf-/Grundbreite
    if k <= 0: raise ValueError(f"Tiefe {t} zu groß für Steigung {steigung} (höchstens {steigung / 2.3:.2f})")
    def r(i):
        s = abs((i / fn + 0.5) % 1 - 0.5) * steigung                                 # Abstand zur Kopfmitte entlang z
        return d / 2 - t * (1 - min(max((k / 2 + fl - s) / fl, 0), 1))
    cs = m3.CrossSection([[(r(i) * math.cos(2 * math.pi * i / fn), r(i) * math.sin(2 * math.pi * i / fn)) for i in range(fn)]])
    n = math.ceil(laenge / steigung * fn)                                            # Stufen = Segmente, sonst werden die Flanken krumm
    g = m3.Manifold.extrude(cs, n * steigung / fn, n, 360 * n / fn).trim_by_plane((0, 0, -1), -laenge)
    if fasen:
        c = m3.Manifold.cylinder(t, d / 2 - t, d / 2, fn)
        g = g ^ (c + m3.Manifold.cylinder(laenge - 2 * t, d / 2, d / 2, fn).translate([0, 0, t]) + c.mirror([0, 0, 1]).translate([0, 0, laenge]))
    return g

# ---------- Drucklage ----------
LAGEN = {"x+y+z": "wie gebaut", "x-y-z": "kopfüber", "x-z+y": "Rückseite (+y) oben", "x+z-y": "Vorderseite (-y) oben", "z+y-x": "links (-x) oben", "-z+y+x": "rechts (+x) oben"}
def lagen(m, zeigen=True):
    """[(Lage, Überhang mm², Inseln, Auflage mm², Höhe mm)] beste zuerst. Festigkeit quer zur Schicht bleibt eigene Entscheidung."""
    m = mf(m); r = []
    for l in LAGEN:
        k = drucklage(m, l); b = k.bounding_box()
        r.append((l, round(ueberhang(k), 1), sum(i[0] == "INSEL" for i in inseln(k)), round(k.slice(b[2] + 0.1).area(), 1), round(b[5] - b[2], 1)))
    r.sort(key=lambda x: (x[2] > 0, round(x[1] / 5), x[3] < 40, -x[3]))
    if zeigen:
        for l, u, i, a, h in r: print(f"{l:8s} {LAGEN[l]:22s} Überhang {u:7.1f}  Inseln {i}  Auflage {a:7.1f}  Höhe {h:.1f}")
    return r

# ---------- Kontrollbild ----------
def _bild(koerper, blick, auf, px, rand=0.06):
    b = np.array(blick, float); b /= np.linalg.norm(b); r = np.cross(b, auf); r /= np.linalg.norm(r); u = np.cross(r, b)
    pr = [np.c_[v @ r, v @ u, v @ b] for v, *_ in koerper]; alle = np.vstack(pr)
    lo, hi = alle.min(0), alle.max(0); s = px * (1 - 2 * rand) / max(hi[0] - lo[0], hi[1] - lo[1]); mi = (lo + hi) / 2
    z = np.full((px, px), 1e9); bild = np.full((px, px, 3), 255.0); nor = np.zeros((px, px, 3))
    licht = -b * 0.75 + u * 0.55 - r * 0.35; licht /= np.linalg.norm(licht)
    for (v, t, n, farbe), q in zip(koerper, pr):
        P = np.c_[(q[:, 0] - mi[0]) * s + px / 2, px / 2 - (q[:, 1] - mi[1]) * s, q[:, 2]]
        d3 = v[t]; lang = np.stack([np.linalg.norm(d3[:, i] - d3[:, i - 1], axis=1) for i in range(3)]).max(0)
        hoehe = np.linalg.norm(np.cross(d3[:, 1] - d3[:, 0], d3[:, 2] - d3[:, 0]), axis=1) / lang
        hinten = np.where(hoehe * s < 1, 0.7 / s, 0)                                 # Splitterdreiecke nach hinten: füllen nur Lücken
        for i in np.where(n @ b < 1e-6)[0]:
            a, c, d = P[t[i]]
            x0, x1 = max(int(min(a[0], c[0], d[0])), 0), min(int(max(a[0], c[0], d[0])) + 2, px)
            y0, y1 = max(int(min(a[1], c[1], d[1])), 0), min(int(max(a[1], c[1], d[1])) + 2, px)
            det = (c[1] - d[1]) * (a[0] - d[0]) + (d[0] - c[0]) * (a[1] - d[1])
            if abs(det) < 1e-9 or x0 >= x1 or y0 >= y1: continue
            X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            w0 = ((c[1] - d[1]) * (X - d[0]) + (d[0] - c[0]) * (Y - d[1])) / det; w1 = ((d[1] - a[1]) * (X - d[0]) + (a[0] - d[0]) * (Y - d[1])) / det
            tief = w0 * a[2] + w1 * c[2] + (1 - w0 - w1) * d[2] + hinten[i]; sub = z[y0:y1, x0:x1]
            ok = (w0 >= -1e-4) & (w1 >= -1e-4) & (w0 + w1 <= 1.0001) & (tief < sub)
            sub[ok] = tief[ok]; f = farbe[i] if farbe.ndim == 2 else farbe
            bild[y0:y1, x0:x1][ok] = f * (0.45 + 0.55 * max(n[i] @ licht, 0)); nor[y0:y1, x0:x1][ok] = n[i]
    for ax in (0, 1, 0):                                                             # 1 Pixel breite Risse zwischen Dreiecken schließen
        zv, zn = np.roll(z, 1, ax), np.roll(z, -1, ax); riss = z - np.maximum(zv, zn) > 0.4 / s
        for feld in (z, bild, nor): feld[riss] = np.roll(feld, 1, ax)[riss]
    kante = np.zeros((px, px), bool); zz = np.minimum(z, hi[2] + 10 / s)            # Kanten: Knick (Normale) oder Stufe (2. Ableitung der Tiefe)
    for ax in (0, 1):
        vor, nach = np.roll(nor, 1, ax), np.roll(nor, -1, ax); dn = ((nor * vor).sum(2) < 0.9) & ((vor * nach).sum(2) < 0.9)   # Splitterdreiecke (1 Pixel) zählen nicht
        stufe = np.roll(zz, 1, ax) + np.roll(zz, -1, ax) - 2 * zz > 1.2 / s; kante |= ((dn & (np.roll(z, 1, ax) < 1e8)) | stufe) & (z < 1e8)
    bild[kante] = 30
    return bild.astype(np.uint8)

def blatt(teile, pfad, schnitt=("y", None), px=400):
    """teile: Teil oder {name: teil | (teil, "#farbe")}. schnitt: (Achse, Lage), None = Mitte. Schnittfläche orange."""
    from PIL import Image, ImageDraw
    if not isinstance(teile, dict): teile = {"Teil": teile}
    std = ["#7fa7c9", "#c9b27f", "#8fbf8f", "#b88fc4", "#c98f8f"]; hexf = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)
    ms = [(mf(t[0] if isinstance(t, tuple) else t), hexf(t[1] if isinstance(t, tuple) else std[i % 5])) for i, t in enumerate(teile.values())]
    bb = np.array([m.bounding_box() for m, _ in ms]); lo, hi = bb[:, :3].min(0), bb[:, 3:].max(0)
    ms = [(m.simplify(float(max(hi - lo)) / px / 3), f) for m, f in ms]; k = [(*_netz(m)[:3], f) for m, f in ms]   # feiner als 1/3 Pixel ist unsichtbar
    ax = "xyz".index(schnitt[0]); w = schnitt[1] if schnitt[1] is not None else (lo[ax] + hi[ax]) / 2; e = np.eye(3)[ax]; weg_ = e if ax == 1 else -e
    ks = []
    for m, f in ms:                                               # die dem Betrachter zugewandte Hälfte weg
        h = m.trim_by_plane(tuple(weg_), float(weg_[ax] * w))
        if h.is_empty(): continue
        v, t, n, _ = _netz(h); auf = (n @ -weg_ > 0.999) & (abs(v[t][:, :, ax] - w).max(1) < 1e-4)
        ks.append((v, t, n, np.where(auf[:, None], np.array([240.0, 140, 40]) * (0.8 + 0.2 * f / 255), f)))
    d = hi - lo; X, Y, Z = (f"{q:.1f}" for q in d)
    ans = [(k, (1, 1.4, -0.9), (0, 0, 1), f"Iso  {X} x {Y} x {Z}"), (k, (-1, 1.4, 0.9), (0, 0, 1), "Iso von unten"), (k, (0, 1, 0), (0, 0, 1), f"Vorne  X {X}  Z {Z}"),
           (k, (-1, 0, 0), (0, 0, 1), f"Rechts  Y {Y}  Z {Z}"), (k, (0, 0, -1), (0, 1, 0), f"Oben  X {X}  Y {Y}"),
           (ks or k, tuple(weg_), (0, 1, 0) if ax == 2 else (0, 0, 1), f"Schnitt {schnitt[0]} = {w:.1f}")]
    B = Image.new("RGB", (3 * px, 2 * px), "white"); D = ImageDraw.Draw(B)
    for i, (kk, bl, au, txt) in enumerate(ans):
        x, y = i % 3 * px, i // 3 * px; B.paste(Image.fromarray(_bild(kk, bl, au, px)), (x, y)); D.text((x + 6, y + 4), txt, fill="black"); D.rectangle((x, y, x + px - 1, y + px - 1), outline="#cccccc")
    B.save(pfad); print(pfad); return pfad

def speichern(teil, pfad, m=None, lage="x+y+z", step=True):
    m = mf(m if m is not None else teil); os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
    t = stl(drucklage(m, lage) if lage != "x+y+z" else m, pfad + ".stl", druck=True)
    if not t.is_watertight: raise AssertionError(f"{pfad}.stl ist nicht geschlossen")
    if step and not isinstance(teil, m3.Manifold): export_step(teil, pfad + ".step")
    return pfad + ".stl"
