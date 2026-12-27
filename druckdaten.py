"""Druckzeit und Filamentverbrauch je Platte (Bambu Studio slict im Hintergrund, Ergebnis wird gemerkt) sowie Filamentprofile und -farben.
Eingaben sind 3MF-Dateien; das Original wird nie verändert."""
import base64, functools, glob, hashlib, json, math, os, re, shutil, subprocess, tempfile, threading, time, traceback, xml.etree.ElementTree as ET, zipfile
import orte
BAMBU = r"C:\Program Files\Bambu Studio\bambu-studio.exe"
BBL = os.environ.get("BAMBU_PROFILE") or os.path.join(os.path.dirname(BAMBU), "resources", "profiles", "BBL")
STANDARD = "Bambu PETG Basic"
KONF = "Metadata/project_settings.config"
MERK = [""]                                                                 # Ordner für den Filamentkatalog, setzt der Server

# ---------- Profile ----------
@functools.lru_cache(4096)
def _roh(sub, name):
    p = next((p for z in " -_" if os.path.exists(p := os.path.join(BBL, sub, name.replace("/", z) + ".json"))), None)      # „PLA/PETG“ heißt als Datei je nach Sorte „PLA PETG“ oder „PLA-PETG“
    if not p: raise FileNotFoundError(f"Bambu-Profil „{name}“ fehlt")
    with open(p, encoding="utf-8") as f: return json.load(f)
def loese(name):
    """Filamentprofil mit allen geerbten Werten."""
    d = _roh("filament", name); r = loese(d["inherits"]) if d.get("inherits") else {}
    for i in d.get("include", []): r.update(loese(i))
    return {**r, **d}
@functools.lru_cache(64)
def profile(drucker):
    """{Kurzname: voller Profilname} aller Filamente, die Bambu für diesen Drucker mitliefert."""
    return {k: v["voll"] for k, v in katalog(drucker).items()}
@functools.lru_cache(16)
def katalog(drucker):
    """{Kurzname: {voll, typ, id, marke}}. Das erste Einlesen dauert einige Sekunden, danach liegt das Ergebnis im Zwischenspeicher."""
    o = os.path.join(BBL, "filament")
    if not os.path.isdir(o): return {}
    m = os.path.join(MERK[0], "filamente2 " + re.sub(r"\W+", "_", drucker) + ".json") if MERK[0] else ""; st = os.stat(o).st_mtime
    try:
        with open(m, encoding="utf-8") as f: j = json.load(f)
        if j["stand"] == st: return j["profile"]
    except (OSError, ValueError, KeyError): pass
    r = {}
    for f in sorted(glob.glob(os.path.join(BBL, "filament", "*.json"))):
        n = os.path.basename(f)[:-5]
        if n.startswith("filaments_color"): continue
        d = _roh("filament", n)
        if isinstance(d, dict) and d.get("instantiation") == "true" and drucker in d.get("compatible_printers", []): x = loese(n); r[d["name"].split(" @")[0]] = {"voll": d["name"], "typ": (x.get("filament_type") or [""])[0], "id": x.get("filament_id") or "", "marke": (x.get("filament_vendor") or [""])[0]}
    if m and r:
        os.makedirs(MERK[0], exist_ok=True)
        with open(m, "w", encoding="utf-8") as f: json.dump({"stand": st, "profile": r}, f)
    return r
@functools.lru_cache(64)
def maschine(drucker):
    """Druckerprofil mit allen geerbten Werten."""
    d = _roh("machine", drucker); r = dict(maschine(d["inherits"])) if d.get("inherits") else {}
    for i in d.get("include", []): r.update(maschine(i))
    return {**r, **d}
def arten(drucker):
    """Düsenarten, die es an jeder Düse dieses Druckers gibt: standard und high (High Flow)."""
    try: M = maschine(drucker); T = M.get("extruder_type") or ["Direct Drive"]; V = M.get("extruder_variant_list") or []
    except (OSError, ValueError): return ["standard"]
    return ["standard"] + (["high"] if V and drucker.split()[-2] != "0.2" and all(f"{t} High Flow" in v.split(",") for t, v in zip(T, V)) else [])
