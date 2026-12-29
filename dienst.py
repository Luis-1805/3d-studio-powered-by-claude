"""3D Studio: Hintergrunddienst der App mit Bibliothek, Projekten, Export und CAD-Kern im eigenen Prozess.
Die App startet ihn, einzeln: python dienst.py [--daten Ordner], Anfragen als JSON-Zeilen auf stdin.
Projekte: <Projektordner>/<Name>/  (projekt.json, .git = Versionen, bilder/, chat.json, export/, import/)
"""
import importlib.util, os, sys
PAKETE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_pakete")      # Abhängigkeiten von build123d, falls sie dem Python des Nutzers fehlen
if not all(map(importlib.util.find_spec, ("scipy", "pyparsing", "packaging", "matplotlib"))) and os.path.isdir(PAKETE): sys.path.append(PAKETE); os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [os.environ.get("PYTHONPATH"), PAKETE]))
import argparse, base64, ctypes, datetime, hashlib, html, json, mimetypes, multiprocessing as mp, os, queue, re, shutil, subprocess, sys, tempfile, threading, time, traceback, webbrowser, zipfile, hmac
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import orte, akte, claude_chat, druckdaten, netzdatei, versionen, bearbeite3mf, update, skriptmass

HIER = os.path.dirname(os.path.abspath(__file__)); HEIM = os.path.expanduser("~"); WERKZEUG = orte.WERKZEUG; os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [os.environ.get("PYTHONPATH"), WERKZEUG]))   # auch Skripte der Projekte finden modell.py und cad.py
DATEN = os.path.abspath((sys.argv[sys.argv.index("--daten") + 1] if "--daten" in sys.argv else None) or os.path.join(HEIM, "Documents", "3D Studio"))
BAMBU = r"C:\Program Files\Bambu Studio\bambu-studio.exe"; ENDUNG = (".stl", ".3mf", ".step", ".stp")
CACHE = os.path.join(DATEN, "_cache"); KORB = os.path.join(DATEN, "_papierkorb"); EINST = os.path.join(CACHE, "einstellungen.json")
sperre = threading.Lock()
class Fehler(Exception): pass

def lies(p, sonst=None):
    try: return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError): return sonst
def schreib(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True); t = f"{p}.{threading.get_ident()}.tmp"
    with open(t, "wb") as f: f.write(d if isinstance(d, bytes) else json.dumps(d, ensure_ascii=False, indent=1).encode())
    versionen.ersetze(t, p)
X2D = "Bambu Lab X2D 0.4 nozzle"
WEBSPRACHEN = ("auto", "de", "en", "fr", "it", "es", "zh")
def einst(): return {"ordner": [p for p in (os.path.join(HEIM, "Downloads"),) if os.path.isdir(p)], "favoriten": [], "material": "PETG", "rollen": [{"profil": druckdaten.STANDARD, "farbe": "#8A949E", "name": ""}], "drucker": X2D, "fluss": "standard", "freigabe": "fragen", "web_sprache": "auto", **lies(EINST, {})}

# ---------- Kernprozess ----------
class Kern:
    def __init__(s): s.lock = threading.Lock(); s.p = None; threading.Thread(target=s.start, daemon=True).start()
    def start(s):
        with s.lock: s._start()
    def _start(s):
        if s.p and s.p.is_alive(): return
        s.rohr, kind = mp.Pipe(); s.p = mp.Process(target=laufe, args=(kind,), daemon=True); s.p.start(); kind.close(); ok, r = s._warte(120, "Der CAD-Kern startet nicht. Einzelheiten stehen in _cache/protokoll.txt")
        if not ok: s.p.join(5); s.p = None; raise Fehler("Der CAD-Kern startet nicht: " + r)
    def _warte(s, sek, tot="Der CAD-Kern ist bei diesem Schritt abgestürzt und wurde neu gestartet. Den letzten Schritt ändern"):
        try:
            if s.rohr.poll(sek): return s.rohr.recv()
            grund = "Das hat zu lange gedauert und wurde abgebrochen. Den letzten Schritt vereinfachen"
        except (EOFError, OSError): grund = tot
        s.p.kill(); s.p.join(5); s.p = None; raise Fehler(grund)
    def __call__(s, art, q, sek=60):
        with s.lock:
            s._start(); s.rohr.send((art, q)); ok, r = s._warte(sek)
        if not ok: raise Fehler(r)
        return r
def laufe(rohr):
    sys.path.insert(0, HIER)
    try: import kern
    except Exception as e: traceback.print_exc(); rohr.send((False, f"{e}")); return
    kern.prozess(rohr)

# ---------- Pfade absichern ----------
def projekt(i, muss=True):
    if not isinstance(i, str) or not i or i != os.path.basename(i) or i.startswith(("_", ".")) or re.search(r'[<>:"/\\|?*]', i): raise Fehler("Ungültiger Projektname")
    d = os.path.join(DATEN, i)
    if muss and not os.path.exists(os.path.join(d, "projekt.json")): raise Fehler("Das Projekt gibt es nicht mehr")
    return d
def erlaubt(p):
    r = os.path.realpath(p)
    for w in [*einst()["ordner"], DATEN]:
        w = os.path.realpath(w)
        try:
            if os.path.commonpath([os.path.normcase(r), os.path.normcase(w)]) == os.path.normcase(w): return r
        except ValueError: pass
    raise Fehler("Diese Datei liegt außerhalb der eingestellten Ordner")
def modelldatei(p):
    r = erlaubt(p)
    if not r.lower().endswith(ENDUNG) or not os.path.isfile(r): raise Fehler("Die Datei gibt es nicht mehr")
    return r
def frei(name):
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(name)).strip(" ._") or "Projekt"; n = n[:60].strip(" ._") or "Projekt"; k, i = n, 2
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", n): n = k = n + " 1"
    while os.path.exists(os.path.join(DATEN, k)): k = f"{n} {i}"; i += 1
    return k

# ---------- Bibliothek ----------
vkey = lambda p: os.path.join(CACHE, "bilder", hashlib.sha1(f"{os.path.normcase(p)}|{os.path.getmtime(p)}|{os.path.getsize(p)}".encode()).hexdigest() + ".png")
def inhalt(p):
    with open(p, "rb") as f: return hashlib.file_digest(f, "sha1").hexdigest()
def gruppen(dat, fav=()):
    """Inhaltsgleiche Dateien, je Gruppe zuerst die, die bleibt: Favorit, dann kürzester Name, dann älteste."""
    gr, hs, neu, out = {}, lies(os.path.join(CACHE, "hashes.json"), {}), {}, []
    for d in dat: gr.setdefault((d["gr"], d["typ"]), []).append(d)
    for g in gr.values():
        if len(g) < 2: continue
        inh = {}
        for d in g:
            k = f"{d['pfad']}|{d['zeit']}"
            try: neu[k] = hs.get(k) or inhalt(d["pfad"])
            except OSError: continue
            inh.setdefault(neu[k], []).append(d)
        out += [sorted(x, key=lambda d: (d["pfad"] not in fav, len(d["name"]), d["zeit"])) for x in inh.values() if len(x) > 1]
    if neu != hs: schreib(os.path.join(CACHE, "hashes.json"), neu)
    return out
def in_papierkorb(p):
    """Windows-Papierkorb. Laufwerke ohne Papierkorb werden abgelehnt, damit nie endgültig gelöscht wird."""
    if os.environ.get("STUDIO_KORB_TEST"): return shutil.move(p, os.path.join(os.environ["STUDIO_KORB_TEST"], f"{time.time_ns()} {os.path.basename(p)}"))
    if ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(p)[0] + "\\") != 3: raise Fehler("Dieses Laufwerk hat keinen Papierkorb")
    class Op(ctypes.Structure): _fields_ = [("h", ctypes.c_void_p), ("tu", ctypes.c_uint), ("von", ctypes.c_wchar_p), ("nach", ctypes.c_wchar_p), ("fl", ctypes.c_ushort), ("ab", ctypes.c_int), ("m", ctypes.c_void_p), ("t", ctypes.c_wchar_p)]
    o = Op(None, 3, p + "\0", None, 0x40 | 0x10 | 0x400 | 0x4 | 0x4000, 0, None, None)      # Papierkorb, ohne Rückfrage, aber mit Warnung vor endgültigem Löschen
    r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(o))
    if r or o.ab or os.path.exists(p): raise Fehler("Windows konnte die Datei nicht verschieben. Ist sie noch geöffnet?")
def a_entfernen(q):
    """Mehrere Dateien in den Papierkorb. behalten = {Kopie: Original}: gelöscht wird nur, wenn das Original noch da und wirklich gleich ist."""
    ok, nicht, weg = 0, [], {os.path.normcase(os.path.realpath(p)) for p in q["pfade"]}; beh = q.get("behalten") or {}
    for p in q["pfade"]:
        try:
            r = modelldatei(p)
            if os.path.normcase(r).startswith(os.path.normcase(os.path.realpath(DATEN)) + os.sep): raise Fehler("Die Datei gehört zu einem Studio-Projekt")
            if q.get("behalten") is not None:
                o = modelldatei(beh.get(p, ""))
                if os.path.normcase(o) in weg or os.path.samefile(o, r) or inhalt(o) != inhalt(r): raise Fehler("Keine gleiche Datei mehr vorhanden, deshalb behalten")
            in_papierkorb(r); ok += 1
        except (Fehler, OSError) as x: nicht.append({"name": os.path.basename(p), "grund": str(x)})
    for i in q.get("projekte") or []:
        try: a_loeschen({"id": i}); ok += 1
        except (Fehler, OSError) as x: nicht.append({"name": str(i), "grund": str(x)})
    return {"ok": ok, "nicht": nicht}

def haupt(d):
    """Modelldatei, die für ein Skript-Projekt steht: Druckdatei vor Modell vor Testdruck, jeweils die der höchsten Version. Entfallene Testdrucke zählen nur, wenn es nichts anderes gibt."""
    k = [((e.get("ergebnis") != "entfaellt", ("referenz", "testdruck", "modell", "druckdatei").index(e["art"])), ([int(x) for x in re.findall(r"\d+", e.get("version") or "")], e["datum"]), e["datei"]) for e in akte.info(d)["eintraege"] if e["art"] in ("druckdatei", "modell", "testdruck", "referenz") and e["datei"].lower().endswith((".3mf", ".stl"))]
    p = [os.path.join(d, x[2]) for x in sorted(k, key=lambda x: x[:2], reverse=True)]; return next((os.path.normpath(x) for x in p if os.path.exists(x)), "")
def mw_karte(d): m = akte.info(d).get("mw"); return {"link": m.get("link", "")} if m else None
def a_bibliothek(q):
    e = einst(); pro, dat, weg = [], [], {os.path.normcase(os.path.realpath(DATEN))}
    if os.path.isdir(DATEN):
        for d in os.scandir(DATEN):
            f = os.path.join(d.path, "projekt.json")
            if d.is_dir() and not d.name.startswith("_") and os.path.exists(f):
                b = os.path.join(d.path, "vorschau.png"); j = lies(f)
                if j is None: continue
                pro.append({"id": d.name, "name": j.get("name", d.name), "zeit": os.path.getmtime(f), "bild": os.path.getmtime(b) if os.path.exists(b) else 0, "schritte": len(j.get("schritte", [])), "art": j.get("art", "studio"), **akte.stand(d.path), "druck": LAGER.bekannt(h) if (h := haupt(d.path)) else None, "datei": h if j.get("art") == "code" else "", "mw": mw_karte(d.path), **{k: v for k, v in akte.info(d.path).items() if k in ("kategorie", "status", "beschreibung", "zweck")}})
    gesehen, besucht = set(), set()
    for w in e["ordner"]:
        for wurzel, dirs, files in os.walk(w):
            if os.path.normcase(os.path.realpath(wurzel)) in besucht: dirs[:] = []; continue    # derselbe Ordner über eine Verknüpfung: keine Kopien
            besucht.add(os.path.normcase(os.path.realpath(wurzel)))
            dirs[:] = [d for d in dirs if not d.startswith((".", "_")) and d not in ("node_modules", "__pycache__") and os.path.normcase(os.path.realpath(os.path.join(wurzel, d))) not in weg]
            if wurzel[len(w):].count(os.sep) > 8: dirs[:] = []
            for f in files:
                p = os.path.join(wurzel, f)
                if not f.lower().endswith(ENDUNG) or os.path.normcase(p) in gesehen: continue
                gesehen.add(os.path.normcase(p))
                try: s = os.stat(p)
                except OSError: continue
                dat.append({"druck": LAGER.bekannt(p), "pfad": p, "name": os.path.splitext(f)[0], "typ": f.rsplit(".", 1)[-1].lower().replace("stp", "step"), "ordner": os.path.relpath(wurzel, os.path.dirname(w)), "wurzel": w, "gr": s.st_size, "zeit": s.st_mtime})
    for g in gruppen(dat, e["favoriten"]):
        for d in g[1:]: d["kopie"] = g[0]["pfad"]
    ab = akte.lade(DATEN)
    for d in dat: d["id"] = akte.kurz(d["pfad"]); d.update(akte.lade_eintrag(ab, d["pfad"]))
    kat = set(ab["kategorien"]) | {x["kategorie"] for x in [*pro, *dat] if x.get("kategorie")}
    kat |= {" / ".join(k.split(" / ")[:n]) for k in kat for n in range(1, k.count(" / ") + 1)}
    return {"kategorien": sorted(kat, key=str.lower), "arten": akte.ARTEN, "status": akte.STATUS, "ergebnisse": akte.ERGEBNIS, "bett": druckdaten.bett(e["drucker"]), "geraet": mein_drucker(), "gesperrt": druckdaten.gesperrt(e["drucker"]), "zurueck": os.path.exists(os.path.join(DATEN, "_ablage", "vorher.json")), "projekte": sorted(pro, key=lambda p: -p["zeit"]), "dateien": sorted(dat, key=lambda d: -d["zeit"]), **e, "daten": DATEN}

def a_netz(q):
    p = modelldatei(q["pfad"])
    if p.lower().endswith((".step", ".stp")):
        r = KERN("bauen", {"doc": {"name": "", "params": [], "schritte": [{"id": "i", "typ": "import", "name": os.path.basename(p), "p": {"datei": p}}]}}, 120)
        if r["fehler"]: raise Fehler(r["fehler"]["i"])
        return {"koerper": r["koerper"]}
    import numpy as np; out = []; g = netzdatei.voll_3mf(p, True) if p.lower().endswith(".3mf") else {"teile": netzdatei.lade(p)}
    bett = druckdaten.bett(einst()["drucker"])[:2]
    if "platten" in g: netzdatei.auf_bett(g, bett, mein_drucker()["name"])
    for n, t in enumerate(g["teile"]):
        v = t["v"]; f = t["f"]; mal = t.get("mal")
        if mal is not None: o = np.argsort(mal, kind="stable"); f = f[o]; mal = mal[o]
        a = v[f]; vol = float(np.einsum("ij,ij->i", a[:, 0], np.cross(a[:, 1], a[:, 2])).sum() / 6)
        out.append({"name": t["name"], "farbe": t["farbe"], "rahmen": [*map(float, v.min(0)), *map(float, v.max(0))], "volumen": abs(vol), "dreiecke": len(f), **{k: t[k] for k in ("platte", "filament", "objekt", "instanz", "teil") if k in t}, **({"mal": [[int(x), int(y)] for x, y in zip(*np.unique(mal, return_counts=True))]} if mal is not None else {}),
                    "vb": base64.b64encode(v.astype("<f4").tobytes()).decode(), "fb": base64.b64encode(f.astype("<u4").tobytes()).decode()})
    return {"teile": out, "bett": bett, **{k: g[k] for k in ("platten", "filamente", "drucker", "fremd") if k in g}}

# ---------- Projekte ----------
psperre, schmutzig = threading.RLock(), {}                                  # schmutzig: Projekt -> Zeit der letzten Änderung des Nutzers
def pdatei(i, a=None):
    """projekt.json oder bei Skript-Projekten die Bearbeitung a (aufsatz/<a>.json)."""
    if not a: return os.path.join(projekt(i), "projekt.json")
    p = os.path.join(projekt(i), "aufsatz", str(a) + ".json")
    if not re.fullmatch(r"[\w\-]{1,60}", str(a)) or not os.path.exists(p): raise Fehler("Diese Bearbeitung gibt es nicht mehr")
    return p
def stand_von(i, a=None): return versionen.rev(projekt(i), pdatei(i, a))
def ruhig(i):
    if i in claude_chat.LAUF: raise Fehler("Claude arbeitet gerade an diesem Projekt. Bitte zuerst anhalten")
def sichern(i, text=None, wer="Du", erzwingen=False):
    """Version anlegen. Ohne Git oder bei einem Git-Fehler geht die Arbeit weiter, nur ohne neue Version."""
    schmutzig.pop(i, None)
    try: return versionen.sichern(projekt(i), text, wer, erzwingen)
    except (versionen.GitFehler, OSError) as e: print("Version:", e); return None
def dauersichern():
    """Sichert eigene Änderungen, sobald 45 Sekunden Ruhe ist."""
    while True:
        time.sleep(5)
        for i, t in list(schmutzig.items()):
            if time.time() - t > 45:
                try:
                    with psperre: sichern(i)
                except Exception: traceback.print_exc()
def alles_sichern():
    for i in list(schmutzig):
        try: sichern(i)
        except Fehler: pass

# Filamente: doc["filamente"] = [{profil, farbe}], doc["filament"] = {Körper: Nummer}. Körper ohne Angabe bekommen Filament 1.
def geraet(i=None):
    """Druckerprofil und Düsenart. Legt das Projekt eine eigene Düse fest, gilt sie statt der allgemeinen Einstellung."""
    e = einst(); p, f = e["drucker"], e["fluss"]; x = akte.info(os.path.join(DATEN, i)).get("duese") if i and i != ABLAGE else None
    if x:
        w = re.sub(r"[\d.]+ nozzle$", f"{x['mm']} nozzle", p)
        if w in [y["profil"] for d in druckdaten.drucker() for y in d["duesen"]]: p, f = w, x["fluss"]
    return p, f if f in druckdaten.arten(p) else "standard"
