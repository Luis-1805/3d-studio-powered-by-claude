"""Die Rakete, die der Installer beim Installieren druckt: ein echtes, stützenfrei druckbares Teil.
Aufruf: python app/installer/modell/rakete.py -> rakete.netz (für den Installer), rakete.stl (nur mit --stl <Ordner>)"""
import math, os, struct, sys
sys.path.insert(0, os.path.expanduser("~/.claude/3d")); from modell import *
H, R = 92, 18                       # Höhe, größter Radius des Rumpfs
FLOSSE_R, FLOSSE_D = 37, 4.5        # Reichweite und Dicke der Flossen
FENSTER_Z, FENSTER_R = 53, 7        # Bullauge: Höhe, Radius innen
RILLE = 1.0                         # Tiefe der Zierrillen

def rakete():
    with BuildSketch(Plane.XZ) as s:
        with BuildLine():
            Polyline((0, H), (0, 0), (11, 0), (9, 7), (14, 14)); Spline((14, 14), (R, 38), (15.5, 62), (0, H), tangents=((.32, 1), (-1, 1.05)))
        make_face()
    t = revolve(s.sketch, Axis.Z)
    for z in (20, 70): t -= Pos(0, 0, z) * (Cylinder(30, 2 * RILLE) - Cone(rumpf(z - RILLE) - RILLE, rumpf(z + RILLE) - RILLE, 2 * RILLE))
    umriss = Polyline((8, 42), (26, 25), (FLOSSE_R, 8), (FLOSSE_R, 0), (30, 0), (8, 24), close=True)
    flosse = extrude(Plane.XZ * make_face(umriss), FLOSSE_D / 2, both=True)
    for a in range(4): t += Rot(0, 0, 90 * a) * flosse
    weg = Rot(0, 0, 45) * Pos(0, 0, FENSTER_Z) * Rot(0, 90, 0)                      # Das Bullauge schaut zum Betrachter
    t += weg * Pos(0, 0, 9.6) * Cylinder(FENSTER_R + 2.6, 19.2)
    t -= weg * Pos(0, 0, 19.2) * Cylinder(FENSTER_R, 5)
    return t
def rumpf(z):
    with BuildLine() as l: Spline((14, 14), (R, 38), (15.5, 62), (0, H), tangents=((.32, 1), (-1, 1.05)))
    k = l.line; a, b = 0.0, 1.0
    for _ in range(40):
        m = (a + b) / 2; a, b = (m, b) if (k @ m).Y < z else (a, m)
    return (k @ a).X

if __name__ == "__main__":
    t = rakete(); grob = t.tessellate(.05, .2)                                    # vor pruefe(), das ein feineres Netz anlegt
    m = pruefe("Rakete", t, masse=(2 * FLOSSE_R, 2 * FLOSSE_R, H)); lagen(m)
    v, f = grob; v = [tuple(p) for p in v]; idx = {}; V = []; um = []
    for p in v:
        q = tuple(round(c * 200) for c in p)
        if q not in idx: idx[q] = len(V); V.append(q)
        um.append(idx[q])
    F = [tuple(um[i] for i in d) for d in f]; F = [d for d in F if len(set(d)) == 3]
    from collections import Counter
    K = Counter((d[i], d[(i + 1) % 3]) for d in F for i in range(3)); assert all(K[(b, a)] == n for (a, b), n in K.items()), "Netz nicht geschlossen"
    vol = sum(sum(V[a][i] * (V[b][(i + 1) % 3] * V[c][(i + 2) % 3] - V[b][(i + 2) % 3] * V[c][(i + 1) % 3]) for i in range(3)) for a, b, c in F) / 6 / 200 ** 3; assert abs(vol / t.volume - 1) < .01, vol
    z = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rakete.netz")
    with open(z, "wb") as o: o.write(struct.pack("<HH", len(V), len(F))); [o.write(struct.pack("<3h", *p)) for p in V]; [o.write(struct.pack("<3H", *d)) for d in F]
    print(len(V), "Punkte", len(F), "Dreiecke", os.path.getsize(z), "Byte")
    if "--stl" in sys.argv: d = sys.argv[-1]; blatt({"Rakete": t}, os.path.join(d, "rakete.png"), schnitt=("y", 0)); os.chdir(d); speichern(t, "rakete", m, lage="x+y+z")