def mit_fluss(c, fluss):
    """Düsenart in eine fertige Projektkonfiguration eintragen. Die Werte beider Arten stehen schon darin, Bambu Studio wählt danach."""
    n = len(c["nozzle_diameter"]); a = "High Flow" if fluss == "high" and "high" in arten(c.get("printer_settings_id", "")) else "Standard"
    c["nozzle_volume_type"] = c["extruder_nozzle_volume_type"] = [a] * n
    for k in ("extruder_nozzle_stats", "extruder_nozzle_stats_new"):
        if k in c: c[k] = [a + "#1"] * n
    return c
def bett(drucker):
    """Druckraum [Breite, Tiefe, Höhe] in mm aus dem Druckerprofil von Bambu Studio."""
    try: r = maschine(drucker); P = _punkte(r["printable_area"]); return [max(p[i] for p in P) - min(p[i] for p in P) for i in (0, 1)] + [float(r["printable_height"])]
    except (OSError, ValueError, KeyError): return [256.0, 256.0, 256.0]
def _punkte(l): return [[float(k) for k in p.split("x")] for p in l]
def gesperrt(drucker):
    """Ecke vorne links [Breite, Tiefe], in der nicht gedruckt werden darf (P1, X1), sonst [0, 0]."""
    try: P = _punkte(maschine(drucker).get("bed_exclude_area") or []); return [max(p[i] for p in P) for i in (0, 1)] if len(P) > 2 else [0.0, 0.0]
    except (OSError, ValueError, KeyError): return [0.0, 0.0]
@functools.lru_cache(16)
def _eckradius(stl, b, t):
    """Kleinster Eckradius (Bambu nimmt mindestens 5 mm), mit dem das Raster b × t nirgends über die Platte hinausragt."""
    import numpy as np
    v = np.frombuffer(stl, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), offset=84)["v"].astype(float); v = v[v[:, :, 2].min(1) > v[:, :, 2].max() - .02][:, :, :2]
    w = np.linspace(0, math.pi / 2, 9)
    for r in range(5, 21):
        E = [(x + sx * (r - r * np.cos(w)), y + sy * (r - r * np.sin(w))) for x, sx in ((0, 1), (b, -1)) for y, sy in ((0, 1), (t, -1))]; P = np.concatenate([np.stack(e, 1) for e in E])
        d = [(v[:, (k + 1) % 3, 0] - v[:, k, 0]) * (P[:, None, 1] - v[:, k, 1]) - (v[:, (k + 1) % 3, 1] - v[:, k, 1]) * (P[:, None, 0] - v[:, k, 0]) for k in range(3)]; d = np.stack(d)
        l = np.stack([np.hypot(*(v[:, (k + 1) % 3] - v[:, k]).T) for k in range(3)])[:, None]
        if ((d >= -.15 * l).all(0) | (d <= .15 * l).all(0)).any(1).all(): return r
    return 5
def platte(b, t, bevorzugt=""):
    """Druckplatte, wie Bambu Studio sie zeigt: Modell und Beschriftung aus dessen Dateien. None, wenn es zu diesem Maß keine gibt."""
    m = next((d["name"] for d in sorted(drucker(), key=lambda d: d["name"] != bevorzugt) if [round(x) for x in bett(d["duesen"][0]["profil"])[:2]] == [round(b), round(t)]), None)
    try:
        d = _roh("machine", "Bambu Lab " + m) if m else {}
        with open(os.path.join(BBL, os.path.basename(d["bed_model"])), "rb") as f: stl = f.read()
    except (OSError, KeyError, ValueError): return None
    s = min(1, b / 256); T = []
    def dazu(name, x, y, w):
        try:
            with open(os.path.join(os.path.dirname(os.path.dirname(BBL)), "images", f"bbl_bed_pte_{name}.svg"), encoding="utf-8") as f: q = f.read()
            g = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', q); T.append({"svg": q, "x": x, "y": y, "b": w, "h": w * float(g[2]) / float(g[1])})
        except (OSError, TypeError): pass
    if b > 300: dazu("middle", b / 2 - 118, t - 16, 236)
    else: dazu("left", 4 * s, 13 * s, 10 * s)
    dazu("bottom" + ("_n" if d.get("bottom_texture_end_name") == "n" else ""), b / 2 - 60 * s, -9.4 * s if b < 300 else -14, 120 * s)
    return {"stl": base64.b64encode(stl).decode(), "schrift": T, "ecke": _eckradius(stl, b, t)}