def filamentliste(L, drucker=None):
    P = druckdaten.katalog(drucker or einst()["drucker"]); r = []
    for x in L or []:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(x.get("farbe"))): raise Fehler("Farben als #RRGGBB angeben")
        if P and x.get("profil") not in P: raise Fehler(f"Das Filament „{x.get('profil')}“ kennt Bambu Studio für diesen Drucker nicht. filamente_lesen zeigt alle Namen")
        r.append({"profil": x["profil"], "farbe": x["farbe"].upper(), "name": str(x.get("name") or "")[:60]})
    return r
def filamente_in(doc):
    """Ergänzt die Filamentliste; ältere Projekte hatten nur eine Farbe je Körper."""
    if doc is None or doc.get("art") == "code": return doc
    alt = doc.pop("farben", None) or {}; F = doc.setdefault("filamente", []); Z = doc.setdefault("filament", {})
    for k, f in alt.items(): Z[k] = filament_nr(doc, f)
    if not F: x = einst()["rollen"][0]; F.append({"profil": x["profil"], "farbe": x["farbe"]})
    return doc
def filament_nr(doc, farbe, profil=None):
    F = doc["filamente"]; profil = profil or (F[0]["profil"] if F else einst()["rollen"][0]["profil"]); n = next((i for i, x in enumerate(F) if x["farbe"].upper() == farbe.upper() and x["profil"] == profil), None)
    if n is None: F.append({"profil": profil, "farbe": farbe.upper()}); n = len(F) - 1
    return n + 1
def doc_lies(i, a=None): return filamente_in(lies(pdatei(i, a)))
def a_filamente(q):
    """Alle Sorten, die Bambu Studio für den Drucker kennt, mit den Farben von Bambu Lab, dazu die eigenen Rollen."""
    d = q.get("drucker") or geraet(q.get("id"))[0]; N = druckdaten.farbnamen()
    return {"rollen": einst()["rollen"], "spulen": spulen_stand(d)["liste"], "sorten": [{"profil": k, "typ": v["typ"], "farben": N.get(k, [])} for k, v in druckdaten.katalog(d).items()]}
def a_ki_filamente(q):
    r = a_filamente(q); w = str(q.get("suche") or "").lower().split()
    return {"rollen_des_nutzers": r["rollen"] + [{k: x[k] for k in ("profil", "farbe", "rest") if x.get(k)} for x in r["spulen"] if x["profil"]], "sorten": [f"{s['profil']} ({s['typ']})" + (": " + ", ".join(f"{f['name']} {f['farbe']}" for f in s["farben"]) if w else "") for s in r["sorten"] if all(x in s["profil"].lower() for x in w)]}

# ---------- Filamentsammlung ----------
def spulen_stand(drucker=None):
    """Spulen aus dem Filamentmanager (letzter Abgleich mit dem Bambu-Konto) oder, ohne Konto, was in Bambu Studio zuletzt eingestellt war."""
    d = drucker or einst()["drucker"]; N = druckdaten.farbnamen(); r = {"quelle": "pc", "stand": 0, "liste": []}; konto = False
    if not konto: r["liste"] = [{"id": "", "marke": "", "typ": "", "name": n, "fid": "", "farbe": f, "farben": [f], "rest": 0, "gesamt": 0, "notiz": "", "drin": False, "geraet": ""} for n, f in druckdaten.zuletzt()]
    for x in r["liste"]:
        x["profil"] = druckdaten.zuordnen(d, x["name"], x["marke"], x["typ"], x["fid"]); x["farbname"] = next((f["name"] for f in N.get(x["profil"], []) if f["farbe"].upper() == x["farbe"]), "")
    return r
def a_spulen(q):
    """tu: abgleich, neu (profil, farbe, gewicht, notiz), aendern (spule, rest, notiz) oder weg (spule); ohne tu der letzte Stand."""
    tu = q.get("tu"); an = False; g = lambda k: min(20000, max(0, round(float(q.get(k) or 0))))
    return {**spulen_stand(), "konto": an}

def zweck(d): return "modell" if akte.info(d).get("zweck") == "modell" else "druck"
def paar(d): i = akte.info(d); return {"zweck": zweck(d), **{k: i[k] for k in ("vorlage", "druckversion") if i.get(k) and os.path.exists(os.path.join(DATEN, i[k], "projekt.json"))}}
def a_druckversion(q):
    """Kopie eines Modells zum Drucken, auf Wunsch in anderer Größe. Das Original bleibt, beide kennen einander."""
    d = projekt(q["id"]); f = float(q.get("faktor") or 1); da = paar(d).get("druckversion")
    if ist_code(q["id"]): raise Fehler("Skript-Projekte bekommen keine Kopie. Wechsle dort einfach in die Druckansicht")
    if da and not q.get("neu"): return {"id": da}
    if not 1e-4 <= f <= 1e4: raise Fehler("Diese Größe geht nicht")
    with psperre:
        n = a_duplizieren({"id": q["id"], "name": q["id"] + " (Druck)"})["id"]; akte.setze(projekt(n), {"zweck": "druck", "vorlage": q["id"]}); akte.setze(d, {"druckversion": n})
        if abs(f - 1) > 1e-6:
            j = lies(pdatei(n)); ids = {s["id"] for s in j["schritte"]}
            for k in q.get("koerper") or []:
                i = next(x for x in (f"massstab{z}" for z in range(1, 10000)) if x not in ids); ids.add(i); j["schritte"].append({"id": i, "typ": "verschieben", "name": "Druckgröße", "p": {"ziel": k, "s": f"{f:.6g}", "kopie": False, "x": "0", "y": "0", "z": "0", "rx": "0", "ry": "0", "rz": "0"}})
            schreib(pdatei(n), j); sichern(n, "Auf Druckgröße gebracht")
    return {"id": n}

FORMATE = {"stl", "3mf", "obj", "glb", "step"}
def a_speichern_als(q):
    """Projekt (doc, koerper) oder Modelldatei (pfad) in ein anderes Format, an den Ort, den der Nutzer im Dialog gewählt hat."""
    art, ziel = q["art"], os.path.abspath(q["ziel"]); quelle_ = modelldatei(q["pfad"]) if q.get("pfad") else None; e = "." + art
    if art not in FORMATE: raise Fehler("Dieses Format geht nicht")
    if not ziel.lower().endswith((e, ".stp") if art == "step" else e): ziel += e
    if not os.path.isdir(os.path.dirname(ziel)): raise Fehler("Den Zielordner gibt es nicht")
    if quelle_ and os.path.normcase(os.path.realpath(ziel)) == os.path.normcase(quelle_): raise Fehler("Das ist die geöffnete Datei selbst. Bitte einen anderen Namen wählen")
    typ = quelle_.lower().rsplit(".", 1)[-1].replace("stp", "step") if quelle_ else ""; tmp = ziel + ".neu" + e; r = {"hinweise": []}
    try:
        if typ == art: shutil.copyfile(quelle_, tmp)
        elif quelle_ and typ != "step":
            if art == "step": raise Fehler("Diese Datei ist ein Netz. Für STEP braucht es genaue Flächen")
            netzdatei.schreibe(tmp, art, netzdatei.lade(quelle_))
        else:
            doc = {"name": os.path.basename(quelle_), "params": [], "schritte": [{"id": "i", "typ": "import", "name": os.path.splitext(os.path.basename(quelle_))[0], "p": {"datei": quelle_}}]} if quelle_ else q["doc"]
            r = KERN("wandeln", {"doc": doc, "ordner": projekt(q["id"]) if not quelle_ else "", "koerper": None if quelle_ else q.get("koerper"), "art": art, "ziel": tmp}, 180)
        os.replace(tmp, ziel)
        if art == "obj" and os.path.exists(m := os.path.splitext(tmp)[0] + ".mtl"):                 # die Farben liegen bei OBJ in einer zweiten Datei
            z = os.path.splitext(ziel)[0] + ".mtl"; os.replace(m, z); t = open(ziel, encoding="utf-8").read().replace(os.path.basename(m), os.path.basename(z), 1); schreib(ziel, t.encode())
    finally: os.path.exists(tmp) and os.remove(tmp)
    return {"pfad": ziel, "hinweise": r["hinweise"]}

def a_neu(q):
    with psperre:
        n = frei(q["name"]); doc = {"name": n, "params": [], "schritte": [], "filamente": [], "filament": {}, **{k: v for k, v in (q.get("doc") or {}).items() if k in ("params", "schritte", "farben", "filamente", "filament")}}; filamente_in(doc)
        schreib(os.path.join(DATEN, n, "projekt.json"), doc); sichern(n); akte.setze(projekt(n), {k: q[k] for k in ("kategorie", "beschreibung", "zweck") if q.get(k)}); return {"id": n, "doc": doc, "rev": versionen.rev(projekt(n))}
def a_laden(q):
    if q.get("auf"):
        with psperre: return {"id": q["id"], "auf": q["auf"], "doc": doc_lies(q["id"], q["auf"]), "rev": stand_von(q["id"], q["auf"])}
    with psperre: f = pdatei(q["id"]); return {**paar(os.path.dirname(f)), "id": q["id"], "doc": filamente_in(lies(f)), "rev": versionen.rev(os.path.dirname(f)), "bild": os.path.exists(os.path.join(os.path.dirname(f), "vorschau.png")), "mw": mw_karte(os.path.dirname(f))}
def a_speichern(q):
    d = projekt(q["id"]); doc = q["doc"]; a = q.get("auf"); f = pdatei(q["id"], a)
    if not isinstance(doc.get("schritte"), list): raise Fehler("Unvollständiges Projekt, nicht gespeichert")
    with psperre:
        r = stand_von(q["id"], a); gleich = lies(f) == doc
        if not gleich:
            if q.get("basis") and q["basis"] != r: return {"konflikt": True}
            schreib(f, doc); schmutzig[q["id"]] = time.time(); r = stand_von(q["id"], a)
        if q.get("png") and not a:
            png = base64.b64decode(q["png"].split(",")[-1]); schreib(os.path.join(d, "vorschau.png"), png)
            if versionen.kopf(d) == r: versionen.bild_ablegen(d, r, png)
    return {"rev": r}
def a_umbenennen(q):
    with psperre:
        alt = projekt(q["id"]); ruhig(q["id"]); sichern(q["id"]); j = lies(os.path.join(alt, "projekt.json")); n = frei(q["name"]) if q["name"].lower() != q["id"].lower() else q["name"]
        projekt(n, False)
        if n != q["id"]: os.rename(alt, os.path.join(DATEN, n))
        for a, b in (("vorlage", "druckversion"), ("druckversion", "vorlage")):
            o = akte.info(projekt(n)).get(a)
            if o and os.path.exists(os.path.join(DATEN, o, "projekt.json")) and akte.info(projekt(o)).get(b) == q["id"]: akte.setze(projekt(o), {b: n})
        akte.projektname(DATEN, q["id"], n); j["name"] = n; schreib(os.path.join(DATEN, n, "projekt.json"), j); sichern(n, f"Umbenannt in „{n}“"); return {"id": n, "rev": versionen.rev(projekt(n))}
def a_duplizieren(q):
    with psperre:
        d = projekt(q["id"]); n = frei(q.get("name") or q["id"] + " Kopie"); shutil.copytree(d, os.path.join(DATEN, n), ignore=shutil.ignore_patterns("export", ".git", "bilder", "chat.json", "info.json"))
        j = lies(os.path.join(DATEN, n, "projekt.json")); akte.setze(projekt(n), {"kategorie": akte.info(d)["kategorie"], "beschreibung": akte.info(d)["beschreibung"], "zweck": zweck(d)}); j["name"] = n; schreib(os.path.join(DATEN, n, "projekt.json"), j); sichern(n, f"Kopie von „{q['id']}“"); return {"id": n}
def a_loeschen(q):
    with psperre:
        d = projekt(q["id"]); ruhig(q["id"]); sichern(q["id"]); os.makedirs(KORB, exist_ok=True); z = os.path.join(KORB, f"{q['id']} {datetime.datetime.now():%Y-%m-%d %H-%M-%S}"); os.rename(d, z); return {"ort": z}
def a_version(q):
    d = projekt(q["id"])
    with psperre:
        if q["art"] == "sichern": sichern(q["id"], str(q.get("notiz") or "").strip()[:200] or None, erzwingen=bool(q.get("notiz"))); q.get("notiz") and akte.marke(d, q["notiz"], q.get("text", ""), "Du", q.get("stufe", "klein"), q.get("reife"))
        elif q["art"] == "laden":
            sichern(q["id"])
            if ist_code(q["id"]): return code_zurueck(q["id"], q["version"], "Du")
            return {"doc": filamente_in(versionen.lade(d, q["version"]))}
        elif q["art"] == "marke": akte.aendere_marke(d, q["nr"], {k: q[k] for k in ("titel", "text", "reife") if k in q}); akte_neu(q["id"])
        elif q["id"] in schmutzig: sichern(q["id"])
        return {"stufen": akte.STUFEN, "reifen": akte.REIFE, "tests": [{k: e[k] for k in ("titel", "version", "ergebnis")} for e in akte.info(d)["eintraege"] if e["art"] == "testdruck"], **akte.stand(d), "versionen": akte.verlauf(d), "git": bool(versionen.git_da())}

# ---------- Claude ----------
VORGABEN = json.load(open(os.path.join(HIER, "vorgaben.json"), encoding="utf-8")); FREI, FREICODE, freinr = {}, set(), [0]
ABLAGE = "_ablage"
def als_text(v):
    """Zahlen als Text, wie die Oberfläche sie speichert. Mittelpunkte und Richtungen bleiben Zahlen."""
    if isinstance(v, list): return [als_text(x) for x in v]
    if isinstance(v, dict): return v if "m" in v or "rel" in v else {k: als_text(x) for k, x in v.items()}
    return v if isinstance(v, (bool, str)) or v is None else str(v)
def felder(typ, p):
    d = VORGABEN[typ]; kennt = {*d["vorgabe"], *(f["k"] for f in d["felder"]), *(("op", "ziel", "tief", "af") if d["grund"] else ())}; f = set(p) - kennt
    if f: raise Fehler(f"„{typ}“ kennt das Feld {', '.join(sorted(f))} nicht. Möglich: {', '.join(sorted(kennt))}")
    if typ == "import" and "datei" in p and not re.fullmatch(r"import/[^/\\:]+", str(p["datei"])): raise Fehler("Dateien zuerst mit datei_importieren ins Projekt holen")
    return {k: v if k == "n" and isinstance(v, list) else als_text(v) for k, v in p.items()}
def wende_an(doc, q, drucker=None):
    P, S = doc.setdefault("params", []), doc["schritte"]
    for x in q.get("params") or []:
        n = str(x["name"]); a = next((p for p in P if p["name"] == n), None)
        if x.get("loeschen"): P[:] = [p for p in P if p is not a]; continue
        if not re.fullmatch(r"[^\W\d]\w*", n): raise Fehler(f"„{n}“ geht nicht als Parametername")
        if a is None: a = {"name": n, "wert": "0", "notiz": ""}; P.append(a)
        for k in ("wert", "notiz"):
            if k in x: a[k] = str(x[k])
    for x in q.get("schritte") or []:
        i = str(x["id"]); n = next((k for k, s in enumerate(S) if s["id"] == i), None); tu = x["tu"]
        if tu == "hinzufuegen":
            if n is not None: raise Fehler(f"Den Schritt „{i}“ gibt es schon")
            if not re.fullmatch(r"\w{1,40}", i): raise Fehler(f"„{i}“ geht nicht als id (nur Buchstaben, Ziffern, _)")
            if x.get("typ") not in VORGABEN: raise Fehler(f"Den Typ „{x.get('typ')}“ gibt es nicht. Möglich: {', '.join(VORGABEN)}")
            v = VORGABEN[x["typ"]]; s = {"id": i, "typ": x["typ"], "name": str(x.get("name") or v["name"])[:80], "aktiv": x.get("aktiv", True), "p": {**json.loads(json.dumps(v["vorgabe"])), **({"op": "neu", "ziel": ""} if v["grund"] else {}), **felder(x["typ"], x.get("p") or {})}}
        elif n is None: raise Fehler(f"Den Schritt „{i}“ gibt es nicht. Vorhanden: {', '.join(s['id'] for s in S)}")
        elif tu == "loeschen": S.pop(n); continue
        elif tu == "aendern":
            s = S[n]; s["p"].update(felder(s["typ"], x.get("p") or {}))
            if "name" in x: s["name"] = str(x["name"])[:80]
            if "aktiv" in x: s["aktiv"] = bool(x["aktiv"])
            continue
        elif tu == "verschieben": s = S.pop(n)
        else: raise Fehler("Unbekannter Befehl " + str(tu))
        ort = len(S)
        if x.get("vor"):
            ort = next((k for k, t in enumerate(S) if t["id"] == x["vor"]), None)
            if ort is None: raise Fehler(f"Den Schritt „{x['vor']}“ gibt es nicht")
        S.insert(ort, s)
    filamente_in(doc)
    if q.get("filamente"): doc["filamente"] = [{k: x[k] for k in ("profil", "farbe")} for x in filamentliste(q["filamente"], drucker)]
    for k, v in (q.get("filament") or {}).items():
        if not isinstance(v, int) or not 1 <= v <= len(doc["filamente"]): raise Fehler(f"Filament {v} gibt es nicht. Vorhanden: 1 bis {len(doc['filamente'])}")
        doc["filament"][k] = v
    for k, v in (q.get("farben") or {}).items():
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)): raise Fehler("Farben als #RRGGBB angeben")
        F = doc["filamente"]; doc["filament"][k] = filament_nr(doc, v, F[min(doc["filament"].get(k, 1), len(F)) - 1]["profil"])
    doc["filament"] = {k: min(v, len(doc["filamente"])) for k, v in doc["filament"].items()}
    return doc
