"""Ruft make3mf.py aus den CAD-Werkzeugen auf, für jeden Bambu-Drucker (spec["drucker"] = Profilname, sonst X2D mit 0,4-mm-Düse), und korrigiert zwei Fehler von
profil.baue bei mehreren Filamenten: Textwerte wurden vervielfacht ("1" -> "111" statt ["1", "1", "1"]) und Prozesslisten blieben bei einem Eintrag.
Beides ließ Bambu Studio abstürzen.  Aufruf: python mach3mf.py <spec.json> <ziel.3mf>
"""
import json, os, re, runpy, sys
HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HIER); from orte import WERKZEUG as W; sys.path.insert(0, W)
import profil, druckdaten
X2D = "Bambu Lab X2D 0.4 nozzle"
_baue = profil.baue

def baue(vorlage, duese, n):
    c = _baue(vorlage, duese, n); F = profil.lade("filament", profil.PROFILE[duese][2]); nf = len(vorlage["filament_settings_id"])
    for k, alt in vorlage.items():
        if not isinstance(alt, list) or len(alt) % nf or not alt: continue
        if isinstance(c.get(k), str) and isinstance(F.get(k), str): c[k] = [F[k]] * (len(alt) // nf * n)
        elif isinstance(c.get(k), list) and len(c[k]) == 1 and len(alt) == nf and nf > 1: c[k] = c[k] * n
    return c

def baue_fuer(drucker):
    """Wie baue, aber alles, was in der X2D-Vorlage vom Drucker abhängt, kommt aus dessen Profilen."""
    def f(vorlage, _, n):
        M = druckdaten.maschine(drucker); P = profil.lade("process", M["default_print_profile"]); kat = druckdaten.katalog(drucker)
        profil.PROFILE["wahl"] = (drucker, M["default_print_profile"], kat[druckdaten.standard(drucker)]["voll"]); c = baue(vorlage, "wahl", n); ext = len(M["nozzle_diameter"]); alt = len(vorlage["nozzle_diameter"])
        for q in (M, P):
            for k, v in q.items():
                if k not in profil.META and k not in c: c[k] = v
        B = druckdaten.bett(drucker)
        for k, s in (("wipe_tower_x", B[0]), ("wipe_tower_y", B[1])):        # Reinigungsturm wandert mit der Bettgröße
            if c.get(k): c[k] = [str(round(float(x) * s / 256 - (10 if s < 256 else 0), 3)) for x in c[k]]
        for k in ("extruder_ams_count", "extruder_nozzle_stats", "nozzle_volume_type", "physical_extruder_map", "flush_multiplier", "flush_multiplier_fast"):      # Listen je Düse, die in keinem Profil stehen
            if k not in M and len(c.get(k) or []) == alt: c[k] = c[k][:ext]
        V = M.get("printer_extruder_variant") or ["Direct Drive Standard"]
        c["filament_extruder_variant"] = V * n; c["curr_bed_type"] = "Textured PEI Plate"
        return c
    return f

def mit_fluss(f, fluss):
    def g(*a):
        c = f(*a); return druckdaten.mit_fluss(c, fluss) if fluss == "high" else c
    return g

def fuer_bett(q, b, t, dx=0.0, dy=0.0):
    """make3mf rechnet fest mit 256 × 256 mm: Maße des gewählten Druckers einsetzen."""
    for alt, neu in (("BED = 256.0; STRIDE = BED * 1.2", f"BED = {b}; STRIDE = BED * 1.2"), ("-(pi // cols) * STRIDE", f"-(pi // cols) * {t * 1.2}"), ("xy.max() <= BED - 2", f"(xy.max(0) <= [{b - 2}, {t - 2}]).all()"), ('x, y = o["pos"]', f'x, y = o["pos"][0] + {dx}, o["pos"][1] + {dy}')):
        if q.count(alt) != 1: raise SystemExit("make3mf.py hat sich geändert, deshalb geht der Export im Moment nur für den X2D")
        q = q.replace(alt, neu)
    return q

if __name__ == "__main__":
    sp = json.load(open(sys.argv[1], encoding="utf-8")); dr = sp.get("drucker"); fremd = not dr and os.environ.get("STUDIO_DRUCKER", ""); fest = bool(fremd and os.environ.get("STUDIO_DUESE_FEST")); fluss = sp.get("fluss") or os.environ.get("STUDIO_FLUSS", "")
    if fremd:                                                                # Skript-Projekte rechnen mit dem Bett des X2D: auf den gewählten Drucker umsetzen, eine im Skript gewählte Düse bleibt, außer das Projekt legt im Studio eine fest
        dr = re.sub(r"[\d.]+ nozzle$", f"{sp['duese']} nozzle", fremd) if sp.get("duese") and not fest else fremd
    dr = dr or X2D; sys.argv[0] = os.path.join(W, "make3mf.py")
    if dr == X2D and not fest: profil.baue = mit_fluss(baue, fluss); runpy.run_path(sys.argv[0], run_name="__main__")
    else:
        profil.baue = mit_fluss(baue_fuer(dr), fluss); b, t, _ = druckdaten.bett(dr)
        with open(sys.argv[0], encoding="utf-8") as f: q = f.read()
        m = ((b - 256) / 2, (t - 256) / 2) if fremd else (0.0, 0.0); exec(compile(fuer_bett(q, b, t, *m), sys.argv[0], "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})
