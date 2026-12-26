# Baut project_settings.config aus den Bambu-System-Profilen (X2D, Düse 0.2/0.4/0.6/0.8) für n gleiche Filamente.
# Die Vorlage liefert nur Struktur und Schlüssel; alle Werte kommen aus den aufgelösten Profilen der installierten Bambu-Version.
import json, os
BBL = os.environ.get("BAMBU_PROFILE") or r"C:\Program Files\Bambu Studio\resources\profiles\BBL"
PROFILE = {   # Düse -> (Drucker, Prozess, Filament)
    "0.2": ("Bambu Lab X2D 0.2 nozzle", "0.10mm Standard @BBL X2D 0.2 nozzle", "Bambu PETG Basic @BBL X2D 0.2 nozzle"),
    "0.4": ("Bambu Lab X2D 0.4 nozzle", "0.20mm Standard @BBL X2D", "Bambu PETG Basic @BBL X2D 0.4 nozzle"),
}

def lade(sub, name):
    d = json.load(open(os.path.join(BBL, sub, name + ".json"), encoding="utf-8"))
    r = lade(sub, d["inherits"]) if d.get("inherits") else {}
    for inc in d.get("include", []): r.update(lade(sub, inc))
    r.update(d)
    return r

META = {"type", "name", "from", "instantiation", "inherits", "include", "setting_id", "description", "filament_id",
        "compatible_printers", "compatible_prints", "compatible_printers_condition", "compatible_prints_condition"}

def baue(vorlage, duese, n):
    m_name, p_name, f_name = PROFILE[duese]
    M, P, F = lade("machine", m_name), lade("process", p_name), lade("filament", f_name)
    cfg = dict(vorlage); nf_alt = len(vorlage["filament_settings_id"])
    V = len(M["printer_extruder_variant"])                   # Extruder-Varianten der Düse (je Filament)
    V_alt = len(vorlage["filament_extruder_variant"]) // nf_alt
    for src in (M, P):
        for k, v in src.items():
            if k in cfg and k not in META: cfg[k] = v
    for k, v in F.items():
        if k in META or k not in cfg: continue
        alt = vorlage[k]
        if isinstance(alt, list) and not isinstance(v, list): v = [v]   # sonst wird "1" * n zu "111" und Bambu Studio stürzt ab
        if isinstance(alt, list) and len(alt) == nf_alt * V_alt and V_alt > 1:   # je Filament x Variante
            cfg[k] = (v if len(v) == V else [v[0]] * V) * n
        elif isinstance(alt, list) and len(alt) % nf_alt == 0:                   # je Filament
            cfg[k] = v * n
        else:
            cfg[k] = v
    for k, alt in vorlage.items():                            # Prozess-/Druckerwert mit 1 Eintrag, obwohl je Filament einer nötig ist (pre_start_fan_time)
        if nf_alt > 1 and isinstance(alt, list) and len(alt) == nf_alt and isinstance(cfg[k], list) and len(cfg[k]) == 1: cfg[k] = cfg[k] * n
    cfg["filament_self_index"] = [str(i + 1) for i in range(n) for _ in range(V)]
    cfg["filament_settings_id"] = [f_name] * n
    cfg["filament_ids"] = [F.get("filament_id", "GFG00")] * n
    cfg["printer_settings_id"] = m_name; cfg["print_settings_id"] = p_name
    cfg["print_compatible_printers"] = list(P["compatible_printers"])   # sonst bleibt "0.4 nozzle" der Vorlage stehen und Bambu lehnt 0,2 mm ab
    cfg["default_filament_profile"] = M.get("default_filament_profile", cfg.get("default_filament_profile"))
    for k in ("filament_map", "filament_nozzle_map"): cfg[k] = [vorlage[k][0]] * n
    ext = len(M["nozzle_diameter"])
    for k, w in (("extruder_nozzle_diameter", list(M["nozzle_diameter"])), ("filament_diameter_map", [M["nozzle_diameter"][0]] * n)):   # Düse der Vorlage (0.4) ersetzen
        if k in cfg: cfg[k] = w
    cfg["flush_volumes_matrix"] = [("0" if i == j else "650") for _ in range(ext) for i in range(n) for j in range(n)]
    cfg["flush_volumes_vector"] = ["140"] * (2 * ext)
    # übrige Filament-Listen der Vorlage, die kein Profil setzt: auf n Filamente kürzen
    for k, alt in vorlage.items():
        if k in F or k in M or k in P or k in ("filament_colour", "filament_multi_colour") or not isinstance(alt, list): continue
        if len(alt) == nf_alt and len(cfg[k]) == nf_alt: cfg[k] = [alt[0]] * n   # Wert von Slot 1 (PETG)
        elif k.startswith("filament_") and V_alt > 1 and len(alt) == nf_alt * V_alt and len(cfg[k]) == len(alt):
            cfg[k] = [alt[0]] * (V * n)
    return cfg