def rechne(i, doc): return KERN("bauen", {"id": i, "doc": doc, "ordner": projekt(i), "ohne_netz": True, "mit_doc": True}, 120)
def kurz(r):
    k = [{"id": x["id"], "name": x["name"], "masse": [round(x["rahmen"][j + 3] - x["rahmen"][j], 2) for j in range(3)], "rahmen": [round(v, 2) for v in x["rahmen"]], "cm3": round(x["volumen"] / 1000, 2), "art": x["art"], **({"stuecke": x["stuecke"]} if x["stuecke"] > 1 else {})} for x in r["koerper"]]
    return {"koerper": k, **({"fehler": r["fehler"]} if r["fehler"] else {}), **({"parameterfehler": r["paramfehler"]} if r["paramfehler"] else {})}
def codes(doc): return {s["p"].get("code", "") for s in doc["schritte"] if s["typ"] == "code"}
def frage_nutzer(i, art, text):
    if einst()["freigabe"] == "alle": return {"ja": True, "immer": False}     # Einstellung „Skripte und Code immer erlauben“, setzt nur der Nutzer
    with psperre: freinr[0] += 1; n = str(freinr[0]); f = FREI[n] = {"id": i, "art": art, "code": text, "da": threading.Event(), "ja": False, "immer": False}
    melde_alle({"art": "chat", "id": i}); f["da"].wait(600); FREI.pop(n, None); melde_alle({"art": "chat", "id": i}); return f
def freigabe(i, neu):
    """Code von Claude läuft erst, wenn der Nutzer ihn im Studio gelesen und erlaubt hat."""
    for c in neu:
        if (i, c) in FREICODE: continue
        if not frage_nutzer(i, "code", c)["ja"]: raise Fehler("Der Nutzer hat den Code nicht freigegeben. Ohne code-Schritt lösen oder nachfragen")
        FREICODE.add((i, c))
def a_freigeben(q):
    f = FREI.get(str(q["nr"]))
    if f: f["ja"] = q.get("ja") is True; f["immer"] = f["ja"] and q.get("immer") is True; f["da"].set()
    return {}
def ki_schreibe(i, mach, text, a=None):
    for _ in range(4):
        with psperre: sichern(i); alt = doc_lies(i, a); basis = stand_von(i, a)
        doc = mach(json.loads(json.dumps(alt))); freigabe(i, codes(doc) - codes(alt)); vor = rechne(i, alt); r = rechne(i, doc)
        f = {**{k: v for k, v in r["fehler"].items() if k not in vor["fehler"]}, **{k: v for k, v in r["paramfehler"].items() if k not in vor["paramfehler"]}}
        if f: raise Fehler("Nicht übernommen, das Projekt ist unverändert. " + "; ".join(f"{k}: {v}" for k, v in f.items()))
        with psperre:
            if stand_von(i, a) != basis: continue                 # der Nutzer hat inzwischen selbst etwas geändert: darauf neu anwenden
            schreib(pdatei(i, a), r["doc"]); sichern(i, text, "Claude")
        melde_alle({"art": "projekt", "id": i}); return kurz(r)
    raise Fehler("Das Projekt wird gerade vom Nutzer geändert. Bitte neu lesen und noch einmal versuchen")
def a_ki_lesen(q):
    doc = doc_lies(q["id"], q.get("auf")); r = rechne(q["id"], doc); d = r["doc"]
    return {"name": d["name"], "params": [{**p, **({"ergibt": r["werte"][p["name"]]} if p["name"] in r["werte"] else {})} for p in d["params"]], "schritte": [{k: v for k, v in s.items() if k != "aktiv" or not v} for s in d["schritte"]], "filamente": [{"nr": n + 1, **f} for n, f in enumerate(d.get("filamente", []))], "filament": d.get("filament", {}), **kurz(r)}
def a_ki_aendern(q): return {"uebernommen": True, **ki_schreibe(q["id"], lambda d: wende_an(d, q, geraet(q["id"])[0]), str(q.get("notiz") or "Änderung"), q.get("auf"))}
def a_ki_ansehen(q): return KERN("ansicht", {**q, "doc": doc_lies(q["id"], q.get("auf")), "ordner": projekt(q["id"])}, 120)
def a_ki_geometrie(q): return KERN("geometrie", {**q, "doc": doc_lies(q["id"], q.get("auf")), "ordner": projekt(q["id"])}, 60)
def material(q): D = {} if ist_code(q["id"]) and not q.get("auf") else doc_lies(q["id"], q.get("auf")); return druckdaten.typ(D["filamente"][0]["profil"], geraet(q["id"])[0]) if D.get("filamente") else einst()["material"]
def a_ki_pruefen(q):
    r = KERN("pruefen", {"doc": doc_lies(q["id"], q.get("auf")), "ordner": projekt(q["id"]), "material": material(q), **raum()}, 180)
    for k in r["koerper"]: k["lagen"] = k["lagen"][:3]
    return r
def a_ki_version(q): v = versionen.lade(projekt(q["id"]), q["version"]); return {"geladen": True, **ki_schreibe(q["id"], lambda d: {**v, "name": d["name"]}, "Früheren Stand geladen: " + next((x["text"] for x in versionen.liste(projekt(q["id"])) if x["id"].startswith(q["version"])), q["version"]))}
def a_ki_import(q):
    i = a_import({"id": q["id"], "pfad": q["pfad"]}); b = re.sub(r"\W+", "_", os.path.splitext(os.path.basename(i["datei"]))[0])[:24].strip("_").lower() or "teil"
    def mach(d):
        da = {s["id"] for s in d["schritte"]}; n = 1
        def neu():
            nonlocal n
            while f"{b}{n}" in da: n += 1
            da.add(f"{b}{n}"); return f"{b}{n}"
        teile = i["teile"] if len(i["teile"]) <= 40 else [{"name": "Alle Teile", "farbe": None}]; ein = len(teile) == 1
        ids = [neu() for _ in teile]; filamente_in(d); ist = {t["farbe"].upper() for t in teile if t["farbe"]}
        for k, t in zip(ids, teile):
            if len(ist) > 1 and re.fullmatch(r"#[0-9a-fA-F]{6}", t["farbe"] or ""): d["filament"][k] = filament_nr(d, t["farbe"], t.get("profil"))      # einfarbige Dateien nehmen das Filament des Projekts
        return wende_an(d, {"schritte": [{"tu": "hinzufuegen", "id": k, "typ": "import", "name": t["name"], "p": {"datei": i["datei"], "teil": "" if ein else str(j)}} for j, (k, t) in enumerate(zip(ids, teile))]})
    return ki_schreibe(q["id"], mach, "Importiert: " + os.path.basename(i["datei"]))
def a_ki_export(q):
    doc = doc_lies(q["id"], q.get("auf")); r = rechne(q["id"], doc)
    e = a_export({"id": q["id"], "auf": q.get("auf"), "doc": doc, "mf3": True, "testdruck": q.get("testdruck"), "titel": q.get("titel"), "zusammen": q.get("zusammen"), "koerper": [{"id": k["id"], "lage": "x+y+z" if q.get("lage") == "gebaut" else "auto"} for k in r["koerper"]]})
    try: s = a_slicen({"pfad": e["mf3"], "platten": e["platten"]})["platten"]
    except Fehler as x: s = str(x)
    return {"ordner": e["ordner"], "dateien": [os.path.basename(d) for d in e["dateien"]], "hinweise": e["hinweise"], "slicen": s}

# ---------- Skript-Projekte: Python-Generatoren im Ordner quelle/ ----------
def ist_code(i): return (lies(pdatei(i)) or {}).get("art") == "code"
def quelle(i):
    if not ist_code(i): raise Fehler("Das geht nur in Skript-Projekten")
    return os.path.join(projekt(i), "quelle")
def in_quelle(i, p):
    q = os.path.realpath(quelle(i)); r = os.path.realpath(os.path.join(q, str(p)))
    if os.path.commonpath([os.path.normcase(q), os.path.normcase(r)]) != os.path.normcase(q) or not os.path.exists(r): raise Fehler(f"„{p}“ gibt es in diesem Projekt nicht")
    return r
DOKU = (".md", ".txt", ".jpg", ".jpeg", ".png", ".webp")
def a_dateien(q):
    """Modelle und Dokumente eines Skript-Projekts. Zwischenteile (STL neben einer 3MF) sind als solche markiert."""
    w = quelle(q["id"]); out = []
    for o, dirs, files in os.walk(w):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_")) and d != "__pycache__"]; mf = any(f.lower().endswith(".3mf") for f in files)
        for f in files:
            p = os.path.join(o, f); e = os.path.splitext(f)[1].lower()
            if e in ENDUNG or e in DOKU: s = os.stat(p); out.append({"pfad": p, "rel": os.path.relpath(p, w).replace("\\", "/"), "name": f, "typ": e[1:], "zeit": s.st_mtime, "gr": s.st_size, "teil": e == ".stl" and (mf or f.endswith("_vorschau.stl") or os.path.basename(o) == "stl"), "doku": e in DOKU})
    out.sort(key=lambda d: -d["zeit"])
    if q.get("start"): einteilen(projekt(q["id"]), out)
    return {"bearbeitungen": bearbeitungen(q["id"]), "dateien": out, "start": haupt(projekt(q["id"])) if q.get("start") and mw_karte(projekt(q["id"])) else ""}
def einteilen(d, L):
    """Fach je Modelldatei: modell (aktuell), test (offen oder neuester Testdruck), vorlage oder alt (gehört zu einer früheren Version). Setzt fach und version."""
    i = akte.info(d); w = os.path.join(d, "quelle"); M = sorted(((v["zeit"], v["marke"]["nr"]) for v in akte.verlauf(d) if "marke" in v)); punkt = any("." in n for _, n in M); fest = i.get("fach") or {}
    def num(t):
        z = [int(x) for x in re.findall(r"\d+", t or "")][:3]
        return tuple(([0] + z if punkt and len(z) == 1 else z) + [0] * 3)[:3] if z else None
    E = {}
    for e in i["eintraege"]:
        if e["datei"]: E[os.path.normcase(os.path.realpath(os.path.join(d, e["datei"])))] = e
    nr = {num(n): n for _, n in M}; jetzt = num(M[-1][1]) if M else None; X = [x for x in L if not x["doku"] and not x["teil"]]
    for x in X:
        e = x["e"] = E.get(os.path.normcase(os.path.realpath(x["pfad"]))) or {}; o = x["rel"].lower().split("/")[:-1]; p = next((t for t in reversed(o) if re.fullmatch(r"v\d+(\.\d+)*", t)), "")
        n = e.get("version") or p or next((n for z, n in M if z >= x["zeit"]), ""); x["n"] = num(n); x["ordner"] = bool(p); x["version"] = nr.get(x["n"], n)
        x["art"] = "test" if e.get("art") == "testdruck" or not e and (any(t in ("test", "tests") for t in o) or re.match(r"test", x["name"], re.I)) else "druck" if e.get("art") in ("druckdatei", "modell") else "vorlage" if e.get("art") == "referenz" or any(t in ("original", "quellen", "uebernommen", "vorlagen") for t in o) else ""
        x["kern"] = {re.sub(r"\W*\bv?\d+(\.\d+)*\b", "", t.lower().replace("_", " ")).strip() for t in (os.path.splitext(x["name"])[0], e.get("titel") or "") if t}
    D = [x for x in X if x["art"] == "druck"]; ob = lambda l: max((x["n"] for x in l if x["n"]), default=None); hoch, th = ob(D), ob([x for x in X if x["art"] == "test"]); rest = ob([x for x in X if not x["art"]])
    for x in X:
        n = x["n"]
        if x["art"] == "vorlage": f = "vorlage"
        elif x["art"] == "test": f = "alt" if x["e"].get("ergebnis") == "entfaellt" or n and n != th and x["e"].get("ergebnis") != "offen" else "test"
        elif x["art"] == "druck": f = "alt" if n and n < hoch and (x["ordner"] or any(y["n"] and y["n"] > n and y["kern"] & x["kern"] for y in D)) else "modell"
        else: f = "modell" if not n or n == jetzt or not D and n == rest else "alt"
        x["fach"] = f
    if not any(x["fach"] == "modell" for x in X):                              # nur Heruntergeladenes: das sind die Modelle
        for x in X:
            if x["fach"] == "vorlage": x["fach"] = "modell"
    for x in X:
        z = fest.get(x["rel"])
        if z: x["fach"] = "alt" if z == "alt" else "test" if x["art"] == "test" else "modell"
    zu = lambda r: r.rpartition("/")[0]; auf = {zu(x["rel"]) for x in X if x["fach"] != "alt"}; alle = {zu(x["rel"]) for x in X}
    for x in L:
        if x["teil"]: o = zu(x["rel"]); o = o if o in alle else zu(o); x["fach"] = "alt" if o in alle and o not in auf else "teil"; x["version"] = next((y["version"] for y in X if zu(y["rel"]) == o), "")
    for x in X:
        for k in ("e", "n", "ordner", "art", "kern"): del x[k]
def a_modell_fach(q):
    """Von Hand: Datei zu den aktuellen Modellen oder in die Versionshistorie legen."""
    d = projekt(q["id"]); r = os.path.relpath(projektdatei(q["id"], q["datei"]), os.path.realpath(quelle(q["id"]))).replace("\\", "/")
    if q["fach"] not in ("jetzt", "alt"): raise Fehler("Unbekanntes Fach")
    with akte.schloss: i = akte.info(d); i["fach"] = {**(i.get("fach") or {}), r: q["fach"]}; akte._schreib(os.path.join(d, "info.json"), i)
    return {}
FEST = ("claude.md", "historie.md", "frueherer_chat.md")               # daraus kennt Claude das Projekt
def projektdatei(i, r):
    """Modell, Bild oder Notiz eines Skript-Projekts, die der Nutzer umbenennen oder löschen darf."""
    p = in_quelle(i, r)
    if not p.lower().endswith((*ENDUNG, *DOKU)) or not os.path.isfile(p): raise Fehler("Diese Datei lässt sich hier nicht bearbeiten")
    if os.path.basename(p).lower() in FEST: raise Fehler("Diese Notiz braucht Claude für das Projekt. Den Text kannst du ändern")
    return p
def a_modell_umbenennen(q):
    """Datei eines Skript-Projekts umbenennen. Die Akte zieht mit."""
    i = q["id"]; ruhig(i); d = projekt(i); w = os.path.realpath(quelle(i)); p = projektdatei(i, q["datei"]); b, e = os.path.splitext(os.path.basename(p)); n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(q["name"])).strip(" .")
    if n.lower().endswith(e.lower()): n = n[:-len(e)].strip(" .")
    if not n: raise Fehler("Der Name fehlt")
    z = os.path.join(os.path.dirname(p), n[:120] + e); rel = lambda x: os.path.relpath(x, w).replace("\\", "/")
    if z == p: return {"pfad": p}
    if os.path.exists(z) and os.path.normcase(z) != os.path.normcase(p): raise Fehler("Eine Datei mit diesem Namen gibt es schon")
    try: os.rename(p, z)
    except OSError: raise Fehler("Die Datei ist gerade geöffnet. Schließe sie zuerst, zum Beispiel in Bambu Studio")
    with akte.schloss:
        for x in akte.info(d)["eintraege"]:
            if x["datei"] and os.path.normcase(os.path.realpath(os.path.join(d, x["datei"]))) == os.path.normcase(p): akte.eintrag(d, {"id": x["id"], "datei": z}, akte_datei(d))
        j = akte.info(d)
        if rel(p) in (j.get("fach") or {}): j["fach"][rel(z)] = j["fach"].pop(rel(p)); akte._schreib(os.path.join(d, "info.json"), j)
    with psperre:                                                             # Bearbeitungen hängen an der Datei
        for b in bearbeitungen(i):
            x = lies(pdatei(i, b["id"])); hin = {"quelle/" + rel(p): "quelle/" + rel(z)}; neu = json.loads(json.dumps(x))
            if x.get("quelle") == rel(p): neu["quelle"] = rel(z)
            for s in neu["schritte"]:
                if s["typ"] == "import": s["p"]["datei"] = hin.get(s["p"].get("datei"), s["p"].get("datei"))
            if neu != x: schreib(pdatei(i, b["id"]), neu); schmutzig[i] = time.time()
    akte_neu(i); return {"pfad": z}
def a_datei_umbenennen(q):
    """Einzelne Datei der Übersicht umbenennen. Einordnung und Favorit ziehen mit."""
    p = modelldatei(q["pfad"]); b, e = os.path.splitext(os.path.basename(p)); n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(q["name"])).strip(" .")
    if os.path.normcase(p).startswith(os.path.normcase(os.path.realpath(DATEN)) + os.sep): raise Fehler("Diese Datei gehört zu einem Projekt. Benenne sie dort um")
    if n.lower().endswith(e.lower()): n = n[:-len(e)].strip(" .")
    if not n: raise Fehler("Der Name fehlt")
    z = os.path.join(os.path.dirname(p), n[:150] + e)
    if os.path.exists(z) and os.path.normcase(z) != os.path.normcase(p): raise Fehler("Eine Datei mit diesem Namen gibt es schon")
    try: os.rename(p, z)
    except OSError: raise Fehler("Die Datei ist gerade geöffnet. Schließe sie zuerst, zum Beispiel in Bambu Studio")
    akte.umbenannt(DATEN, q["pfad"], z); x = einst()
    if any(os.path.normcase(f) == os.path.normcase(q["pfad"]) for f in x["favoriten"]): x["favoriten"] = [z if os.path.normcase(f) == os.path.normcase(q["pfad"]) else f for f in x["favoriten"]]; schreib(EINST, x)
    return {"pfad": z}
def a_modell_duplizieren(q):
    ruhig(q["id"]); p = projektdatei(q["id"], q["datei"]); b, e = os.path.splitext(p); n = 1
    while os.path.exists(z := f"{b} Kopie{f' {n}' if n > 1 else ''}{e}"): n += 1
    shutil.copy2(p, z); os.utime(z); return {"pfad": z}
