"""Helfer für 3D-Druck-Modelle mit manifold3d. Import: from cad import *
Operatoren: a + b (Vereinigung), a - b (Differenz), a ^ b (Schnitt); M.hull(a + b), M.batch_hull([...]).
"""
import math, numpy as np, manifold3d as m3
from manifold3d import Manifold as M, CrossSection as CS
FN = 40
SCHRIFT = r"C:\Windows\Fonts\LiberationSans-Bold.ttf"
eps = 0.01

def box(x0, y0, z0, x1, y1, z1): return M.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])
def zyl(r, h, z0=0.0, x=0.0, y=0.0, fn=FN): return M.cylinder(h, r, circular_segments=fn).translate([x, y, z0])
def sq(x, y, w, l): return CS.square([w, l]).translate([x, y])
def rrect(w, l, r):   # Rechteck mittig mit Eckradius r (2D)
    return CS.square([w - 2 * r, l - 2 * r], center=True).offset(r, m3.JoinType.Round, circular_segments=FN) if r > 0 else CS.square([w, l], center=True)
def rbox(x0, y0, z0, x1, y1, z1, r):   # Quader mit senkrechten gerundeten Kanten
    return ext(rrect(x1 - x0, y1 - y0, r), z1 - z0, z0).translate([(x0 + x1) / 2, (y0 + y1) / 2, 0])
def ext(cs, h, z0=0.0): return cs.extrude(h).translate([0, 0, z0])
def _ccw(p): return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p))) > 0
def poly(pts): return CS([pts if _ccw(pts) else pts[::-1]], m3.FillRule.NonZero)
def U(items):
    items = [i for i in items if i is not None]
    return M.batch_boolean(items, m3.OpType.Add) if items else M()
def xz(cs, T):   # 2D-Profil in (x, z) -> Körper der Dicke T, mittig in y (liegend druckbare Teile)
    return cs.extrude(T).rotate([90, 0, 0]).translate([0, T / 2, 0])
def mesh(pts, tris):   # eigenes Netz (z. B. Freiformflächen); dreht die Orientierung bei negativem Volumen um
    v, f = np.array(pts, np.float32), np.array(tris, np.uint32)
    k = M(m3.Mesh(vert_properties=v, tri_verts=f))
    return k if k.volume() > 0 else M(m3.Mesh(vert_properties=v, tri_verts=f[:, ::-1].copy()))

_font = {}
def text2d(txt, size, spacing=1.0, verst=0.0, schrift=SCHRIFT):
    """Text als CrossSection, mittig. size ~ OpenSCAD-text(size). verst = Strichverstärkung (offset)."""
    from fontTools.ttLib import TTFont
    from fontTools.pens.basePen import BasePen
    if schrift not in _font: _font[schrift] = TTFont(schrift)
    f = _font[schrift]; gs, cmap, upm = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
    sc = size / upm * 1.3888
    class P(BasePen):
        def __init__(s): super().__init__(gs); s.c = []; s.cur = []
        def _moveTo(s, p): s.cur = [p]
        def _lineTo(s, p): s.cur.append(p)
        def _qCurveToOne(s, p1, p2):
            p0 = s.cur[-1]
            for i in range(1, 7):
                t = i / 6; s.cur.append(((1-t)**2*p0[0] + 2*(1-t)*t*p1[0] + t*t*p2[0], (1-t)**2*p0[1] + 2*(1-t)*t*p1[1] + t*t*p2[1]))
        def _curveToOne(s, p1, p2, p3):
            p0 = s.cur[-1]
            for i in range(1, 9):
                t = i / 8; a, b, c, d = (1-t)**3, 3*(1-t)**2*t, 3*(1-t)*t*t, t**3
                s.cur.append((a*p0[0] + b*p1[0] + c*p2[0] + d*p3[0], a*p0[1] + b*p1[1] + c*p2[1] + d*p3[1]))
        def _closePath(s): s.c.append(s.cur); s.cur = []
        _endPath = _closePath
    kont, x = [], 0.0
    for ch in txt:
        g = cmap[ord(ch)]; pen = P(); gs[g].draw(pen)
        kont += [[((px + x) * sc, py * sc) for px, py in c] for c in pen.c if len(c) > 2]
        x += gs[g].width * spacing
    cs = CS(kont, m3.FillRule.NonZero)
    if verst: cs = cs.offset(verst, m3.JoinType.Round, circular_segments=16)
    b = cs.bounds()
    return cs.translate([-(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2])

# ---------- Export & Prüfung ----------
def netz(man):
    """(v, f) für den Export: vereinfachen (0,01 mm), Nadeldreiecke kollabieren; Fallback auf das Rohnetz."""
    import trimesh
    mm = man.simplify(0.01).to_mesh()
    v0, t0 = np.asarray(mm.vert_properties)[:, :3].astype(np.float64), np.asarray(mm.tri_verts).astype(np.int64)
    tm = trimesh.Trimesh(v0, t0)
    for _ in range(5):
        bad = np.where(tm.area_faces < 1e-6)[0]
        if not len(bad): break
        v2, f2 = tm.vertices.copy(), tm.faces.copy()
        for fi in bad:
            tri = v2[f2[fi]]; L = [np.linalg.norm(tri[(i + 1) % 3] - tri[i]) for i in range(3)]; i = int(np.argmin(L))
            if L[i] <= 0.02: f2[f2 == f2[fi][(i + 1) % 3]] = f2[fi][i]
        keep = (f2[:, 0] != f2[:, 1]) & (f2[:, 1] != f2[:, 2]) & (f2[:, 0] != f2[:, 2])
        tm = trimesh.Trimesh(v2, f2[keep], process=True)
    if not (tm.is_watertight and tm.is_winding_consistent): tm = trimesh.Trimesh(v0, t0, process=False)
    return np.asarray(tm.vertices), np.asarray(tm.faces)

def stl(man, pfad, druck=False):
    """STL schreiben (Koordinaten bleiben, damit Mehrfarb-Teile zueinander passen). druck=True: auf z = 0 absenken."""
    import trimesh
    v, f = netz(man); t = trimesh.Trimesh(v, f, process=False)
    if druck: t.apply_translation([0, 0, -t.bounds[0][2]])
    t.export(pfad); return t

def ueberhang(man, name="", grenze=0.72):
    """Überhänge in Drucklage (z oben): Flächen mit Normale z < -grenze (~46°) oberhalb der ersten Schicht. Gibt mm² zurück."""
    import trimesh
    v, f = netz(man); m = trimesh.Trimesh(v, f, process=True)
    sel = (m.face_normals[:, 2] < -grenze) & (m.triangles_center[:, 2] > v[:, 2].min() + 0.25)
    a = float(m.area_faces[sel].sum())
    if name: print(f"{name:28s} Überhang {a:7.1f} mm²" + (f"  bbox {m.triangles_center[sel].min(0).round(1)}..{m.triangles_center[sel].max(0).round(1)}" if a else ""))
    return a

def schnitt(a, b): return (a ^ b).volume()   # Kollision: Schnittvolumen in mm³ (≈ 0 erwartet)