@functools.lru_cache(1)
def drucker():
    """[{name, duesen: [{mm, profil}]}] aller Drucker, die Bambu Studio auf diesem PC kennt."""
    r = {}
    for f in glob.glob(os.path.join(BBL, "machine", "* nozzle.json")):
        m = re.fullmatch(r"Bambu Lab (.+) ([\d.]+) nozzle", os.path.basename(f)[:-5])
        try:
            if m and maschine(m[0]).get("instantiation") == "true": r.setdefault(m[1], []).append({"mm": m[2], "profil": m[0], "arten": arten(m[0])})
        except (OSError, ValueError): pass
    return [{"name": k, "duesen": sorted(v, key=lambda x: float(x["mm"]))} for k, v in sorted(r.items())]
def standard(drucker):
    """Filament, mit dem ein leerer Platz beginnt: PETG Basic, sonst was der Drucker mitbringt."""
    K = katalog(drucker); v = [x.split(" @")[0] for x in maschine(drucker).get("default_filament_profile") or []]; return next((x for x in [STANDARD, *v, *K] if x in K), STANDARD)
def farbnamen():
    """{Kurzname des Profils: [{name, farbe}]} aus der Farbliste von Bambu Studio, Namen in der Sprache der Oberfläche."""
    return _farbnamen(orte.SPRACHE[0])
@functools.lru_cache(2)
def _farbnamen(sprache):
    r = {}
    try:
        for x in _roh("filament", "filaments_color_codes")["data"]:
            if len(x["fila_color"]) == 1: r.setdefault("Bambu " + x["fila_type"], []).append({"name": x["fila_color_name"].get(sprache) or x["fila_color_name"].get("en", ""), "farbe": x["fila_color"][0][:7]})
    except (OSError, KeyError, ValueError): pass
    return r
def zuordnen(drucker, name, marke="", art="", fid=""):
    """Profil zu einer Spule aus Bambu Studio: erst über die Kennung, dann über den Namen, zuletzt das allgemeine Profil der Sorte."""
    K = katalog(drucker); klein = {k.lower(): k for k in K}; name = str(name or "").split(" @")[0].strip(); eigen = marke in ("", "Bambu Lab")
    treffer = [k for k, v in K.items() if fid and v["id"] == fid]
    if treffer: return next((k for k in treffer if k.lower() == f"bambu {name}".lower()), treffer[0])
    return next((klein[n.lower()] for n in ([f"Bambu {name}"] if eigen else []) + [name, f"{marke} {name}", f"Generic {art}"] if n.lower() in klein), "")
def zuletzt():
    """Filamente, die in Bambu Studio auf diesem PC zuletzt eingestellt waren: [(Name, Farbe)]. Liest nur diese beiden Angaben."""
    p = os.environ.get("STUDIO_BAMBU_KONF") or os.path.join(os.environ.get("APPDATA", ""), "BambuStudio", "BambuStudio.conf")
    try:
        with open(p, encoding="utf-8") as f: d = json.JSONDecoder().raw_decode(f.read())[0]["presets"]
        N, F = d.get("filaments") or [], str(d.get("filament_colors") or "").split(","); r = []
        for n, f in zip(N, F):
            x = (str(n).split(" @")[0].strip(), f.strip()[:7].upper())
            if re.fullmatch(r"#[0-9A-F]{6}", x[1]) and x[0] and x not in r: r.append(x)
        return r
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return []
def typ(kurz, drucker): return katalog(drucker).get(kurz, {}).get("typ", "")