def a_modell_entfernen(q):
    """Einzelne Modelldateien eines Skript-Projekts in den Windows-Papierkorb. Mit pruefe=true nur melden, welche Skripte die Dateien nennen.
    Einträge der Akte verschwinden mit, außer sie halten Testergebnisse oder Notizen fest."""
    i = q["id"]; d = projekt(i); w = quelle(i); P = [projektdatei(i, r) for r in dict.fromkeys(q["dateien"])]
    if q.get("pruefe"):
        n = {os.path.basename(p).lower() for p in P}; S = set()
        for o, dirs, files in os.walk(w):
            dirs[:] = [x for x in dirs if not x.startswith((".", "_"))]
            for f in files:
                if f.lower().endswith((".py", ".json")):
                    with open(os.path.join(o, f), encoding="utf-8", errors="ignore") as h: t = h.read().lower()
                    if any(x in t for x in n): S.add(os.path.relpath(os.path.join(o, f), w).replace("\\", "/"))
        S |= {f"Bearbeitung „{b['name']}“" for b in bearbeitungen(i) if any(b["quelle"].lower() == os.path.relpath(p, os.path.realpath(w)).replace("\\", "/").lower() for p in P)}
        return {"skripte": sorted(S)}
    ruhig(i); ok, nicht = [], []
    for p in P:
        try:
            if p.lower().endswith(".3mf"): LAGER.rechne(p, [])
            in_papierkorb(p); ok.append(os.path.relpath(p, os.path.realpath(w)).replace("\\", "/"))
        except (Fehler, OSError) as x: nicht.append({"name": os.path.basename(p), "grund": str(x)})
    weg = {os.path.normcase(os.path.realpath(os.path.join(w, r))) for r in ok}
    with akte.schloss:
        for e in list(akte.info(d)["eintraege"]):
            if e["datei"] and os.path.normcase(os.path.realpath(os.path.join(d, e["datei"]))) in weg and e["art"] != "testdruck" and e["notiz"] in ("", "Heruntergeladen"): akte.eintrag(d, {"id": e["id"], "loeschen": True})
    akte_neu(i); return {"ok": len(ok), "nicht": nicht}
def a_dokument(q):
    p = erlaubt(q["pfad"])
    if not p.lower().endswith((".md", ".txt")): raise Fehler("Das ist kein Textdokument")
    return {"text": open(p, encoding="utf-8", errors="replace").read()[:2_000_000]}
def a_dokument_schreiben(q):
    """Text einer Notiz im Projekt ändern. alt ist der Text, den der Nutzer vor sich hatte."""
    i = q["id"]; ruhig(i); p = os.path.realpath(q["pfad"]); d = os.path.realpath(projekt(i))
    if not os.path.normcase(p).startswith(os.path.normcase(d) + os.sep) or not p.lower().endswith((".md", ".txt")) or not os.path.isfile(p): raise Fehler("Diese Datei lässt sich hier nicht ändern")
    with open(p, encoding="utf-8", errors="replace") as f: jetzt = f.read()
    if jetzt != q["alt"]: raise Fehler("Die Notiz hat sich inzwischen geändert. Öffne sie noch einmal")
    schreib(p, str(q["text"])[:2_000_000].encode()); schmutzig[i] = time.time(); return {}
def code_zurueck(i, v, wer):
    d = projekt(i); t = next((x for x in akte.verlauf(d) if x["id"].startswith(v)), None)
    if not t: raise Fehler("Die Version gibt es nicht")
    with psperre: versionen.hole_quelle(d, t["id"]); m = t.get("marke"); sichern(i, "Zurück zu " + (f"{m['nr']} – {m['titel']}" if m else t["text"]), wer, True)
    melde_alle({"art": "projekt", "id": i}); return {"geladen": True, "hinweis": "Skripte, Notizen und Bearbeitungen sind zurückgesetzt. Druckdateien entstehen erst beim nächsten Bauen neu"}
def skript_lauf(i, s, arg, ordner):
    """Startet ein Python-Skript des Projekts ohne Shell und merkt sich gelungene Läufe, damit der Nutzer selbst neu bauen kann."""
    w = quelle(i); s = str(s).replace("\\", "/"); arg = [str(x) for x in arg or []][:40]; wo = in_quelle(i, ordner or "."); dr, fl = geraet(i); fest = bool(akte.info(projekt(i)).get("duese"))
    if s == "ausgabe.py": p = os.path.join(WERKZEUG, s) if (dr, fl, fest) == (X2D, "standard", False) else os.path.join(HIER, "ausgabe_drucker.py")
    else: p = in_quelle(i, s)
    if not p.endswith(".py"): raise Fehler("Nur Python-Skripte")
    e = claude_chat.umgebung(); e["MPLBACKEND"] = "Agg"; e["STUDIO_DRUCKER"] = dr; e["STUDIO_FLUSS"] = fl; e["STUDIO_DUESE_FEST"] = "1" if fest else ""; z = time.time()
    with psperre:
        if i in SKRIPT: raise Fehler("In diesem Projekt läuft schon ein Skript")
        x = SKRIPT[i] = subprocess.Popen([PY, p, *arg], cwd=wo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=e, creationflags=claude_chat.LEISE)
    try: aus = x.communicate(timeout=840)[0]
    except subprocess.TimeoutExpired: claude_chat._ende(x); aus = x.communicate()[0] + "\nNach 14 Minuten abgebrochen".encode()
    finally: SKRIPT.pop(i, None)
    if x.returncode == 0 and any(d["zeit"] >= z - 1 for d in a_dateien({"id": i})["dateien"] if not d["doku"]):      # reine Messungen zählen nicht
        l = {"skript": s, "argumente": arg, "ordner": os.path.relpath(wo, os.path.realpath(w)).replace("\\", "/")}
        with akte.schloss: j = akte.info(projekt(i)); j["laeufe"] = [y for y in j.get("laeufe") or [] if y != l][-7:] + [l]; j["gebaut"] = time.time(); akte._schreib(os.path.join(projekt(i), "info.json"), j)
    neu = [d["rel"] for d in a_dateien({"id": i})["dateien"] if d["zeit"] >= z - 1 and not d["teil"]][:40]; t = aus.decode("utf-8", "replace")
    return {"ergebnis": x.returncode, "ausgabe": t if len(t) < 14000 else t[:3000] + "\n…\n" + t[-11000:], "neue_dateien": neu, "sekunden": round(time.time() - z)}
def a_ki_skript(q):
    """Claude startet ein Skript. Der Nutzer erlaubt das einmal oder dauerhaft je Projekt."""
    i = q["id"]; s = str(q["skript"]).replace("\\", "/"); arg = [str(x) for x in q.get("argumente") or []][:40]; quelle(i); in_quelle(i, q.get("ordner") or ".")
    if s != "ausgabe.py": in_quelle(i, s)
    if not s.endswith(".py"): raise Fehler("Nur Python-Skripte")
    if not akte.info(projekt(i))["skripte"]:
        f = frage_nutzer(i, "skript", " ".join(["python", s, *arg]))
        if not f["ja"]: raise Fehler("Der Nutzer hat das Skript nicht erlaubt. Frag nach, was er möchte")
        if f["immer"]: akte.setze(projekt(i), {"skripte": True})
    r = skript_lauf(i, s, arg, q.get("ordner")); melde_alle({"art": "projekt", "id": i}); b = auf_pruefen(i) if r["ergebnis"] == 0 else []
    return {**r, **({"bearbeitungen_des_nutzers": b} if b else {})}

# ---------- Selbst weiterbauen in Skript-Projekten ----------
# Eine Bearbeitung liegt in aufsatz/<id>.json: gewöhnliche Bauschritte, deren erste die Modelldatei des Skripts laden. Läuft das Skript neu, gelten die Schritte für die neue Form.
def bearbeitungen(i):
    o = os.path.join(projekt(i), "aufsatz"); out = []
    for f in sorted(os.listdir(o)) if os.path.isdir(o) else []:
        j = lies(os.path.join(o, f)) if f.endswith(".json") else None
        if j and isinstance(j.get("schritte"), list): out.append({"id": f[:-5], "name": j["name"], "quelle": j.get("quelle", ""), "schritte": sum(s["typ"] != "import" for s in j["schritte"]), "fehlt": not os.path.isfile(os.path.join(projekt(i), "quelle", j.get("quelle", "")))})
    return out
def auf_pruefen(i):
    """Passen die Schritte noch auf die neu gebauten Teile?"""
    out = []
    for b in bearbeitungen(i):
        try: f = rechne(i, doc_lies(i, b["id"]))["fehler"]
        except Fehler as x: f = {"": str(x)}
        out.append({"bearbeitung": b["id"], "name": b["name"], "passt": not f, **({"fehler": f} if f else {})})
    return out
def a_auf_pruefen(q): return {"bearbeitungen": auf_pruefen(q["id"])}
glatt = lambda n: re.sub(r"(?i)\.(stl|step|stp|obj|3mf)$", "", n).replace("+", " ").strip()
def zwillinge(i, p, teile):
    """Zu Netz-Teilen die gleichnamige STEP-Datei mit gleichem Volumen: Nur daran lassen sich Kanten runden und Flächen aushöhlen. {Nummer: (Pfad, Rahmen)}"""
    S = {}
    for o, dirs, files in os.walk(os.path.dirname(p)):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_"))]
        for f in files:
            if f.lower().endswith((".step", ".stp")): S.setdefault(glatt(f).lower(), os.path.join(o, f))
    k = {n: S[glatt(t["name"]).lower()] for n, t in enumerate(teile) if glatt(t["name"]).lower() in S}; out = {}
    if not k: return out
    try: K = {x["id"]: x for x in KERN("bauen", {"doc": {"params": [], "schritte": [{"id": f"t{n}", "typ": "import", "name": "", "p": {"datei": s}} for n, s in k.items()]}, "ohne_netz": True}, 120)["koerper"]}
    except Fehler: return out
    import numpy as np
    for n, s in k.items():
        a = teile[n]["v"][teile[n]["f"]]; v = abs(float(np.einsum("ij,ij->i", a[:, 0], np.cross(a[:, 1], a[:, 2])).sum() / 6)); x = K.get(f"t{n}")
        if x and abs(x["volumen"] - v) < .02 * v + .5: out[n] = (s, x["rahmen"])
    return out
def a_aufsatz(q):
    """Bearbeitung zu einer Modelldatei öffnen oder anlegen. teile: nur diese Teile der Datei (Nummern)."""
    i = q["id"]; w = os.path.realpath(quelle(i)); p = in_quelle(i, q["datei"]); rel = os.path.relpath(p, w).replace("\\", "/")
    if not p.lower().endswith(ENDUNG): raise Fehler("Bearbeiten lassen sich nur Modelle")
    da = next((b["id"] for b in bearbeitungen(i) if b["quelle"].lower() == rel.lower()), None); doc = doc_lies(i, da) if da else None
    if da and not q.get("teile"): return a_laden({"id": i, "auf": da})
    step = p.lower().endswith((".step", ".stp")); T = [{"name": glatt(os.path.basename(p)), "farbe": None}] if step else netzdatei.voll_3mf(p)["teile"] if p.lower().endswith(".3mf") else netzdatei.lade(p)
    nur = [int(n) for n in q.get("teile") or range(len(T)) if 0 <= int(n) < len(T)]; hat = {(s["p"].get("tn"), s["p"].get("teil")) for s in doc["schritte"] if s["typ"] == "import"} if doc else set()
    if len(nur) > 40: raise Fehler("Das sind sehr viele Teile auf einmal. Bitte zuerst in der Ansicht ein Teil anklicken")
    nur = [n for n in nur if (T[n]["name"], str(n)) not in hat]
    if da and not nur: return a_laden({"id": i, "auf": da})
    Z = {} if step else zwillinge(i, p, T); einzeln = len(T) == 1; K = druckdaten.katalog(geraet(i)[0])
    if not doc: doc = {"name": glatt(os.path.basename(p)), "art": "aufsatz", "quelle": rel, "params": [], "schritte": [], "filamente": [], "filament": {}}
    if not einzeln:
        import numpy as np
        def luft(v): lo, hi = v.min(0), v.max(0); r = np.maximum(4, (hi - lo) * .1) * (1, 1, 0); return np.array([lo - r, hi + r])  # Das Skript kann die Teile später größer bauen
        R = [luft(T[n]["v"]) for n in nur]; lage = [[float(a[0]), float(a[1])] for a in netzdatei.anordnen([{**T[n], "v": v} for n, v in zip(nur, R)], druckdaten.bett(einst()["drucker"])[0])]
        if doc:  # Neue Teile rechts neben die vorhandenen
            try: rechts = max((k["rahmen"][3] for k in rechne(i, doc)["koerper"]), default=None)
            except Fehler: rechts = None
            if rechts is not None:
                links = min(float(v[0][0]) + l[0] for v, l in zip(R, lage))
                for l in lage: l[0] += rechts + 4 - links
    ids = {s["id"] for s in doc["schritte"]}; namen = {s["name"] for s in doc["schritte"]}; prof = {}
    if p.lower().endswith(".3mf"): prof = {x["nr"]: x for x in netzdatei.voll_3mf(p)["filamente"]}
    if not doc["filamente"]:
        erst = prof.get(T[nur[0]].get("filament"), {}); doc["filamente"] = [{"profil": erst["profil"], "farbe": erst["farbe"].upper()}] if erst.get("profil") in K and re.fullmatch(r"#[0-9a-fA-F]{6}", erst.get("farbe") or "") else []
    filamente_in(doc)
    for k, n in enumerate(nur):
        t = T[n]; s, r = Z.get(n, (p, None)); m = 1; name = glatt(t["name"]) or doc["name"]; nn = name
        while nn in namen: m += 1; nn = f"{name} {m}"
        b = re.sub(r"\W+", "_", nn).strip("_").lower()[:30] or "teil"; m = 1; x = b
        while x in ids: m += 1; x = f"{b}_{m}"
        ids.add(x); namen.add(nn); f = {"datei": "quelle/" + os.path.relpath(s, w).replace("\\", "/"), "op": "neu", "ziel": ""}
        if not step and n not in Z: f.update(teil="" if einzeln else str(n), tn=t["name"])
        elif not einzeln: f.update(tn=t["name"], teil=str(n))
        if not einzeln: v = t["v"]; lo, hi = v.min(0), v.max(0); f.update(mitte=True, x=f"{(lo[0] + hi[0]) / 2 + lage[k][0]:.3f}".rstrip("0").rstrip("."), y=f"{(lo[1] + hi[1]) / 2 + lage[k][1]:.3f}".rstrip("0").rstrip("."))
        doc["schritte"].append({"id": x, "typ": "import", "name": nn[:80], "aktiv": True, "p": {**VORGABEN["import"]["vorgabe"], **f}})
        if (y := prof.get(t.get("filament"), {})).get("profil") in K and re.fullmatch(r"#[0-9a-fA-F]{6}", y.get("farbe") or ""): doc["filament"][x] = filament_nr(doc, y["farbe"], y["profil"])
    with psperre:
        if not da:
            b = re.sub(r"\W+", "_", doc["name"]).strip("_").lower()[:50] or "teil"; da, m = b, 1
            while os.path.exists(os.path.join(projekt(i), "aufsatz", da + ".json")): m += 1; da = f"{b}_{m}"
        schreib(os.path.join(projekt(i), "aufsatz", da + ".json"), doc); schmutzig[i] = time.time()
    return a_laden({"id": i, "auf": da})
def a_aufsatz_weg(q):
    """Bearbeitung löschen. Die Versionen des Projekts behalten sie."""
    i = q["id"]
    with psperre: p = pdatei(i, q["auf"]); n = lies(p)["name"]; sichern(i); os.remove(p); sichern(i, f"Bearbeitung „{n}“ gelöscht", q.get("wer", "Du"))
    melde_alle({"art": "projekt", "id": i, "auf": q["auf"]}); return {}
def a_ki_bearbeitungen(q): return {"bearbeitungen": [{("eigene_schritte" if k == "schritte" else k): v for k, v in b.items()} for b in bearbeitungen(q["id"])]}
def a_ki_bearbeiten(q): r = a_aufsatz({"id": q["id"], "datei": q["datei"]}); melde_alle({"art": "projekt", "id": q["id"]}); return {"bearbeitung": r["auf"], **a_ki_lesen({"id": q["id"], "auf": r["auf"]})}
# Maße aus den Skripten
def bauplan(i):
    """Die Läufe, mit denen das Projekt zuletzt gebaut wurde: ein Generator und was danach die Druckdatei schreibt."""
    L = []
    for l in akte.info(projekt(i)).get("laeufe") or []:
        try: l["skript"] == "ausgabe.py" or in_quelle(i, l["skript"]); in_quelle(i, l["ordner"])
        except Fehler: continue
        L.append(l)
    n = next((k for k in range(len(L) - 1, -1, -1) if L[k]["skript"] != "ausgabe.py"), None)
    if n is not None: return [L[n], *[l for l in L[n + 1:]]]
    return [{"skript": "bauen.py", "argumente": [], "ordner": "."}] if os.path.isfile(os.path.join(quelle(i), "bauen.py")) else []
def a_masse(q):
    """Benannte Maße der Skripte, die gerade gelten: die im obersten Ordner und die zuletzt gestarteten."""
    i = q["id"]; w = quelle(i); P = bauplan(i); L = [f for f in sorted(os.listdir(w)) if f.endswith(".py")]; L += [l["skript"] for l in P if l["skript"] not in (*L, "ausgabe.py")]; out = []
    for s in L[:40]:
        try: m = skriptmass.lies(open(os.path.join(w, s), "rb").read())
        except OSError: continue
        if m: out.append({"skript": s, "masse": m[:120]})
    gebaut = akte.info(projekt(i)).get("gebaut") or max((d["zeit"] for d in a_dateien({"id": i})["dateien"] if not d["doku"]), default=time.time())      # neuer geändert: neu bauen
    return {"skripte": out, "bauen": [l["skript"] for l in P], "laeuft": i in SKRIPT, "offen": any(os.path.getmtime(os.path.join(w, x["skript"])) > gebaut for x in out)}
