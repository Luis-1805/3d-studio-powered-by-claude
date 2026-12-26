"""Schnelle Funktionsprüfungen für Druckteile (manifold3d). Alle Teile in Einbaulage, gleiche Koordinaten.
    from pruef import *
weg(teil, umgebung, pfad)      Montageweg: pfad = Liste (dx,dy,dz) vom Start bis Endlage -> [] = frei, sonst Kollisionen
halt(teil, gegen, d=0.5)       Endlage: Überlappung bei ±d in 6 Richtungen (>0 = hält, 0 = frei in diese Richtung)
inseln(m, h=0.24)              Drucklage (Z oben): schwebende Inseln und Flächen ohne 45°-Stütze aus der Schicht darunter
                               (Kragen/Lippen, die nur seitlich hängen, erkennt das NICHT -> bambu() prüfen)
bambu(datei_3mf, platte)       Bambu-CLI slicen: Fehler, Warnung (floating regions/cantilever), Gramm, Zeit, Stützen
drucklage(m, rot)              Einbaulage -> Drucklage, rot = 'x-z+y' o. ä. (Achsen-Zuordnung, Vorzeichen), Det. wird korrigiert
"""
import os, re, json, subprocess, tempfile, numpy as np, manifold3d as m3

def weg(teil, umgebung, pfad, tol=0.01):
    out = []
    for p in pfad:
        t = teil.translate(list(p))
        for k, e in umgebung.items():
            v = (t ^ e).volume()
            if v > tol: out.append((tuple(round(x, 2) for x in p), k, round(v, 2)))
    return out

def halt(teil, gegen, d=0.5):
    r = {}
    for n, v in (('+x', (d, 0, 0)), ('-x', (-d, 0, 0)), ('+y', (0, d, 0)), ('-y', (0, -d, 0)), ('+z', (0, 0, d)), ('-z', (0, 0, -d))):
        r[n] = round((teil.translate(list(v)) ^ gegen).volume(), 2)
    return r

def drucklage(m, rot):
    """rot z. B. 'x-z+y': neue x = x, neue y = -z, neue z = +y."""
    me = m.to_mesh(); v = me.vert_properties[:, :3]
    ax = re.findall(r'([+-]?)([xyz])', rot); cols = []
    for s, a in ax: cols.append((-1 if s == '-' else 1) * v[:, 'xyz'.index(a)])
    nv = np.c_[cols[0], cols[1], cols[2]]
    M = np.array([[(-1 if s == '-' else 1) if 'xyz'.index(a) == j else 0 for j in range(3)] for s, a in ax])
    t = me.tri_verts if np.linalg.det(M) > 0 else me.tri_verts[:, ::-1]
    return m3.Manifold(m3.Mesh(vert_properties=np.array(nv, np.float32, order="C"), tri_verts=np.array(t, np.uint32, order="C")))

def inseln(m, h=0.24, min_flaeche=1.0):
    bb = m.bounding_box(); z = bb[2] + h / 2; prev = None; out = []
    while z < bb[5]:
        cs = m.slice(z)
        if prev is not None:
            for p in cs.decompose():
                if p.area() > 0.05 and (p ^ prev).area() < 0.02:
                    out.append(('INSEL', round(z, 2), round(p.area(), 1), [round(c, 1) for c in p.bounds()]))
            for p in (cs - prev.offset(h, m3.JoinType.Miter)).decompose():
                if p.area() > min_flaeche:
                    out.append(('UEBERHANG', round(z, 2), round(p.area(), 1), [round(c, 1) for c in p.bounds()]))
        prev = cs; z += h
    return out

def bambu(datei, platte, exe=r'C:\Program Files\Bambu Studio\bambu-studio.exe'):
    o = tempfile.mkdtemp(prefix='bambu_')
    subprocess.run([exe, '--slice', str(platte), '--outputdir', o, os.path.abspath(datei)], capture_output=True)
    r = {}
    try:
        j = json.load(open(os.path.join(o, 'result.json'), encoding='utf-8'))
        r['fehler'], r['warnung'] = j.get('error_string'), j.get('warning_message') or ''
    except Exception as e: r['fehler'] = f'kein result.json ({e})'
    g = os.path.join(o, f'plate_{platte}.gcode')
    if os.path.exists(g):
        txt = open(g, encoding='utf-8', errors='ignore').read()
        w = re.search(r'; total filament weight \[g\] : ([\d.]+)', txt); t = re.search(r'; model printing time: ([^;\n]+)', txt)
        r['gramm'] = float(w.group(1)) if w else None; r['zeit'] = t.group(1).strip() if t else None
        r['stuetzen'] = txt.count('; FEATURE: Support')
    return r