def stelle_ein(cfg, soll):
    """Filamente einer Projektkonfiguration setzen: soll = [{"farbe", "profil" oder None (Werte lassen)}]. Weitere Plätze kommen hinzu."""
    c = dict(cfg); dr = c.get("printer_settings_id", ""); alt = len(c["filament_settings_id"]); n = len(soll); P = profile(dr); V = max(1, len(c.get("filament_extruder_variant") or []) // alt)
    if n < alt: raise ValueError("Filamente lassen sich nur ändern oder ergänzen, nicht entfernen")
    F = []
    for i, s in enumerate(soll):
        k = s.get("profil") or (None if i < alt else STANDARD)
        if k and k not in P: raise ValueError(f"Für „{dr or 'diesen Drucker'}“ gibt es kein Profil „{k}“")
        F.append(loese(P[k]) if k else None)
    felder = {k for f in F if f for k in f} | set(loese(P[STANDARD]) if STANDARD in P else {})
    meta = {"type", "name", "from", "instantiation", "inherits", "include", "setting_id", "description", "filament_id", "compatible_printers", "compatible_prints", "compatible_printers_condition", "compatible_prints_condition"}
    for k, w in cfg.items():
        if not isinstance(w, list) or k in meta or k.startswith("flush_") or not (k in felder or k.startswith("filament_")): continue
        b = V if len(w) == alt * V and (V > 1 and (k not in ("filament_type", "filament_colour"))) else 1 if len(w) == alt else 0
        if V > 1 and alt == 1 and len(w) == 1: b = 1
        if not b: continue
        bl = [w[i * b:(i + 1) * b] for i in range(alt)]; bl += [list(bl[0]) for _ in range(n - alt)]
        for i, f in enumerate(F):
            v = f.get(k) if f else None
            if v is None: continue
            v = v if isinstance(v, list) else [v]
            if v: bl[i] = v[:b] if len(v) >= b else [v[0]] * b
        c[k] = [x for y in bl for x in y]
    for k, neu in (("filament_settings_id", [P[s["profil"]] if f else (c["filament_settings_id"] + [P.get(STANDARD, "")])[min(i, alt)] for i, (s, f) in enumerate(zip(soll, F))]), ("filament_ids", [_id(f) if f else (cfg.get("filament_ids") or [""] * alt)[min(i, alt - 1)] for i, f in enumerate(F)])): c[k] = neu
    farben = [s["farbe"] for s in soll]; c["filament_colour"] = farben
    if "filament_multi_colour" in c: c["filament_multi_colour"] = farben
    if "filament_self_index" in c: c["filament_self_index"] = [str(i + 1) for i in range(n) for _ in range(V)]
    if n != alt:
        m = cfg.get("flush_volumes_matrix") or []; e = max(1, len(m) // (alt * alt)); c["flush_volumes_matrix"] = [m[x * alt * alt + i * alt + j] if i < alt and j < alt and m else "0" if i == j else "280" for x in range(e) for i in range(n) for j in range(n)]
        v = cfg.get("flush_volumes_vector") or []; c["flush_volumes_vector"] = (v + ["140"] * (len(v) // alt * n))[:len(v) // alt * n] if v else v
        d = cfg.get("different_settings_to_system")
        if isinstance(d, list) and len(d) == alt + 2: c["different_settings_to_system"] = d[:-1] + [""] * (n - alt) + d[-1:]
        d = cfg.get("inherits_group")
        if isinstance(d, list) and len(d) == alt + 2: c["inherits_group"] = d[:-1] + [""] * (n - alt) + d[-1:]
    # Druckplatte, die alle Filamente vertragen (0 °C heißt: nicht geeignet)
    temp = {"Cool Plate": "cool_plate_temp", "Engineering Plate": "eng_plate_temp", "High Temp Plate": "hot_plate_temp", "Textured PEI Plate": "textured_plate_temp", "Supertack Plate": "supertack_plate_temp"}
    geht = lambda b: b in temp and all(str(x) not in ("0", "") for x in c.get(temp[b], ["0"]))
    if any(F) and not geht(c.get("curr_bed_type", "")): c["curr_bed_type"] = next((b for b in ("Textured PEI Plate", "High Temp Plate", "Engineering Plate") if geht(b)), c.get("curr_bed_type", "Textured PEI Plate"))
    return c
def _id(f): return f.get("filament_id", "GFG00")

def schreibe(von, nach, soll, teile=None):
    """Kopie einer 3MF mit anderen Filamenten. teile: {(objekt, teil): Filamentnummer}."""
    with zipfile.ZipFile(von) as a:
        if KONF not in a.namelist(): raise ValueError("Diese 3MF stammt nicht aus Bambu Studio, ihre Filamente lassen sich nicht umstellen")
        c = stelle_ein(json.loads(a.read(KONF)), soll); ms = None
        if teile:
            ms = ET.fromstring(a.read("Metadata/model_settings.config"))
            def setze(x, n):
                e = next((m for m in x.findall("metadata") if m.get("key") == "extruder"), None)
                if e is None: e = ET.Element("metadata", {"key": "extruder"}); x.insert(0, e)
                e.set("value", str(n))
            for o in ms.iter("object"):
                fest = [p for p in o.findall("part") if p.get("subtype", "normal_part") == "normal_part"]
                for p in o.findall("part"):
                    n = teile.get((o.get("id"), p.get("id")))
                    if n is None: continue
                    if not 1 <= n <= len(soll): raise ValueError(f"Filament {n} gibt es nicht")
                    setze(p, n)
                    if fest == [p]: setze(o, n)                                # bei einteiligen Objekten zählt für Bambu Studio nur die Angabe am Objekt
        os.makedirs(os.path.dirname(nach), exist_ok=True); t = nach + ".tmp"
        with zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as b:
            for i in a.infolist():
                if i.filename == "Metadata/slice_info.config" or i.filename.endswith((".gcode", ".gcode.md5")): continue      # alte Druckdaten gelten nicht mehr
                b.writestr(i, json.dumps(c, indent=4, ensure_ascii=False) if i.filename == KONF else ET.tostring(ms, encoding="utf-8", xml_declaration=True) if ms is not None and i.filename == "Metadata/model_settings.config" else a.read(i.filename), zipfile.ZIP_DEFLATED)
    os.replace(t, nach)

# ---------- Auf anderen Drucker umstellen ----------
@functools.lru_cache(64)
def prozess(name):
    d = _roh("process", name); r = dict(prozess(d["inherits"])) if d.get("inherits") else {}
    for i in d.get("include", []): r.update(prozess(i))
    return {**r, **d}
@functools.lru_cache(16)
def prozesse(drucker):
    """Druckprofile, die Bambu für diesen Drucker mitliefert."""
    r = []
    for f in sorted(glob.glob(os.path.join(BBL, "process", "*.json"))):
        d = _roh("process", os.path.basename(f)[:-5])
        if d.get("instantiation") == "true" and drucker in (prozess(d["name"]).get("compatible_printers") or []): r.append(d["name"])
    return r
def konfig(pfad):
    with zipfile.ZipFile(pfad) as z: return json.loads(z.read(KONF)) if KONF in z.namelist() else None
FEST = {"type", "name", "from", "instantiation", "inherits", "setting_id", "compatible_printers", "compatible_prints", "compatible_printers_condition", "compatible_prints_condition", "filament_settings_id", "print_settings_id", "print_extruder_id", "print_extruder_variant", "filament_extruder_variant", "filament_colour"}
def umstellen(pfad, drucker, fluss, ziel, grenze=300):
    """Kopie einer Bambu-3MF für einen anderen Drucker. Bambu Studio stellt um; was das Druckprofil gegenüber den Vorgaben geändert hat, bleibt."""
    c = konfig(pfad); n = len(c["filament_settings_id"]); D = c.get("different_settings_to_system") or []; I = c.get("inherits_group") or []; K = katalog(drucker); M = maschine(drucker)
    def mit(P, was, f=None):
        for k in was:
            if k in FEST or k not in c or k not in P: continue
            v = c[k]
            if isinstance(v, list): v = v[f * (len(v) // n)] if f is not None and v and len(v) % n == 0 else (v or [None])[0]
            if v is not None: P[k] = [v] * len(P[k]) if isinstance(P[k], list) else v
        return P
    h = float(c.get("layer_height") or .2); alt = (I[0] if I and I[0] else c.get("print_settings_id", "")).split(" @")[0]
    pr = min(prozesse(drucker), key=lambda x: (abs(float(prozess(x)["layer_height"]) - h), x.split(" @")[0] != alt, x != M.get("default_print_profile")))
    P = mit(dict(prozess(pr)), [*(D[0].split(";") if D else []), "layer_height"]); F = []
    for i, s in enumerate(c["filament_settings_id"]):
        k = next((k for k in (s.split(" @")[0], (I[i + 1] if len(I) > i + 1 else "").split(" @")[0]) if k in K), None)
        t = (c.get("filament_type") or [""] * n)[i]; k = k or next((x for x in (f"Generic {t}", *K) if x in K and K[x]["typ"] == t), None)
        if not k: raise ValueError(f"Für {t} gibt es kein Profil für diesen Drucker")
        F.append(mit(loese(K[k]["voll"]), D[i + 1].split(";") if len(D) > i + 1 else [], i))
    o = tempfile.mkdtemp(prefix="um_")
    try:
        L = []
        for j, x in enumerate([M, P, *F]):
            L.append(os.path.join(o, f"{j}.json"))
            with open(L[-1], "w", encoding="utf-8") as f: json.dump({**x, "from": "system"}, f)
        subprocess.run([BAMBU, "--load-settings", ";".join(L[:2]), "--load-filaments", ";".join(L[2:]), "--outputdir", o, "--export-3mf", "neu.3mf", os.path.abspath(pfad)], capture_output=True, timeout=grenze, creationflags=0x08004000 if os.name == "nt" else 0)
        neu = os.path.join(o, "neu.3mf"); r = konfig(neu) if os.path.exists(neu) else None
        if not r or r.get("printer_settings_id") != drucker: raise ValueError("Bambu Studio konnte das Druckprofil nicht umstellen")
        r["filament_colour"] = c["filament_colour"]; mit_fluss(r, fluss); os.makedirs(os.path.dirname(ziel), exist_ok=True); t = ziel + ".tmp"
        with zipfile.ZipFile(neu) as a, zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as b:
            for i in a.infolist():
                if i.filename != "Metadata/slice_info.config": b.writestr(i, json.dumps(r, indent=4, ensure_ascii=False) if i.filename == KONF else a.read(i.filename), zipfile.ZIP_DEFLATED)
        os.replace(t, ziel); return pr
    except subprocess.TimeoutExpired: raise ValueError("Das Umstellen in Bambu Studio dauerte zu lange")
    finally: shutil.rmtree(o, ignore_errors=True)

# ---------- Slicen ----------
def sekunden(t): return int(sum(int(a) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[b] for a, b in re.findall(r"(\d+)\s*([dhms])", t or "")))
def slice_platte(datei, nr, grenze=900):
    """Eine Platte slicen. zeit in Sekunden (mit Vorbereitung), gramm je Filament mit Spülen und Turm."""
    if not os.path.exists(BAMBU): raise ValueError("Bambu Studio ist auf diesem PC nicht installiert")
    o = tempfile.mkdtemp(prefix="bambu_"); r = {"nr": nr, "zeit": 0, "gramm": 0, "filamente": [], "fehler": "", "warnung": "", "stuetzen": False}
    try:
        try: subprocess.run([BAMBU, "--slice", str(nr), "--outputdir", o, os.path.abspath(datei)], capture_output=True, timeout=grenze, creationflags=0x08004000 if os.name == "nt" else 0)      # ohne Fenster, niedrige Priorität
        except subprocess.TimeoutExpired: return {**r, "fehler": f"Bambu Studio brauchte länger als {grenze // 60} Minuten"}
        try:
            with open(os.path.join(o, "result.json"), encoding="utf-8") as f: j = json.load(f)
            r["warnung"] = j.get("warning_message") or ""
            if j.get("error_string") not in ("Success.", "", None): r["fehler"] = j["error_string"]
        except (OSError, ValueError): r["fehler"] = "Bambu Studio ist dabei abgestürzt. Bitte die 3MF direkt in Bambu Studio öffnen und dort slicen"
        g = os.path.join(o, f"plate_{nr}.gcode")
        if os.path.exists(g):
            with open(g, encoding="utf-8", errors="ignore") as f: t = f.read()
            w = lambda k: (re.search(r"^; " + re.escape(k) + r"\s*:\s*(.+)$", t[:20000], re.M) or [0, ""])[1]; zahl = lambda s: [float(x) for x in s.split(",") if x.strip()]
            m = re.search(r"model printing time: ([^;\n]+)(?:; total estimated time: ([^;\n]+))?", t[:20000]); r["zeit"] = sekunden(m and (m[2] or m[1])); gr, mm = zahl(w("total filament weight [g]")), zahl(w("total filament length [mm]")); nn = [int(x) for x in zahl(w("filament"))] or list(range(1, len(gr) + 1))
            r["filamente"] = [{"nr": a, "gramm": round(b, 2), "meter": round(c / 1000, 2)} for a, b, c in zip(nn, gr, mm)]; r["gramm"] = round(sum(gr), 2); r["stuetzen"] = "; FEATURE: Support" in t
        elif not r["fehler"]: r["fehler"] = "Bambu Studio hat keine Druckdaten geliefert"
        return r
    finally: shutil.rmtree(o, ignore_errors=True)

def aus_datei(pfad):
    """In der 3MF gespeicherte Druckdaten: {Plattennummer: …}. Nur Dateien, die gesliced gespeichert wurden, haben welche."""
    try:
        with zipfile.ZipFile(pfad) as z: w = ET.fromstring(z.read("Metadata/slice_info.config"))
    except (OSError, KeyError, ET.ParseError, zipfile.BadZipFile): return {}
    r = {}
    for p in w.iter("plate"):
        m = {x.get("key"): x.get("value") for x in p.findall("metadata")}
        try:
            if float(m.get("prediction") or 0) > 0: r[int(m["index"])] = {"nr": int(m["index"]), "zeit": int(float(m["prediction"])), "gramm": round(float(m.get("weight") or 0), 2), "filamente": [{"nr": int(f.get("id")), "gramm": float(f.get("used_g") or 0), "meter": float(f.get("used_m") or 0)} for f in p.findall("filament")], "fehler": "", "warnung": "", "quelle": "datei"}
        except (KeyError, ValueError, TypeError): pass
    return r

def summe(d):
    """Zeit und Verbrauch über alle fertigen Platten."""
    g = [p for p in d.values() if p.get("gramm")]; f = {}
    for p in g:
        for x in p.get("filamente") or []: y = f.setdefault(x["nr"], {"nr": x["nr"], "gramm": 0, "meter": 0}); y["gramm"] += x["gramm"]; y["meter"] += x["meter"]
    return {"zeit": sum(p["zeit"] for p in g), "gramm": round(sum(p["gramm"] for p in g), 2), "platten": len(g), "filamente": [{"nr": x["nr"], "gramm": round(x["gramm"], 2), "meter": round(x["meter"], 2)} for x in sorted(f.values(), key=lambda x: x["nr"])]}

class Lager:
    """Merkt Druckdaten nach Dateiinhalt und rechnet fehlende nacheinander im Hintergrund, zuletzt gefragte Datei zuerst."""
    def __init__(s, ort, melde): s.ort, s.melde, s.lock, s.warten, s.jetzt, s.keys, s.da = ort, melde, threading.RLock(), [], None, s._keys(ort), threading.Event(); threading.Thread(target=s._lauf, daemon=True).start()
    @staticmethod
    def _keys(ort):
        try:
            with open(os.path.join(ort, "_dateien.json"), encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError): return {}
    def _kurz(s, p): st = os.stat(p); return f"{os.path.normcase(p)}|{st.st_size}|{st.st_mtime_ns}"
    def key(s, p):
        k = s._kurz(p)
        if k not in s.keys:
            with open(p, "rb") as f: h = hashlib.file_digest(f, "sha1").hexdigest()
            with s.lock: s.keys[k] = h; s._ablegen("_dateien", s.keys)
        return s.keys[k]
    def zahl(s, p, n):
        """Wie viele Platten die Datei hat, damit Übersichten nur vollständige Summen zeigen."""
        k = s.key(p) + "#"
        if n and s.keys.get(k) != n:
            with s.lock: s.keys[k] = n; s._ablegen("_dateien", s.keys)
    def bekannt(s, p):
        """Summe für Übersichten, ohne etwas zu lesen oder zu rechnen, was noch nicht bekannt ist."""
        try: h = s.keys.get(s._kurz(p))
        except OSError: return None
        try:
            if not h: return None
            with open(s._f(h), encoding="utf-8") as f: x = summe(json.load(f))
            return x if x["platten"] and x["platten"] >= s.keys.get(h + "#", 1) else None
        except (OSError, ValueError): return None
    def _f(s, k): return os.path.join(s.ort, k + ".json")
    def lies(s, p, vorgabe=None):
        """Bekannte Druckdaten je Platte. Fehlen sie, gelten die in der Datei gespeicherten, dann vorgabe."""
        k = s.key(p)
        try:
            with open(s._f(k), encoding="utf-8") as f: d = {int(a): b for a, b in json.load(f).items()}
        except (OSError, ValueError):
            d = aus_datei(p) or vorgabe or {}
            if d: s._schreib(k, d)
        return d
    def _schreib(s, k, d): s._ablegen(k, d)
    def _ablegen(s, k, d):
        os.makedirs(s.ort, exist_ok=True); t = f"{s._f(k)}.{threading.get_ident()}.tmp"
        with open(t, "w", encoding="utf-8") as f: json.dump(d, f)
        os.replace(t, s._f(k))
    def merke(s, p, i):
        """Eine Platte sofort slicen und das Ergebnis behalten."""
        k = s.key(p); r = {**slice_platte(p, i), "quelle": "bambu"}
        with s.lock:
            if s.key(p) == k: s._schreib(k, {**s.lies(p), i: r})
        return r
    def rechne(s, p, nummern):
        with s.lock:
            s.warten = [w for w in s.warten if w[0] != p] + [(p, i) for i in reversed(nummern) if s.jetzt != (p, i)]; s.da.set()
    def laeuft(s, p): return s.jetzt[1] if s.jetzt and s.jetzt[0] == p else 0
    def offen(s, p): return [i for q, i in s.warten if q == p] + ([s.jetzt[1]] if s.jetzt and s.jetzt[0] == p else [])
    def _lauf(s):
        while True:
            s.da.wait()
            with s.lock:
                if not s.warten: s.da.clear(); s.jetzt = None; continue
                s.jetzt = s.warten.pop()
            p, i = s.jetzt; s.melde(p)
            try: s.merke(p, i)
            except Exception: traceback.print_exc()
            s.jetzt = None; s.melde(p)