def a_mass_setzen(q):
    i = q["id"]; ruhig(i); p = in_quelle(i, q["skript"])
    if i in SKRIPT: raise Fehler("Gerade wird neu gebaut. Bitte kurz warten")
    if not p.endswith(".py"): raise Fehler("Nur Python-Skripte")
    with psperre:
        roh = open(p, "rb").read(); alt = next((m["wert"] for m in skriptmass.lies(roh) if m["name"] == q["name"]), None)
        if alt != q["alt"]: raise Fehler("Das Skript hat sich inzwischen geändert. Bitte noch einmal eingeben")
        neu = skriptmass.setze(roh, q["name"], q["wert"])
        if neu != roh:
            sichern(i); schreib(p, neu); sichern(i, f"{q['name']} {alt} → {next(m['wert'] for m in skriptmass.lies(neu) if m['name'] == q['name'])}")
    return a_masse(q)
def a_neu_bauen(q):
    """Der Nutzer baut selbst neu: dieselben Skripte wie beim letzten Mal."""
    i = q["id"]; ruhig(i); P = bauplan(i); r = None
    if not P: raise Fehler("Das Studio weiß noch nicht, welches Skript hier baut. Bitte Claude, einmal neu zu bauen")
    for l in P:
        r = skript_lauf(i, l["skript"], l["argumente"], l["ordner"])
        if r["ergebnis"]: break
    melde_alle({"art": "projekt", "id": i}); return {"gut": r["ergebnis"] == 0, "skript": l["skript"], "ausgabe": r["ausgabe"][-6000:], "neue_dateien": r["neue_dateien"], "bearbeitungen": auf_pruefen(i) if r["ergebnis"] == 0 else []}
# Andere Projekte: Claude darf sie lesen und Teile daraus holen, ändern kann es nur das eigene
LESBAR = (".py", ".md", ".txt", ".json", ".toml", ".csv", ".yaml", ".yml", ".scad")
def a_ki_projekte(q):
    w = str(q.get("suche") or "").lower().split(); out = []
    for n in sorted(os.listdir(DATEN)):
        d = os.path.join(DATEN, n)
        if n.startswith(("_", ".")) or n == q.get("id") or not os.path.exists(os.path.join(d, "projekt.json")): continue
        i = akte.info(d); m = i.get("mw") or {}; x = {"projekt": n, "art": "Heruntergeladenes Modell" if m else "Skript-Projekt" if ist_code(n) else "Studio-Projekt", "kategorie": i["kategorie"], "status": akte.STATUS.get(i["status"], i["status"]), "version": akte.aktuelle(d), "beschreibung": i["beschreibung"][:300]}
        if all(t in json.dumps(x, ensure_ascii=False).lower() for t in w): out.append({k: v for k, v in x.items() if v})
    return {"projekte": out}
def anderes(q):
    if str(q["projekt"]) == q.get("id"): raise Fehler("Das ist dieses Projekt. Dafür die normalen Werkzeuge nehmen")
    try: projekt(q["projekt"])
    except Fehler: raise Fehler(f"Ein Projekt „{q['projekt']}“ gibt es nicht. projekte_liste zeigt alle Namen")
    return q["projekt"]
def a_ki_fremd_lesen(q):
    """Ohne datei: Aufbau und Akte eines anderen Projekts. Mit datei: Textdatei daraus, ab Zeichen ab."""
    i = anderes(q)
    if q.get("datei"):
        p = in_quelle(i, q["datei"])
        if not p.lower().endswith(LESBAR): raise Fehler("Lesen geht nur bei Skripten und Texten. Modelle zeigt anderes_projekt_ansehen")
        with open(p, encoding="utf-8", errors="replace") as f: t = f.read()
        ab = max(0, int(q.get("ab") or 0)); return {"datei": q["datei"], "zeichen": len(t), "text": t[ab:ab + 40000], **({"weiter_ab": ab + 40000} if ab + 40000 < len(t) else {})}
    k = akte.info(projekt(i)); a = {"beschreibung": k["beschreibung"], "kategorie": k["kategorie"], "version": akte.aktuelle(projekt(i)), "eintraege": [{x: e[x] for x in ("art", "titel", "datei", "ergebnis", "notiz") if e[x]} for e in k["eintraege"][-40:]]}
    if not ist_code(i): return {"art": "Studio-Projekt", "akte": a, **a_ki_lesen({"id": i})}
    w = quelle(i); T = []
    for o, dirs, files in os.walk(w):
        dirs[:] = [x for x in dirs if not x.startswith((".", "_"))]; T += [os.path.relpath(os.path.join(o, f), w).replace("\\", "/") for f in files if f.lower().endswith(LESBAR)]
    return {"art": "Skript-Projekt", "akte": a, "texte": sorted(T, key=lambda x: (x.count("/"), x))[:200], "modelle": [{"datei": x["rel"], "kB": x["gr"] // 1000, "stand": time.strftime("%Y-%m-%d", time.localtime(x["zeit"]))} for x in a_dateien({"id": i})["dateien"] if not x["doku"]][:80]}
def a_ki_fremd_ansehen(q):
    i = anderes(q); x = {"id": i, "achse": q.get("achse", "y"), "bei": q.get("bei")}
    if not ist_code(i): return a_ki_ansehen({**x, "koerper": q.get("teile")})
    if not q.get("datei"): raise Fehler("Bitte eine Modelldatei nennen. anderes_projekt_lesen zeigt sie")
    return a_ki_datei_ansehen({**x, "datei": q["datei"], "teile": q.get("teile")})
def a_ki_uebernehmen(q):
    """Holt Teile aus einem anderen Projekt als feste Geometrie: ins Studio-Projekt als Körper, ins Skript-Projekt als Datei unter uebernommen/."""
    i, von = q["id"], anderes(q); teile = [str(x) for x in q.get("teile") or []]; z = tempfile.mkdtemp(prefix="teil_", dir=CACHE); os.makedirs(z, exist_ok=True)
    try:
        if ist_code(von):
            if not q.get("datei"): raise Fehler("Bitte eine Modelldatei nennen. anderes_projekt_lesen zeigt sie")
            p = modelldatei(in_quelle(von, q["datei"])); P = [p]
            if teile and p.lower().endswith((".3mf", ".stl")):
                L = [t for t in netzdatei.lade(p) if any(x.lower() in t["name"].lower() for x in teile)]
                if not L: raise Fehler("Kein Teil mit diesem Namen. Vorhanden: " + ", ".join(t["name"] for t in netzdatei.lade(p)[:60]))
                P = []
                for t in L: P.append(os.path.join(z, re.sub(r"[^\w -]", "_", re.sub(r"(?i)\.(stl|step|stp|obj)$", "", t["name"]))[:50] + f"{'' if len(L) == 1 else ' ' + str(len(P) + 1)}.stl")); netzdatei.stl_schreiben(P[-1], t["v"], t["f"])
        else:
            doc = doc_lies(von); K = [k for k in rechne(von, doc)["koerper"]]; W = [k for k in K if not teile or k["id"] in teile or k["name"] in teile]
            if not W: raise Fehler("Diesen Körper gibt es dort nicht. Vorhanden: " + ", ".join(f"{k['id']} ({k['name']})" for k in K))
            r = KERN("export", {"id": von, "doc": doc, "koerper": [{"id": k["id"], "lage": "x+y+z", "farbe": "#8A949E", "profil": "", "typ": ""} for k in W], "step": True, "ordner": projekt(von), "ziel": z, **raum()}, 180); S = [p for p in r["dateien"] if p.lower().endswith((".step", ".stp"))]; P = S if len(S) == len(W) else [p for p in r["dateien"] if p.lower().endswith(".stl")]
        if ist_code(i):
            o = os.path.join(quelle(i), "uebernommen"); os.makedirs(o, exist_ok=True); out = []
            for p in P:
                b, e = os.path.splitext(os.path.basename(p)); y, n = os.path.join(o, b + e), 2
                while os.path.exists(y) and inhalt(y) != inhalt(p): y = os.path.join(o, f"{b} {n}{e}"); n += 1
                shutil.copyfile(p, y); out.append("uebernommen/" + os.path.basename(y))
            sichern(i, f"Übernommen aus „{von}“", "Claude"); melde_alle({"art": "projekt", "id": i}); return {"dateien": out}
        r = {}
        for p in P: r = a_ki_import({"id": i, "pfad": p})
        return r
    finally: shutil.rmtree(z, ignore_errors=True)
SKRIPT = {}
def datei_doc(p): return {"name": "", "params": [], "schritte": [{"id": f"t{n}", "typ": "import", "name": t["name"], "p": {"datei": p, "teil": str(n), "op": "neu"}} for n, t in enumerate(netzdatei.lade(p))] if p.lower().endswith((".3mf", ".stl")) else [{"id": "t", "typ": "import", "name": "Teil", "p": {"datei": p, "op": "neu"}}]}
def ki_datei(q):
    d = datei_doc(modelldatei(in_quelle(q["id"], q["datei"]))); n = [str(x).lower() for x in q.get("teile") or []]
    if n: d["schritte"] = [s for s in d["schritte"] if any(x in s["name"].lower() for x in n)]
    if not d["schritte"]: raise Fehler("Kein Teil mit diesem Namen in der Datei")
    if len(d["schritte"]) > 40: raise Fehler(f"Die Datei hat {len(d['schritte'])} Teile. Bitte mit teile einige auswählen: " + ", ".join(s["name"] for s in d["schritte"][:80]))
    return d
def a_ki_datei_ansehen(q): return KERN("ansicht", {"doc": ki_datei(q), "achse": q.get("achse", "y"), "bei": q.get("bei")}, 180)
def a_ki_datei_pruefen(q):
    r = KERN("pruefen", {"doc": ki_datei(q), "material": material(q), **raum()}, 240)
    for k in r["koerper"]: k["lagen"] = k["lagen"][:2]
    return r
# ---------- Vorschauen: Ansichten des fertigen Aufbaus, auch mit Dingen, die nicht gedruckt werden ----------
BLICKE = ("schraeg", "vorne", "hinten", "links", "rechts", "oben", "unten")
def vdatei(i): return os.path.join(projekt(i), "vorschauen.json")
def vbasis(i): return quelle(i) if ist_code(i) else projekt(i)
def vbild(i, v): return os.path.join(projekt(i), "bilder", "ansicht_" + re.sub(r"\W", "", v) + ".png")
def fundstuecke(i):
    """Einbau-Ansichten, die in Claude Code entstanden sind: jeweils die neueste tabs.json und der neueste Viewer. Sie werden nur gelesen."""
    if not ist_code(i): return []
    w = quelle(i); T, V = [], []
    for o, dirs, files in os.walk(w):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        if "tabs.json" in files: T.append(os.path.join(o, "tabs.json"))
        if "index.html" in files and any(f.endswith(".b64.txt") for f in files): V.append(os.path.join(o, "index.html"))
    out, da = [], set(); neu = lambda l: sorted(l, key=os.path.getmtime)[-1:]
    def nimm(p, L, feld):
        o = os.path.dirname(p); rel = os.path.relpath(p, w).replace("\\", "/")
        for n, m in enumerate(L if isinstance(L, list) else []):
            if not isinstance(m, dict) or not m.get("layers") or m.get("name") in da: continue
            G = {}; leg = {str(a).lower(): b for a, b in m.get("legend") or []}
            for l in m["layers"]:
                f, dk = str(l.get("color") or "#8A949E").lower(), float(l.get("opacity") or 1); d = os.path.realpath(os.path.join(o, str(l.get(feld) or "")))
                if not re.fullmatch(r"#[0-9a-f]{6}", f) or not os.path.normcase(d).startswith(os.path.normcase(os.path.realpath(w)) + os.sep) or not os.path.isfile(d): continue
                pos = [float(x) for x in l.get("pos") or [0, 0, 0]]
                G.setdefault((f, dk, tuple(pos)), []).append(d)
            if not G: continue
            da.add(m.get("name")); out.append({"id": "f" + hashlib.sha1(f"{rel}#{n}".encode()).hexdigest()[:10], "name": str(m.get("name") or "Ansicht"), "text": "", "blick": "schraeg", "zeit": os.path.getmtime(p), "fund": rel,
                "teile": [{"name": leg.get(f) or (re.sub(r"^(einbau|e)_", "", os.path.basename(d[0]).split(".")[0]).replace("_", " ").capitalize() if feld == "stl" and len(d) == 1 else "Teile"), "farbe": f, "deckkraft": dk, "fremd": False, "pos": list(pos), "dateien": d} for (f, dk, pos), d in G.items()]})
            ohne = [x for x in out[-1]["teile"] if x["name"] == "Teile"]
            for k, x in enumerate(ohne if len(ohne) > 1 else []): x["name"] = f"Teile {k + 1}"
    for p in neu(T): nimm(p, lies(p), "stl")
    for p in neu(V):
        try: t = open(p, encoding="utf-8").read(); nimm(p, json.JSONDecoder().raw_decode(t, re.search(r"MODELS\s*=\s*", t).end())[0], "file")
        except (OSError, ValueError, AttributeError): pass
    return out
def vorschauen(i): return [v for v in lies(vdatei(i), []) if isinstance(v, dict) and v.get("id")]
def vfinde(i, x, muss=True):
    L = vorschauen(i) + fundstuecke(i); w = str(x or "").strip().lower(); v = next((v for v in L if v["id"] == x), None) or next((v for v in L if v["name"].lower() == w), None)
    if not v and muss: raise Fehler("Diese Vorschau gibt es nicht. Vorhanden: " + (", ".join(v["name"] for v in L) or "keine"))
    return v
def vkurz(i, v): b = vbild(i, v["id"]); return {k: v.get(k) for k in ("id", "name", "text", "blick", "zeit", "fund")} | {"bild": b if os.path.exists(b) else "", "teile": [t["name"] for t in v["teile"]], "fremd": sum(bool(t["fremd"]) for t in v["teile"])}
def a_vorschauen(q): return {"vorschauen": [vkurz(q["id"], v) for v in vorschauen(q["id"]) + fundstuecke(q["id"])]}
def vrechne(i, v, **mehr):
    w = vbasis(i); return KERN("vorschau", {"doc": None if ist_code(i) else doc_lies(i), "ordner": projekt(i), "teile": [{**t, "dateien": [d if os.path.isabs(d) else os.path.join(w, d) for d in t.get("dateien") or []]} for t in v["teile"]], **mehr}, 180)
def a_vorschau_netz(q): v = vfinde(q["id"], q["vorschau"]); return {"vorschau": vkurz(q["id"], v), **vrechne(q["id"], v)}
def a_vorschau_bild(q):
    v = vfinde(q["id"], q["vorschau"]); f = vbild(q["id"], v["id"]); schreib(f, base64.b64decode(q["png"].split(",")[-1])); return {"bild": f}
def vmelde(i, v=""): melde_alle({"art": "vorschau", "id": i, "vorschau": v})
def a_vorschau_name(q):
    with psperre:
        L = vorschauen(q["id"]); v = next((v for v in L if v["id"] == q["vorschau"]), None); n = str(q["name"]).strip()[:80]
        if not v: raise Fehler("Diese Ansicht stammt aus den Projektdateien und lässt sich hier nicht umbenennen")
        if not n: raise Fehler("Der Name fehlt")
        if any(x is not v and x["name"].lower() == n.lower() for x in L): raise Fehler(f"Eine Vorschau „{n}“ gibt es schon")
        v["name"] = n; schreib(vdatei(q["id"]), L); sichern(q["id"], f"Vorschau umbenannt in „{n}“"); return {}
def a_vorschau_weg(q):
    i = q["id"]
    with psperre:
        v = vfinde(i, q["vorschau"])
        if v.get("fund"): raise Fehler(f"Diese Ansicht stammt aus {v['fund']} und wird hier nur angezeigt")
        sichern(i); schreib(vdatei(i), [x for x in vorschauen(i) if x["id"] != v["id"]]); sichern(i, f"Vorschau „{v['name']}“ gelöscht", q.get("wer", "Du"))
    if os.path.exists(vbild(i, v["id"])): os.remove(vbild(i, v["id"]))
    return {}
def a_ki_vorschau_weg(q): a_vorschau_weg({**q, "wer": "Claude"}); vmelde(q["id"]); return {}
def vteil(i, t):
    n = str(t.get("name") or "").strip()[:80]; code = ist_code(i); D = t.get("datei") or []; D = [D] if isinstance(D, str) else [str(x) for x in D]; w = os.path.realpath(vbasis(i)); f = str(t.get("farbe") or "#8A949E")
    if not n: raise Fehler("Jedes Teil braucht einen Namen")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", f): raise Fehler(f"{n}: Farbe als #RRGGBB angeben")
    if sum(bool(x) for x in (t.get("koerper"), D, t.get("schritte"))) != 1: raise Fehler(f"{n}: genau eines von koerper, datei oder schritte angeben")
    r = {"name": n, "farbe": f, "deckkraft": min(1.0, max(0.05, float(t.get("deckkraft", 1)))), "fremd": bool(t.get("fremd"))}
    for k in ("pos", "drehung"):
        if t.get(k):
            if len(t[k]) != 3: raise Fehler(f"{n}: {k} braucht drei Werte")
            r[k] = [als_text(x) for x in t[k]]
    if t.get("koerper"):
        if code: raise Fehler(f"{n}: koerper gibt es nur in Studio-Projekten, hier bitte datei angeben")
        r["koerper"] = [str(x) for x in t["koerper"]]
    if D:
        r["dateien"] = []; r["nur"] = [str(x) for x in t.get("teile") or []]
        for p in D[:60]:
            p = modelldatei(p if os.path.isabs(p) else os.path.join(w, p)); innen = os.path.normcase(p).startswith(os.path.normcase(w) + os.sep); r["dateien"].append(os.path.relpath(p, w).replace("\\", "/") if innen else p)
    if t.get("schritte"):
        if any(x.get("typ") in ("code", "import") for x in t["schritte"]): raise Fehler(f"{n}: code und import gehen in Vorschauen nicht. Für Dateien datei benutzen")
        d = wende_an({"name": "", "params": [], "schritte": []}, {"schritte": [{**x, "tu": "hinzufuegen"} for x in t["schritte"]]}); r["schritte"] = d["schritte"]
    return r
def a_ki_vorschauen(q): return {"vorschauen": [{k: x for k, x in v.items() if k != "zeit" and not (k == "teile" and v.get("fund"))} | ({"teile": [t["name"] for t in v["teile"]]} if v.get("fund") else {}) for v in vorschauen(q["id"]) + fundstuecke(q["id"])]}
def a_ki_vorschau(q):
    """Vorschau anlegen, ändern oder nur zeigen. Erst rechnen, dann speichern: Eine kaputte Vorschau kommt nie in die Liste."""
    i = q["id"]; name = str(q.get("name") or "").strip()[:80]; alt = vfinde(i, q.get("vorschau") or name, bool(q.get("vorschau")) or not q.get("teile"))
    if alt and alt.get("fund") and (q.get("teile") or q.get("vorschau") and name not in ("", alt["name"])): alt = None
    if q.get("blick") and q["blick"] not in BLICKE: raise Fehler("Blick: " + ", ".join(BLICKE))
    v = {**(alt or {"id": "v" + os.urandom(5).hex(), "text": "", "blick": "schraeg", "teile": []}), **({"name": name} if name else {}), **({"text": str(q["text"])[:600]} if "text" in q else {}), **({"blick": q["blick"]} if q.get("blick") else {})}
    if not v.get("name"): raise Fehler("Der Name fehlt")
    if q.get("teile"):
        if len(q["teile"]) > 60: raise Fehler("Höchstens 60 Teile je Vorschau")
        v["teile"] = [vteil(i, t) for t in q["teile"]]
    r = vrechne(i, v, bild=True, ohne_netz=True)
    if not v.get("fund") and v != alt:
        with psperre:
            v["zeit"] = time.time(); L = vorschauen(i); n = next((n for n, x in enumerate(L) if x["id"] == v["id"]), None)
            if any(x["id"] != v["id"] and x["name"].lower() == v["name"].lower() for x in L): raise Fehler(f"Eine Vorschau „{v['name']}“ gibt es schon. Zum Ändern vorschau angeben")
            if n is None: L.append(v)
            else: L[n] = v
            sichern(i); schreib(vdatei(i), L); sichern(i, f"Vorschau „{v['name']}“", "Claude")
    vmelde(i, v["id"]); return {"vorschau": v["id"], "teile": [{"name": k["name"], "rahmen": [round(x, 1) for x in k["rahmen"]]} for k in r["koerper"]], "hinweise": r["hinweise"], "png": r["png"]}

def a_ki_slicen(q): return a_slicen({"pfad": in_quelle(q["id"], q["datei"]), "platten": q.get("platten", 1), "nur": q.get("nur")})
def a_ki_zeigen(q): p = modelldatei(in_quelle(q["id"], q["datei"])); melde_alle({"art": "zeigen", "id": q["id"], "pfad": p}); return {}

# ---------- Projektakte und Ablage ----------
def akte_datei(d):
    def f(p):
        r = os.path.realpath(p if os.path.isabs(p) else next((x for x in (os.path.join(d, "quelle", p), os.path.join(d, p)) if os.path.exists(x)), os.path.join(d, p)))
        erlaubt(r)
        if not os.path.exists(r): raise Fehler(f"Die Datei „{p}“ gibt es nicht")
        dr = os.path.realpath(d); return os.path.relpath(r, dr).replace("\\", "/") if os.path.normcase(r).startswith(os.path.normcase(dr) + os.sep) else r
    return f
def a_akte(q):
    d = projekt(q["id"]); i = akte.info(d); ab = akte.lade(DATEN)["dateien"]
    for e in i["eintraege"]:
        if e["datei"]: p = e["datei"] if os.path.isabs(e["datei"]) else os.path.normpath(os.path.join(d, e["datei"])); e["pfad"] = p; e["fehlt"] = not os.path.exists(p)
    return {**{k: v for k, v in i.items() if k != "marken"}, **akte.stand(d), "geraet": mein_drucker(q["id"]), "allgemein": mein_drucker(), "duesen": next((x["duesen"] for x in druckdaten.drucker() if x["name"] == mein_drucker()["name"]), []), "zugeordnet": [{"pfad": p, "name": os.path.basename(p), **e} for p, e in ab.items() if e.get("projekt") == q["id"] and os.path.exists(p)]}
def akte_neu(i): melde_alle({"art": "akte", "id": i})
def a_info(q):
    akte.setze(projekt(q["id"]), {k: q[k] for k in ("kategorie", "status", "beschreibung", "skripte", "zweck") if k in q})
    if "duese" in q:
        x = q["duese"]; w = einst()["drucker"]; D = {y["mm"]: y for d in druckdaten.drucker() if any(z["profil"] == w for z in d["duesen"]) for y in d["duesen"]}
        if x and (str(x.get("mm")) not in D or x.get("fluss", "standard") not in D[str(x["mm"])]["arten"]): raise Fehler("Diese Düse gibt es für deinen Drucker nicht")
        akte.setze(projekt(q["id"]), {"duese": x})
    akte_neu(q["id"]); return {}
def a_eintrag(q):
    d = projekt(q["id"]); x = {k: v for k, v in q.items() if k != "id"}
    if q.get("eintrag"): x["id"] = q["eintrag"]
    elif not x.get("version"): x["version"] = akte.aktuelle(d)
    if q.get("b64"):                                                       # Foto oder Dokument aus der Oberfläche
        n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(str(q["dateiname"])))
        if not n.lower().endswith((*DOKU, ".pdf", *ENDUNG)): raise Fehler("Diese Dateiart geht hier nicht")
        z = os.path.join(d, "anhang", f"{time.strftime('%Y%m%d-%H%M%S')} {n}"); schreib(z, base64.b64decode(q["b64"])); x["datei"] = z
    e = akte.eintrag(d, x, akte_datei(d)); akte_neu(q["id"]); return e
def a_ordnen(q):
    """Zuordnung aus Oberfläche oder Claude: Dateien (Pfad oder Kurz-id) und Projekte."""
    if q.get("projekt"): projekt(q["projekt"])
    P = [p for p in q.get("pfade") or []]; ids = set(q.get("dateien") or [])
    if ids:
        alle = {d["id"]: d["pfad"] for d in a_bibliothek({})["dateien"]}; f = ids - set(alle)
        if f: raise Fehler("Diese Dateien gibt es nicht: " + ", ".join(sorted(f)))
        P += [alle[x] for x in ids]
    for p in P: modelldatei(p)
    for i in q.get("projekte") or []: projekt(i)
    f = {k: q[k] for k in ("kategorie", "projekt", "art", "notiz") if k in q}
    if P and f: akte.ordne(DATEN, P, f)
    for i in q.get("projekte") or []:
        akte.setze(projekt(i), {k: q[k] for k in ("kategorie", "status") if k in q})
    return {"dateien": len(P), "projekte": len(q.get("projekte") or [])}
def a_kategorien(q): akte.kategorien(DATEN, q.get("liste"), q.get("umbenennen")); melde_alle({"art": "ablage", "id": ABLAGE}); return {}
def a_ablage_zurueck(q): akte.zurueck(DATEN); return {}
def a_ki_ablage(q):
    b = a_bibliothek({}); w = str(q.get("suche") or "").lower().split(); passt = lambda *t: all(x in " ".join(map(str, t)).lower() for x in w)
    D = [d for d in b["dateien"] if (not q.get("nur_offen") or not d.get("kategorie")) and passt(d["name"], d["ordner"], d.get("kategorie", ""), d.get("projekt", ""))]
    return {"kategorien": b["kategorien"], "projekte": [{k: p[k] for k in ("id", "kategorie", "status", "beschreibung", "version", "art")} for p in b["projekte"]],
            "dateien": ["id | Ordner/Name | kB | Datum | Kategorie | Projekt | Art", *(f"{d['id']} | {d['ordner']}/{d['name']}.{d['typ']} | {d['gr'] // 1000} | {time.strftime('%d.%m.%y', time.localtime(d['zeit']))} | {d.get('kategorie', '')} | {d.get('projekt', '')} | {d.get('art', '')}" + (" | Kopie" if d.get("kopie") else "") for d in D)]}
def a_ki_ordnen(q):
    n = [a_ordnen(z) for z in q["zuordnungen"]]; melde_alle({"art": "ablage", "id": ABLAGE}); return {"dateien": sum(x["dateien"] for x in n), "projekte": sum(x["projekte"] for x in n)}
def a_ki_akte(q): r = a_akte(q); r["versionen"] = [f"{v['marke']['nr']} ({akte.REIFE[v['marke'].get('reife', 'entwurf')]}" + (f", früher {v['marke']['frueher']}" if v["marke"].get("frueher") else "") + f"): {v['marke']['titel']}" for v in akte.verlauf(projekt(q["id"])) if "marke" in v][:40]; [e.pop("pfad", None) for e in r["eintraege"]]; return r
def a_ki_abschluss(q):
    """Benannte Version für den fertigen Arbeitsschritt."""
    with psperre: d = projekt(q["id"]); sichern(q["id"], q["titel"], "Claude"); m = akte.marke(d, q["titel"], q.get("beschreibung", ""), "Claude", q.get("stufe") or "klein", q.get("reife"))
    akte_neu(q["id"]); return m or {"hinweis": "Keine Version angelegt, Git fehlt"}
def a_ki_reife(q): m = akte.aendere_marke(projekt(q["id"]), q["version"], {k: q[k] for k in ("reife", "titel", "text") if k in q}); akte_neu(q["id"]); return m
def chat_fertig(i, letzter):
    """Nach jeder Nachricht: Hat Claude etwas geändert und keine Version benannt, bekommt sie die letzte Notiz als Namen."""
    if i == ABLAGE: melde_alle({"art": "ablage", "id": i}); return
    with psperre:
        d = projekt(i)
        if ist_code(i): sichern(i, letzter or None, "Claude")
        v = akte.verlauf(d); zuvor = v[1]["zeit"] if len(v) > 1 else 0
        if ist_code(i) and not any(x["zeit"] >= zuvor - 1 and not x["doku"] and not x["rel"].startswith("original/") for x in a_dateien({"id": i})["dateien"]): v = []      # nur gemessen oder notiert: kein neuer Stand des Modells
        if v and v[0]["wer"] == "Claude" and "marke" not in v[0]: akte.marke(d, letzter or v[0]["text"], "", "Claude")
    melde_alle({"art": "projekt", "id": i}); akte_neu(i)

# ---------- Modelle von MakerWorld ----------
# Die App zeigt die echte Webseite, sonst läuft sie im Browser des Nutzers. Nur dort wird gesucht und heruntergeladen. Das Studio ruft nichts ab und übernimmt nur fertige Dateien aus dem Download-Ordner.
def seitenlink(t):
    """(Link ohne Zusätze, Nummer) einer Modellseite, sonst ("", "")."""
    m = re.match(r"(https://(?:www\.)?makerworld\.com(?:\.cn)?/(?:[A-Za-z-]{2,7}/)?models/(\d+)[\w%.-]*)(?=[/?#]|$)", str(t or "")); return (m[1], m[2]) if m else ("", "")
def entpacken(p, w):
    """Modelle aus einem ZIP in den Ordner w, ohne Unterordner. Bricht bei übergroßen Archiven ab."""
    out = []
    try:
        with zipfile.ZipFile(p) as z:
            E = [e for e in z.infolist() if not e.is_dir() and e.filename.lower().endswith(ENDUNG)]
            if len(E) > 300 or sum(e.file_size for e in E) > 2 << 30: raise Fehler("Das Archiv ist zu groß")
            for n, e in enumerate(E):
                b = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", re.split(r"[/\\]", e.filename)[-1]).strip(" .") or f"modell{n}.stl"; o = os.path.join(w, str(n)); os.makedirs(o)
                with z.open(e) as q, open(os.path.join(o, b), "wb") as f: shutil.copyfileobj(q, f)
                out.append(os.path.join(o, b))
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError): raise Fehler("Das Archiv lässt sich nicht öffnen")
    return out
def aufnehmen(i, pfad):
    """Kopiert eine Datei nach quelle/original, falls sie im Projekt noch fehlt, und trägt sie in die Akte ein."""
    d = projekt(i); w = os.path.join(d, "quelle"); h = inhalt(pfad); gr = os.path.getsize(pfad)
    for o, _, F in os.walk(w):
        for f in F:
            p = os.path.join(o, f)
            if f.lower().endswith(ENDUNG) and os.path.getsize(p) == gr and inhalt(p) == h: return
    b, e = os.path.splitext(re.sub(r"\s*\(\d+\)(?=\.\w+$)", "", os.path.basename(pfad))); da, k = os.path.join(w, "original", b + e), 2; os.makedirs(os.path.dirname(da), exist_ok=True)
    while os.path.exists(da): da = os.path.join(w, "original", f"{b} {k}{e}"); k += 1
    shutil.copy2(pfad, da); akte.eintrag(d, {"art": "referenz", "titel": os.path.splitext(os.path.basename(da))[0], "datei": da, "notiz": "Heruntergeladen"}, akte_datei(d))
def uebernehmen(p, link=""):
    """Legt aus einer heruntergeladenen Datei ein Projekt an. Dieselbe Modellseite oder derselbe Inhalt führt immer zum selben Projekt."""
    p = os.path.realpath(p); link, nr = seitenlink(link)
    if not os.path.isfile(p): raise Fehler("Die heruntergeladene Datei fehlt")
    h = inhalt(p); b, e = os.path.splitext(os.path.basename(p)); w = tempfile.mkdtemp(prefix="laden_")
    if not os.path.isfile(p) or e.lower() not in (*ENDUNG, ".zip"): os.rmdir(w); raise Fehler(f"„{b}{e}“ ist keine Modelldatei. Sie liegt im Download-Ordner")
    try:
        D = entpacken(p, w) if e.lower() == ".zip" else [p]
        if not D: raise Fehler(f"In „{b}{e}“ ist kein Modell. Die Datei liegt im Download-Ordner")
        with akte.schloss:
            i = next((n for n in (os.listdir(DATEN) if os.path.isdir(DATEN) else []) if os.path.exists(os.path.join(DATEN, n, "projekt.json")) and (lambda m: h in m.get("inhalte", []) or nr and seitenlink(m.get("link"))[1] == nr)(akte.info(os.path.join(DATEN, n)).get("mw") or {})), None); neu = not i
            if neu:
                i = frei(re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]|^[_.]+', " ", re.sub(r"\s*\(\d+\)$", "", b))).strip()[:70].strip(" .") or "Modell"); d = os.path.join(DATEN, i); os.makedirs(os.path.join(d, "quelle", "original"))
                with open(os.path.join(d, "quelle", "CLAUDE.md"), "w", encoding="utf-8") as f: f.write(f"# {i}\n\nFremdes Modell von MakerWorld. Die Lizenz steht auf der Seite; vor dem Weitergeben veränderter Fassungen muss der Nutzer sie prüfen.\n\n- `original/`: heruntergeladene Dateien, nie ändern\n- Eigene Fassungen daneben ablegen\n")
                schreib(os.path.join(d, "projekt.json"), {"name": i, "art": "code", "params": [], "schritte": []}); akte.setze(d, {"beschreibung": "Heruntergeladenes Modell.", "status": "arbeit", "mw": {"link": "", "inhalte": []}})
            m = akte.info(projekt(i))["mw"]; akte.setze(projekt(i), {"mw": {"link": m["link"] or link, "inhalte": [*(x for x in m["inhalte"] if x != h), h]}})
            for f in D: aufnehmen(i, f)
        if e.lower() != ".zip": akte.ordne(DATEN, [p], {"projekt": i, "art": "referenz"})
    finally: shutil.rmtree(w, ignore_errors=True)
    sichern(i, "Heruntergeladen"); akte_neu(i); melde_alle({"art": "ablage", "id": ABLAGE}); return {"projekt": i, "neu": neu, "anzahl": len(D)}
def a_mw_link(q):
    d = projekt(q["id"]); m = akte.info(d).get("mw") or {}; l = seitenlink(q.get("link"))[0]
    if str(q.get("link") or "").strip() and not l: raise Fehler("Das ist kein Link zu einer Modellseite auf MakerWorld")
    akte.setze(d, {"mw": {**m, "link": l}}); return {"mw": mw_karte(d)}
def herkunft(p):
    """Woher eine Datei laut Windows stammt (der Browser schreibt das beim Herunterladen dazu): makerworld, unbekannt, fremd oder "" ohne Vermerk."""
    try: t = open(p + ":Zone.Identifier", encoding="utf-8", errors="replace").read(8000)
    except OSError: return ""
    W = [urlparse(x).hostname for x in re.findall(r"(?:ReferrerUrl|HostUrl)=(https?://\S+)", t)]
    return "unbekannt" if not W else "makerworld" if any(re.search(r"(^|\.)(makerworld\.com|bblmw\.com|makerworld\.com\.cn|bblmw\.cn)$", w or "") for w in W) else "fremd"
MARKT = {"bis": 0, "da": {}, "laeuft": False}
def neue_downloads():
    """{Pfad: (Zeit, Größe)} der Modelldateien direkt in den Download-Ordnern. Halbfertige (Firefox legt daneben „.part“ an) fehlen."""
    r = {}
    for o in dict.fromkeys([os.path.join(HEIM, "Downloads"), *einst()["ordner"]]):
        try: E = [(e.path, e.name, e.stat()) for e in os.scandir(o) if e.is_file()]
        except OSError: continue
        teil = [n for _, n, _ in E if n.endswith((".part", ".crdownload"))]
        r.update({p: (s.st_mtime, s.st_size) for p, n, s in E if n.lower().endswith((*ENDUNG, ".zip")) and s.st_size and not any(x.startswith(os.path.splitext(n)[0]) for x in teil)})
    return r
def markt_wache():
    alt = {}
    try:
        while time.time() < MARKT["bis"]:
            time.sleep(2); jetzt = neue_downloads()
            for p, s in jetzt.items():
                k = os.path.normcase(os.path.realpath(p))
                if MARKT["da"].get(k) == s or alt.get(p) != s: continue               # bekannt oder noch in Bewegung
                MARKT["da"][k] = s
                if herkunft(p) not in ("makerworld", "unbekannt"): continue
                try: melde_alle({"art": "download", **uebernehmen(p)})
                except Exception as e:
                    if not isinstance(e, Fehler): traceback.print_exc()
                    melde_alle({"art": "download", "fehler": str(e)})
            alt = jetzt
    finally: MARKT["laeuft"] = False
def a_download(q):
    """Eine Datei, die der Nutzer in der MakerWorld-Ansicht der App selbst heruntergeladen hat. link: Seite, die dabei offen war."""
    p = os.path.realpath(str(q["pfad"])); s = os.stat(p) if os.path.isfile(p) else None
    if s: MARKT["da"][os.path.normcase(p)] = (s.st_mtime, s.st_size)                              # die Wache soll sie nicht noch einmal melden
    return uebernehmen(p, q.get("link"))
def a_markt_warten(q):
    """Beginnt, wenn der Nutzer MakerWorld aus dem Studio heraus öffnet: eine Stunde lang neue Downloads übernehmen."""
    MARKT["bis"] = time.time() + 3600
    if not MARKT["laeuft"]: MARKT.update(laeuft=True, da={**MARKT["da"], **{os.path.normcase(os.path.realpath(p)): s for p, s in neue_downloads().items()}}); threading.Thread(target=markt_wache, daemon=True).start()
    return {}
def fuer_mich(p):
    """Heruntergeladene Datei für den eigenen Drucker umstellen. Liefert (Pfad, Hinweis); das Original bleibt unverändert."""
    r = os.path.relpath(p, DATEN).replace("\\", "/").split("/")
    if len(r) < 4 or r[1:3] != ["quelle", "original"] or not p.lower().endswith(".3mf"): return p, None
    i = r[0]; d = projekt(i); c = druckdaten.konfig(p); dr, fl = geraet(i); m = mein_drucker(i)
    if not c or c.get("printer_settings_id") == dr and (fl == "high") == ("High Flow" in (c.get("nozzle_volume_type") or [])): return p, None
    name = f"{m['name']} mit {str(m['duese']).replace('.', ',')}-mm-Düse{' (High Flow)' if fl == 'high' else ''}"
    z = os.path.join(d, "quelle", "eigene", f"{os.path.splitext(os.path.basename(p))[0]} ({m['name']} {str(m['duese']).replace('.', ',')}{' HF' if fl == 'high' else ''}).3mf")
    if not os.path.exists(z) or os.path.getmtime(z) < os.path.getmtime(p):
        try: druckdaten.umstellen(p, dr, fl, z)
        except (ValueError, KeyError, OSError, IndexError) as e: print("Umstellen:", e); return p, {"warnung": f"Das Umstellen auf den {name} ging nicht. Bitte den Drucker in Bambu Studio wählen"}
        akte.eintrag(d, {"art": "druckdatei", "titel": f"{os.path.basename(p)}, für {name}", "datei": z, "version": akte.aktuelle(d), "notiz": "Nur Drucker und Düse umgestellt, Form und Druckprofil wie im Original"}, akte_datei(d)); akte_neu(i)
    eng = c.get("printable_area") and druckdaten.bett(dr)[0] < max(float(a.split("x")[0]) for a in c["printable_area"])
    return z, {"text": f"Auf den {name} umgestellt, das Original bleibt." + (" Dein Druckbett ist kleiner, prüfe die Anordnung." if eng else "")}
def mein_drucker(i=None):
    """„Bambu Lab X2D 0.4 nozzle“ → Name und Düse."""
    p, f = geraet(i)
    m = re.fullmatch(r"(?:Bambu Lab )?(.+?)(?: ([\d.]+) nozzle)?", p); return {"name": m[1], "duese": float(m[2] or .4), "fluss": f, "arten": druckdaten.arten(p)}
def chatort(i):
    if i != ABLAGE: return projekt(i)
    os.makedirs(os.path.join(DATEN, ABLAGE), exist_ok=True); return os.path.join(DATEN, ABLAGE)
def chat_bild(i, q):
    """Bild für den Chat: eine Bilddatei des Projekts oder die Ansicht eines Modells."""
    d = chatort(i); code = ist_code(i); f = str(q.get("datei") or "")
    if f:
        w = quelle(i) if code else d; p = os.path.realpath(os.path.join(w, f))
        if not os.path.normcase(p).startswith(os.path.normcase(os.path.realpath(w)) + os.sep) or not os.path.isfile(p): raise Fehler(f"„{f}“ gibt es in diesem Projekt nicht")
        e = os.path.splitext(p)[1].lower()[1:]
        if e in ("png", "jpg", "jpeg", "webp"):
            if os.path.getsize(p) > 2e7: raise Fehler("Das Bild ist zu groß")
            with open(p, "rb") as h: return claude_chat.bild_ablegen(d, h.read(), "jpg" if e == "jpeg" else e)
        if not code: raise Fehler("Hier gehen Bilddateien (PNG, JPG, WebP) oder ohne datei das jetzige Modell")
    elif code: raise Fehler("Bitte eine Bild- oder Modelldatei angeben")
    return claude_chat.bild_ablegen(d, base64.b64decode((a_ki_datei_ansehen if code else a_ki_ansehen)({**q, "id": i})["png"]), "png")
def im_chat(i):
    if i not in claude_chat.LAUF: raise Fehler("Das geht nur im Studio-Chat")
def a_ki_bild(q): im_chat(q["id"]); claude_chat.dazu(q["id"], art="bild", bild=chat_bild(q["id"], q), text=str(q.get("titel") or "")[:300]); chat_melden(q["id"]); return {}
def a_ki_frage(q):
    im_chat(q["id"]); F = []
    for f in q["fragen"][:4]:
        O = [{"titel": str(o["titel"]).strip()[:120], "text": str(o.get("text") or "")[:400], **({"bild": chat_bild(q["id"], {"datei": o["bild"]})} if o.get("bild") else {})} for o in f["optionen"][:6]]
        if len(O) < 2 or not all(o["titel"] for o in O): raise Fehler("Jede Frage braucht mindestens zwei benannte Optionen")
        F.append({"frage": str(f["frage"])[:400], "mehrfach": bool(f.get("mehrfach")), "optionen": O})
    if not F: raise Fehler("Es fehlt eine Frage")
    claude_chat.dazu(q["id"], art="frage", fid=os.urandom(6).hex(), fragen=F, text=" ".join(f["frage"] for f in F)); chat_melden(q["id"]); return {}
def chat_melden(i): melde_alle({"art": "chat", "id": i})
def a_chat(q): return {**claude_chat.stand(q["id"], chatort(q["id"])), "claude": claude_chat.status(), "freigaben": [{"nr": n, "art": f["art"], "code": f["code"]} for n, f in list(FREI.items()) if f["id"] == q["id"]]}
def chat_dateien(i, art, pfade):
    """Dateien aus der Oberfläche für Claude vorbereiten: Namen für den Verlauf und Inhaltsblöcke. PDF und Text gehen direkt mit, Modelle als Kopie ins Projekt."""
    n, bl, gross = [], [], 0
    for p in map(str, pfade[:6]):
        name = os.path.basename(p); e = os.path.splitext(name)[1].lower()
        try: g = os.path.getsize(p) if os.path.isfile(p) else -1
        except OSError: g = -1
        if g < 0: raise Fehler(f"„{name}“ gibt es nicht mehr")
        if e in ENDUNG:
            if art == "ablage": raise Fehler("Modelle kannst du nur in einem Projekt an Claude schicken")
            if g > 3e8: raise Fehler(f"„{name}“ ist zu groß")
            with open(p, "rb") as f: roh = f.read()
            o = os.path.join(quelle(i), "anhang") if art == "code" else os.path.join(projekt(i), "import"); b = os.path.splitext(name)[0]; z, k = os.path.join(o, name), 2
            while os.path.exists(z) and open(z, "rb").read() != roh: z = os.path.join(o, f"{b} {k}{e}"); k += 1
            if not os.path.exists(z): schreib(z, roh)
            bl.append({"type": "text", "text": f"Der Nutzer hat die Modelldatei „{name}“ angehängt. Kopie im Projekt: " + (f"anhang/{os.path.basename(z)}" if art == "code" else f"{z}\nMit datei_importieren und diesem Pfad kannst du sie als Körper einfügen, wenn der Nutzer das möchte.")})
        elif e == ".pdf":
            gross += g
            if gross > 2e7: raise Fehler("Die PDFs sind zusammen zu groß, möglich sind 20 MB")
            with open(p, "rb") as f: roh = f.read()
            if not roh.startswith(b"%PDF"): raise Fehler(f"„{name}“ ist kein lesbares PDF")
            bl.append({"type": "document", "title": name[:200], "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(roh).decode()}})
        else:
            if g > 5e6: raise Fehler(f"„{name}“ ist zu groß")
            with open(p, "rb") as f: roh = f.read()
            if b"\0" in roh and not roh.startswith((b"\xff\xfe", b"\xfe\xff")): raise Fehler(f"„{name}“ kann Claude nicht lesen. Möglich sind Bilder, PDF, Textdateien und Modelle (STL, 3MF, STEP)")
            try: x = roh.decode("utf-16" if roh[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
            except UnicodeDecodeError: x = roh.decode("cp1252", "replace")
            if len(x) > 100_000: x = x[:100_000] + "\n… (gekürzt)"
            bl.append({"type": "document", "title": name[:200], "source": {"type": "text", "media_type": "text/plain", "data": x or "(leer)"}})
        n.append(name)
    return n, bl
def a_chat_senden(q):
    d = chatort(q["id"]); art = "ablage" if q["id"] == ABLAGE else "code" if ist_code(q["id"]) else "studio"; t = str(q.get("text") or "").strip(); b = []
    for x in (q.get("bilder") or [])[:6]:
        m = re.fullmatch(r"data:(image/(?:png|jpeg|webp));base64,([A-Za-z0-9+/=]+)", x)
        if not m: raise Fehler("Dieses Bildformat geht nicht")
        b.append((m[1], m[2]))
    n, bl = chat_dateien(q["id"], art, q.get("dateien") or [])
    if not t and not b and not n: raise Fehler("Bitte eine Nachricht eingeben")
    if art == "ablage": akte.merke(DATEN)
    else:
        with psperre: sichern(q["id"])
    claude_chat.senden(q["id"], d, DATEN, art, t[:20000] or ("Sieh dir die Anhänge an." if n else "Sieh dir das Bild an."), str(q.get("kontext") or "")[:4000], b, str(q.get("modell") or ""), str(q.get("aufwand") or ""), q.get("antwort"), chat_melden, chat_fertig, n, bl); return {}
def a_chat_stopp(q):
    claude_chat.stoppen(q["id"]); x = SKRIPT.get(q["id"]); x and claude_chat._ende(x)
    for f in list(FREI.values()):
        if f["id"] == q["id"]: f["da"].set()
    return {}
def a_claude_info(q): return claude_chat.info(float(q.get("alter") or 60))
def a_claude_status(q): return claude_chat.status(True)

def a_import(q):
    """Kopiert eine Modelldatei ins Projekt, damit es unabhängig vom Original bleibt."""
    d = os.path.join(projekt(q["id"]), "import"); os.makedirs(d, exist_ok=True)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(q.get("pfad") or q["name"]).replace("\\", "_"))
    if not name.lower().endswith(ENDUNG): raise Fehler("Nur STL, 3MF und STEP lassen sich importieren")
    b, e = os.path.splitext(name); z, i = os.path.join(d, name), 2; roh = open(modelldatei(q["pfad"]), "rb").read() if q.get("pfad") else base64.b64decode(q["b64"])
    while os.path.exists(z) and open(z, "rb").read() != roh: z = os.path.join(d, f"{b} {i}{e}"); i += 1
    schreib(z, roh); teile = [{"name": b, "farbe": None}]; breite = druckdaten.bett(einst()["drucker"])[0]
    if e.lower() == ".stl": teile[0]["ort"] = netzdatei.anordnen(netzdatei.lade(z), breite)[0]
    if e.lower() == ".3mf": 
        g = netzdatei.voll_3mf(z); K = druckdaten.katalog(geraet(q["id"])[0]); N = {x["nr"]: x for x in g["filamente"]}
        teile = [{"name": t["name"], "farbe": t["farbe"], "profil": p if (p := N.get(t["filament"], {}).get("profil")) in K else None} for t in g["teile"]]; anzahl = {}
        for t, o in zip(teile, netzdatei.anordnen(g["teile"], breite)):
            n = re.sub(r"(?i)\.(stl|step|stp|obj|3mf)$", "", t["name"]).replace("+", " ").strip() or b; anzahl[n] = k = anzahl.get(n, 0) + 1; t.update(name=n if k == 1 else f"{n} {k}", ort=o)
    return {"datei": "import/" + os.path.basename(z), "teile": teile}

# ---------- Rechnen, Prüfen, Export ----------
def raum(): d = einst()["drucker"]; return {"bett": druckdaten.bett(d), "gesperrt": druckdaten.gesperrt(d)}
def mit_ordner(q): return {**q, "ordner": projekt(q["id"]) if q.get("id") else DATEN}
def a_bauen(q): return KERN("bauen", mit_ordner(q), 60)
def a_pruefen(q): return KERN("pruefen", {**mit_ordner(q), **raum()}, 180)
def a_export(q):
    with psperre: sichern(q["id"])
    d = projekt(q["id"]); z = os.path.join(d, "export", f"{datetime.datetime.now():%Y-%m-%d %H-%M-%S}"); r = exportiere(q, d, z)
    if r.get("mf3"):
        akte.eintrag(d, {"art": "testdruck" if q.get("testdruck") else "druckdatei", "titel": q.get("titel") or (str(q["doc"].get("name"))[:80] + ("" if not q.get("testdruck") else ", Testdruck") if q.get("auf") else "Testdruck" if q.get("testdruck") else "Druckdatei") + f" {datetime.date.today():%d.%m.}", "datei": r["mf3"], "version": akte.aktuelle(d)}, akte_datei(d)); akte_neu(q["id"])
    return r
def exportiere(q, d, z):
    doc = filamente_in(q["doc"]); F = doc["filamente"]; dr, fl = geraet(q["id"]); K = druckdaten.katalog(dr)
    for w in q["koerper"]: f = F[min(doc["filament"].get(w["id"], 1), len(F)) - 1]; w.update(farbe=f["farbe"], profil=f["profil"], typ=K.get(f["profil"], {}).get("typ", ""))
    fehlt = sorted({w["profil"] for w in q["koerper"]} - set(K)) if K and q.get("mf3") else []
    if fehlt: raise Fehler(f"Für den {mein_drucker(q['id'])['name']} mit {str(mein_drucker(q['id'])['duese']).replace('.', ',')}-mm-Düse kennt Bambu Studio „{'“ und „'.join(fehlt)}“ nicht. Bitte links ein anderes Filament wählen")
    r = KERN("export", {**q, "ordner": d, "ziel": z, **raum()}, 180); r["ordner"] = z
    if q.get("mf3"):
        ziel = os.path.join(z, ((re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(doc.get("name") or "")).strip(" .")[:80] if q.get("auf") else "") or q["id"]) + ".3mf"); sp = lies(os.path.join(z, "spec.json"))
        if q.get("png"): schreib(os.path.join(z, "vorschau.png"), base64.b64decode(q["png"].split(",")[-1])); sp["vorschau"] = "vorschau.png"; schreib(os.path.join(z, "spec.json"), sp)
        sp["drucker"] = dr; sp["fluss"] = fl; sp["einstellungen"] = {"enable_support": "1" if q.get("stuetzen") else "0"}; schreib(os.path.join(z, "spec.json"), sp)
        x = subprocess.run([PY, os.path.join(HIER, "mach3mf.py"), os.path.join(z, "spec.json"), ziel], capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=0x08000000 if os.name == "nt" else 0)
        if x.returncode: print(x.stderr); raise Fehler("Die 3MF-Datei ließ sich nicht erstellen: " + x.stderr.strip().splitlines()[-1][:200])
        if any(f["profil"] != druckdaten.standard(dr) for f in sp["filamente"]): druckdaten.schreibe(ziel, ziel, sp["filamente"])
        r["mf3"] = ziel; r["dateien"].insert(0, ziel); T = {f["typ"] for f in sp["filamente"]}
        if q.get("zusammen") and len({t.split("-")[0] for t in T}) > 1: r["hinweise"].append(f"{' und '.join(sorted(T))} haften schlecht aneinander. Die Körper brauchen eine formschlüssige Verbindung")
    return r

# ---------- Druckzeit und Verbrauch ----------
def druck_gemeldet(p): melde_alle({"art": "druck", "pfad": p})
def a_druck(q):
    """Druckzeit und Filament je Platte. rechne: fehlende Platten im Hintergrund slicen, neu: alle neu slicen, ende: anhalten."""
    p = modelldatei(q["pfad"]); n = int(q.get("platten") or 0); d = LAGER.lies(p, None)
    LAGER.zahl(p, n)
    if q.get("ende"): LAGER.rechne(p, [])
    elif q.get("neu") or q.get("rechne"): LAGER.rechne(p, [i for i in range(1, n + 1) if q.get("neu") or i not in d])
    return {"platten": d, "offen": LAGER.offen(p), "jetzt": LAGER.laeuft(p), "summe": druckdaten.summe(d)}
def a_druck_entwurf(q):
    """Zeit und Verbrauch für den jetzigen Stand eines Studio-Projekts: legt eine 3MF nur zum Rechnen an."""
    k = hashlib.sha1(json.dumps([{x: v for x, v in q["doc"].items() if x != "name"}, q["koerper"]], sort_keys=True).encode() + (b"" if geraet(q["id"]) == (X2D, "standard") else "|".join(geraet(q["id"])).encode())).hexdigest()[:16]; z = os.path.join(CACHE, "entwurf", k)
    f = [os.path.join(z, x) for x in (os.listdir(z) if os.path.isdir(z) else []) if x.endswith(".3mf")]
    if not f:
        o = os.path.join(CACHE, "entwurf"); os.makedirs(o, exist_ok=True)
        for x in sorted(os.scandir(o), key=lambda e: e.stat().st_mtime)[:-20]: shutil.rmtree(x.path, ignore_errors=True)
        r = exportiere({**q, "mf3": True}, projekt(q["id"]), z); f = [r["mf3"]]
    n = len(netzdatei.voll_3mf(f[0])["platten"]); return {"pfad": f[0], "anzahl": n, **a_druck({"pfad": f[0], "platten": n, "rechne": True})}
def a_datei_aendern(q):
    """Teile und Platten einer 3MF löschen, umbenennen oder anders färben. ziel „gleich“ ersetzt die Datei (alte Fassung in den Papierkorb), sonst entsteht „… (bearbeitet).3mf“."""
    p = modelldatei(q["pfad"]); rel = os.path.relpath(p, DATEN).replace("\\", "/").split("/"); drin = not rel[0].startswith("..") and not os.path.isabs(rel[0]); orig = drin and len(rel) > 2 and rel[1] == "quelle" and rel[2] in ("original", "quellen")
    if not p.lower().endswith(".3mf"): raise Fehler("Einzelne Teile gibt es nur in 3MF-Dateien")
    if drin: ruhig(rel[0])
    w = tempfile.mkdtemp(prefix="aendern_", dir=CACHE); von = p
    try:
        if q.get("filamente"): von = os.path.join(w, "a.3mf"); filamente_schreiben(p, von, q)
        t = os.path.join(w, "b.3mf"); bearbeite3mf.aendern(von, t, [(x["objekt"], x["instanz"], x["teil"]) for x in q.get("weg") or []], {(x["objekt"], x["teil"]): x["name"] for x in q.get("namen") or []}, {int(k): v for k, v in (q.get("platten") or {}).items()}, q.get("platten_weg") or [])
        netzdatei.voll_3mf(t)                                                   # muss sich wieder lesen lassen, bevor etwas ersetzt wird
        if q.get("ziel") == "gleich":
            if orig: raise Fehler("Heruntergeladene Originale bleiben unverändert. Speichere als eigene Datei")
            LAGER.rechne(p, []); in_papierkorb(p); shutil.move(t, p); return {"pfad": p}
        b = os.path.splitext(os.path.basename(p))[0]; o = os.path.join(DATEN, rel[0], "quelle", "eigene") if orig else os.path.dirname(p); b = re.sub(r" \((bearbeitet|Filamente)( \d+)?\)$", "", b); n = 1
        while os.path.exists(z := os.path.join(o, f"{b} (bearbeitet{f' {n}' if n > 1 else ''}).3mf")): n += 1
        os.makedirs(o, exist_ok=True); shutil.move(t, z)
    finally: shutil.rmtree(w, ignore_errors=True)
    if drin and len(rel) > 2 and rel[1] == "quelle": d = projekt(rel[0]); akte.eintrag(d, {"art": "druckdatei", "titel": b + ", bearbeitet", "datei": z, "version": akte.aktuelle(d), "notiz": "Von Hand geändert aus " + os.path.basename(p)}, akte_datei(d)); akte_neu(rel[0])
    return {"pfad": z}
def filamente_schreiben(p, z, q):
    g = netzdatei.voll_3mf(p); dr = json.loads(zipfile.ZipFile(p).read(druckdaten.KONF)).get("printer_settings_id", ""); K = druckdaten.katalog(dr); soll = []
    for i, x in enumerate(q["filamente"]):
        a = g["filamente"][i] if i < len(g["filamente"]) else None
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(x["farbe"])): raise Fehler("Farben als #RRGGBB angeben")
        if x["profil"] not in K and not (a and a["profil"] == x["profil"]): raise Fehler(f"„{x['profil']}“ gibt es für {dr or 'diesen Drucker'} nicht")
        soll.append({"farbe": x["farbe"], "profil": None if a and a["profil"] == x["profil"] else x["profil"]})
    druckdaten.schreibe(p, z, soll, {(str(t["objekt"]), str(t["teil"])): int(t["nr"]) for t in q.get("teile") or []})
def a_filamente_setzen(q):
    """Andere Filamente oder Zuordnung in eine 3MF schreiben. Das Ergebnis ist immer eine eigene Datei „… (Filamente).3mf“, die Vorlage bleibt unberührt."""
    p = modelldatei(q["pfad"])
    b = os.path.splitext(os.path.basename(p))[0]; o = os.path.dirname(p); rel = os.path.relpath(p, DATEN).replace("\\", "/").split("/")
    if len(rel) > 2 and rel[1] == "quelle" and rel[2] in ("original", "quellen"): o = os.path.join(DATEN, rel[0], "quelle", "eigene")
    z = p if b.endswith("(Filamente)") else os.path.join(o, b + " (Filamente).3mf"); filamente_schreiben(p, z, q)
    if not rel[0].startswith("..") and len(rel) > 2 and rel[1] == "quelle":
        d = projekt(rel[0]); r = os.path.relpath(z, d).replace("\\", "/")
        if not any(e["datei"] == r for e in akte.info(d)["eintraege"]): akte.eintrag(d, {"art": "druckdatei", "titel": b + ", andere Filamente", "datei": z, "version": akte.aktuelle(d), "notiz": "Gleiche Form wie " + os.path.basename(p)}, akte_datei(d)); akte_neu(rel[0])
    return {"pfad": z}
def a_ki_filamente_setzen(q):
    p = in_quelle(q["id"], q["datei"]); g = netzdatei.voll_3mf(p); F = [{"profil": x["profil"], "farbe": x["farbe"]} for x in g["filamente"]]
    if not F: raise Fehler("Diese 3MF enthält keine Filamentangaben")
    for x in q.get("filamente") or []:
        n = int(x["nr"])
        if not 1 <= n <= len(F) + 1: raise Fehler(f"Filamente der Reihe nach ergänzen, als Nächstes Nummer {len(F) + 1}")
        if n > len(F): F.append({"profil": druckdaten.STANDARD, "farbe": "#8A949E"})
        F[n - 1].update({k: x[k] for k in ("profil", "farbe") if x.get(k)})
    T = []
    for name, n in (q.get("teile") or {}).items():
        t = [t for t in g["teile"] if name.lower() in t["name"].lower()]
        if not t: raise Fehler(f"Kein Teil mit „{name}“ im Namen")
        T += [{"objekt": x["objekt"], "teil": x["teil"], "nr": n} for x in t]
    r = a_filamente_setzen({"pfad": p, "filamente": F, "teile": T}); melde_alle({"art": "projekt", "id": q["id"]}); return {"datei": os.path.relpath(r["pfad"], quelle(q["id"])).replace("\\", "/"), "filamente": F}
def a_slicen(q):
    """Slict jetzt und wartet darauf. Schon bekannte Ergebnisse von Bambu Studio gelten weiter, solange die Datei gleich ist."""
    p = modelldatei(q["pfad"]); g = netzdatei.voll_3mf(p) if p.lower().endswith(".3mf") else None
    if not g: raise Fehler("Slicen geht nur mit 3MF-Dateien")
    N = {f["nr"]: f for f in g["filamente"]}; nur = q.get("nur") or range(1, min(int(q.get("platten") or 1), max(1, len(g["platten"])), 36) + 1); r = []
    for n in nur:
        x = LAGER.lies(p).get(n)
        if not x or x.get("quelle") != "bambu" or x["fehler"]: x = LAGER.merke(p, n)
        pl = g["platten"][n - 1] if n <= len(g["platten"]) else {}
        r.append({"name": pl.get("name") or pl.get("inhalt", ""), **x, "zeit": f"{x['zeit'] // 3600} h {x['zeit'] % 3600 // 60} min", "sekunden": x["zeit"], "filamente": [{**f, "typ": N.get(f["nr"], {}).get("typ", ""), "farbe": N.get(f["nr"], {}).get("farbe", "")} for f in x["filamente"]]})
    return {"platten": r}
def a_oeffnen(q):
    p = erlaubt(q["pfad"])
    if q["womit"] == "wahl": p = modelldatei(p); os.environ.get("STUDIO_TEST") or subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", p]); return {}      # Windows fragt nach dem Programm
    if q["womit"] == "bambu":
        if not os.path.exists(BAMBU): raise Fehler("Bambu Studio ist auf diesem PC nicht installiert")
        p, hin = fuer_mich(modelldatei(p)); os.environ.get("STUDIO_TEST") or subprocess.Popen([BAMBU, p]); return {"hinweis": hin, "pfad": p}
    elif os.path.isdir(p): os.startfile(p)
    else: subprocess.Popen(f'explorer /select,"{p}"')
    return {}
def a_bild(q): schreib(vkey(modelldatei(q["pfad"])), base64.b64decode(q["png"].split(",")[-1])); return {}
def a_drucker(q): return {"drucker": druckdaten.drucker(), "wahl": mein_drucker(q.get("id")), "bett": druckdaten.bett(einst()["drucker"]), "satz": drucker_satz(q.get("id")), **{k: einst().get(k) for k in ("freigabe", "web_sprache", "mw_sprache", "mw_ziel", "mw_original", "mw_titel", "mw_text")}}
def a_platte(q): return {"platte": druckdaten.platte(float(q["b"]), float(q["t"]), mein_drucker()["name"])}
def drucker_satz(i=None): m, b = mein_drucker(i), druckdaten.bett(einst()["drucker"]); return f"Bambu Lab {m['name']}, Druckraum {b[0]:.0f} × {b[1]:.0f} × {b[2]:.0f} mm, {str(m['duese']).replace('.', ',')}-mm-Düse" + (" (High Flow)" if m["fluss"] == "high" else "")
def a_einstellungen(q):
    with sperre:
        e = {**einst(), **{k: v for k, v in q.items() if k in ("ordner", "favoriten", "chatwahl")}}
        if "drucker" in q:
            if q["drucker"] not in [x["profil"] for d in druckdaten.drucker() for x in d["duesen"]]: raise Fehler("Diesen Drucker kennt Bambu Studio auf diesem PC nicht")
            e["drucker"] = q["drucker"]
        if "fluss" in q: e["fluss"] = "high" if q["fluss"] == "high" else "standard"
        if e["fluss"] not in druckdaten.arten(e["drucker"]): e["fluss"] = "standard"
        if "freigabe" in q: e["freigabe"] = "alle" if q["freigabe"] == "alle" else "fragen"
        if q.get("update") in ("auto", "melden", "aus"): e["update"] = q["update"]
        if q.get("sprache") in ("de", "en"): orte.SPRACHE[0] = q["sprache"]       # gemerkt wird sie in der App (sprache.txt)
        if isinstance(q.get("selbst"), bool): e["selbst"] = q["selbst"]
        if isinstance(q.get("export_weg"), dict): e["export_weg"] = {k: str(v) for k, v in q["export_weg"].items() if k in ("projekt", "datei", "modell", "modelldatei")}
        if q.get("web_sprache") in WEBSPRACHEN: e["web_sprache"] = q["web_sprache"]
        if "rollen" in q: e["rollen"] = filamentliste(q["rollen"], e["drucker"])[:60] or e["rollen"][:1]
        for o in e["ordner"]:
            if not os.path.isdir(o): raise Fehler(f"Den Ordner „{o}“ gibt es nicht")
        schreib(EINST, e)
        return e

UPDATE = "melden"
def a_update(q):
    """Stand der Updates. tu: pruefen (lädt nur bei „automatisch“), laden, sonst nur nachsehen. Aus dem Quelltext gestartet gibt es keine."""
    update.ORT[0] = os.path.realpath(q["ort"]); wahl = einst().get("update", UPDATE); r = {"wahl": wahl, "version": q["version"], "eigen": hasattr(update, "schluessel_setzen"), "schluessel": bool(update.schluessel())}
    if not (update.TEST or os.path.exists(os.path.join(HIER, "dateien.txt"))): return {**r, "update": {"stand": "fest"}}
    if q.get("tu") in ("pruefen", "laden"): threading.Thread(target=update.pruefe, args=(q["version"], q["tu"] == "laden" or wahl == "auto"), daemon=True).start()
    return {**r, "update": dict(update.STAND)}
def a_update_bereit(q): return {"datei": update.bereit()}

AKTION = {k[2:]: v for k, v in list(globals().items()) if k.startswith("a_")}

# ---------- Leitungen ----------
# Die App startet diesen Dienst und spricht mit ihm über stdin/stdout, je Zeile ein JSON: {"nr", "was", "q"} -> {"nr", "gut"} oder {"nr", "fehler"}; ohne nr ist es eine Meldung.
# Claudes Werkzeuge (mcp_studio.py) kommen über eine Windows-Pipe mit Schlüssel dazu. Es gibt keinen Webserver und keinen offenen Port.
def a_vorschau(q):
    """Pfad des Vorschaubilds von Projekt, Version oder Datei, leer wenn es keins gibt."""
    if "id" in q: f = os.path.join(projekt(q["id"]), *(("bilder", re.sub(r"\W", "", q["stand"]) + ".png") if q.get("stand") else ("vorschau.png",))); return {"bild": f if os.path.exists(f) else ""}
    p = modelldatei(q["pfad"]); f = vkey(p)
    if os.path.exists(f): return {"bild": f}
    if p.lower().endswith(".3mf") and not os.path.normcase(os.path.realpath(p)).startswith(os.path.normcase(os.path.realpath(DATEN))):   # eigene Projekte: echtes Bild statt des Platzhalters in der Datei
        f = f[:-4] + "_datei.png"
        if os.path.exists(f): return {"bild": f}
        try: d = netzdatei.bild_3mf(p)
        except Exception: d = None
        if d: schreib(f, d); return {"bild": f}
    return {"bild": ""}
def a_chatbild(q):
    f = os.path.join(chatort(q["id"]), "bilder", str(q["n"]))
    if not re.fullmatch(r"chat_\w+\.(png|jpg|webp)", str(q["n"])) or not os.path.isfile(f): raise Fehler("Das Bild gibt es nicht mehr")
    return {"bild": f}
def a_bilddatei(q):
    p = erlaubt(q["pfad"])
    if not p.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) or not os.path.isfile(p): raise Fehler("Das Bild gibt es nicht mehr")
    return {"bild": p}
AKTION.update(vorschau=a_vorschau, chatbild=a_chatbild, bilddatei=a_bilddatei)

def melde_alle(e): sende(e)
def fuehre(was, q):
    f = AKTION.get(was)
    try:
        if not f: raise Fehler("Unbekannt: " + str(was))
        return {"gut": f(q if isinstance(q, dict) else {})}
    except (Fehler, versionen.GitFehler, ValueError) as e: return {"fehler": str(e)}
    except Exception as e: traceback.print_exc(); return {"fehler": f"Unerwarteter Fehler: {type(e).__name__}: {e}"}

raus = threading.Lock()
def sende(d):
    z = json.dumps(d, ensure_ascii=False).encode() + b"\n"
    with raus: AUS.write(z); AUS.flush()
def horche(l):
    from multiprocessing import AuthenticationError
    def bediene(c):
        try:
            while True: was, q = json.loads(c.recv_bytes()); c.send_bytes(json.dumps(fuehre(was, q), ensure_ascii=False).encode())
        except (EOFError, OSError, ValueError): c.close()
    while True:
        try: c = l.accept()
        except (AuthenticationError, EOFError, OSError): time.sleep(.05); continue
        threading.Thread(target=bediene, args=(c,), daemon=True).start()

if __name__ == "__main__":
    from multiprocessing.connection import Listener
    a = argparse.ArgumentParser(); a.add_argument("--daten", help="anderer Projektordner"); a = a.parse_args()
    PY = os.path.join(os.path.dirname(sys.executable), "python.exe") if sys.executable.lower().endswith("pythonw.exe") else sys.executable
    os.makedirs(CACHE, exist_ok=True)
    # Eigene Kopien der Leitungen: was sonst auf stdout schreibt (CAD-Kern, Bambu Studio), landet im Protokoll statt zwischen den Antworten
    AUS = os.fdopen(os.dup(1), "wb"); EIN = os.fdopen(os.dup(0), "rb"); prot = os.open(os.path.join(CACHE, "protokoll.txt"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC); nul = os.open(os.devnull, os.O_RDONLY); os.dup2(nul, 0); os.dup2(prot, 1); os.dup2(prot, 2)
    sys.stdout = sys.stderr = open(1, "w", encoding="utf-8", buffering=1, closefd=False)
    import secrets
    pipe, key = rf"\\.\pipe\3d-studio-{secrets.token_hex(8)}", secrets.token_hex(24)
    l = Listener(pipe, authkey=key.encode()); schreib(LEITUNG := os.path.join(CACHE, "leitung.json"), {"pipe": pipe, "schluessel": key}); threading.Thread(target=horche, args=(l,), daemon=True).start()
    claude_chat.DRUCKER[0] = drucker_satz; druckdaten.MERK[0] = CACHE; LAGER = druckdaten.Lager(os.path.join(CACHE, "druck"), druck_gemeldet); threading.Thread(target=druckdaten.katalog, args=(einst()["drucker"],), daemon=True).start(); KERN = Kern(); threading.Thread(target=dauersichern, daemon=True).start()
    update.MELDE[0] = lambda: sende({"art": "update", "update": dict(update.STAND)})
    sende({"art": "bereit"}); topf = ThreadPoolExecutor(16)
    def tu(z):
        try: d = json.loads(z)
        except ValueError: return
        sende({"nr": d.get("nr"), **fuehre(d.get("was"), d.get("q") or {})})
    for z in EIN: topf.submit(tu, z)
    alles_sichern()                                                         # die App ist zu
    if (lies(LEITUNG) or {}).get("pipe") == pipe: os.remove(LEITUNG)
    KERN.p and KERN.p.kill(); os._exit(0)
