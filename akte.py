"""Ordnung im Studio. info.json je Projekt: Kategorie, Status, Beschreibung, benannte Versionen und Einträge (Testdrucke, Druckdateien, Fotos …).
_ablage/ablage.json: Kategorien und die Zuordnung von Modelldateien. Dateien werden dabei nie verschoben oder umbenannt."""
import datetime, hashlib, json, os, re, threading, uuid
import versionen
schloss = threading.RLock()
ARTEN = {"testdruck": "Testdruck", "druckdatei": "Druckdatei", "modell": "Modell", "referenz": "Vorlage / fremdes Modell", "foto": "Foto", "dokument": "Dokument", "notiz": "Notiz"}
STATUS = {"idee": "Idee", "arbeit": "In Arbeit", "test": "Im Test", "fertig": "Fertig", "archiv": "Archiv"}
ERGEBNIS = {"offen": "Ergebnis offen", "gut": "Passt", "teils": "Teilweise", "schlecht": "Passt nicht", "entfaellt": "Überholt, nicht nötig"}

STUFEN = {"gross": "Neuer Aufbau", "klein": "Änderung", "fix": "Korrektur"}
REIFE = {"entwurf": "Entwurf", "test": "Im Test", "frei": "Freigegeben", "weg": "Verworfen"}
def nummer(t): return tuple(int(x) for x in t.split(".")) + (0,) * (2 - t.count(".")) if re.fullmatch(r"\d+\.\d+(\.\d+)?", t or "") else None
def _text(n): return f"{n[0]}.{n[1]}" + (f".{n[2]}" if n[2] else "")
def _alt(i):
    """Frühere fortlaufende Nummern übernehmen: V93 wird 0.93. Vor der ersten Freigabe steht vorn eine 0, so bleibt der Bezug zu alten Dateien und Notizen."""
    um = lambda t: re.sub(r"^V(\d+)$", r"0.\1", t or "")
    for m in i["marken"].values():
        if m["nr"].startswith("V"): m.update(frueher=m["nr"], nr=um(m["nr"]), stufe="klein", reife="entwurf")
    for e in i["eintraege"]: e["version"] = um(e["version"])
    offen = {e["version"] for e in i["eintraege"] if e["art"] == "testdruck" and e["ergebnis"] != "entfaellt"}
    for m in i["marken"].values():
        if m.setdefault("reife", "entwurf") == "entwurf" and m["nr"] in offen: m["reife"] = "test"
    return i

def _lies(p, sonst):
    try:
        with open(p, encoding="utf-8") as f: return {**sonst, **json.load(f)}
    except (OSError, ValueError): return sonst
def _schreib(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True); t = f"{p}.{threading.get_ident()}.tmp"
    with open(t, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    versionen.ersetze(t, p)
def info(d): return _alt(_lies(os.path.join(d, "info.json"), {"kategorie": "", "status": "arbeit", "beschreibung": "", "marken": {}, "eintraege": [], "skripte": False}))
def _wert(v, m, was):
    if v not in m: raise ValueError(f"{was} „{v}“ gibt es nicht. Möglich: {', '.join(m)}")
    return v
def _kat(v): return re.sub(r"\s*/\s*", " / ", re.sub(r"\s+", " ", str(v or ""))).strip(" /")[:80]

def setze(d, q):
    with schloss:
        i = info(d)
        if "kategorie" in q: i["kategorie"] = _kat(q["kategorie"])
        if "status" in q: i["status"] = _wert(q["status"], STATUS, "Den Status")
        if "beschreibung" in q: i["beschreibung"] = str(q["beschreibung"])[:4000]
        if "mw" in q: i["mw"] = q["mw"]
        if "duese" in q: i["duese"] = {"mm": str(q["duese"]["mm"]), "fluss": "high" if q["duese"].get("fluss") == "high" else "standard"} if q["duese"] else None
        if "skripte" in q: i["skripte"] = q["skripte"] is True
        if "zweck" in q: i["zweck"] = "modell" if q["zweck"] == "modell" else "druck"     # modell: nicht zum Drucken gedacht
        for k in ("vorlage", "druckversion"):                                              # Modell und seine Druckversion kennen einander
            if k in q: i[k] = q[k]
        _schreib(os.path.join(d, "info.json"), i); return i

def eintrag(d, q, pruefe=lambda p: p):
    """Anlegen (ohne id), ändern (mit id) oder austragen (loeschen). Austragen löscht nie die Datei."""
    with schloss:
        i = info(d); L = i["eintraege"]; e = next((x for x in L if x["id"] == q.get("id")), None)
        if q.get("id") and e is None: raise ValueError("Diesen Eintrag gibt es nicht")
        if q.get("loeschen"): L.remove(e); _schreib(os.path.join(d, "info.json"), i); return e
        if e is None:
            if not str(q.get("titel") or "").strip(): raise ValueError("Der Eintrag braucht einen Titel")
            e = {"id": uuid.uuid4().hex[:8], "art": "notiz", "titel": "", "datei": "", "version": "", "ergebnis": "", "datum": f"{datetime.date.today():%Y-%m-%d}", "notiz": ""}; L.append(e)
        if "art" in q: e["art"] = _wert(q["art"], ARTEN, "Die Art")
        if q.get("ergebnis"): e["ergebnis"] = _wert(q["ergebnis"], ERGEBNIS, "Das Ergebnis")
        if e["art"] == "testdruck" and not e["ergebnis"]: e["ergebnis"] = "offen"
        if q.get("datei"): e["datei"] = pruefe(str(q["datei"]))
        for k, n in (("titel", 160), ("version", 40), ("notiz", 4000)):
            if k in q: e[k] = str(q[k]).strip()[:n]
        if q.get("datum"): datetime.date.fromisoformat(q["datum"]); e["datum"] = q["datum"]
        _schreib(os.path.join(d, "info.json"), i); return e

def marke(d, titel, text="", wer="Du", stufe="klein", reife=None):
    """Gibt dem jetzigen Stand Nummer und Namen (1.3 – Wand verstärkt). Bis zur ersten Freigabe zählt 0.x, die Freigabe macht daraus 1.0.
    gross: neuer Aufbau oder passt nicht mehr zu früheren Teilen (2.0) · klein: Funktion, Form oder Maß geändert (1.3) · fix: kleine Korrektur, alles passt weiter (1.2.1)"""
    _wert(stufe, STUFEN, "Die Stufe")
    with schloss:
        c = versionen.liste(d, 1)
        if not c: return None
        i = info(d); m = i["marken"].get(c[0]["id"])
        if m is None:
            a = max((nummer(x["nr"]) for x in i["marken"].values() if nummer(x["nr"])), default=None)
            n = (0, 1, 0) if a is None else {"gross": (a[0] + 1, 0, 0) if a[0] else (0, a[1] + 1, 0), "klein": (a[0], a[1] + 1, 0), "fix": (a[0], a[1], a[2] + 1)}[stufe]
            m = i["marken"][c[0]["id"]] = {"nr": _text(n), "stufe": stufe, "reife": "entwurf"}
        m.update(titel=re.sub(r"\s+", " ", str(titel)).strip()[:120] or "Ohne Namen", text=str(text or "").strip()[:2000], wer=wer); _schreib(os.path.join(d, "info.json"), i)
        return aendere_marke(d, m["nr"], {"reife": reife}) if reife else m
def verlauf(d):
    m = info(d)["marken"]; return [{**v, **({"marke": m[v["id"]]} if v["id"] in m else {})} for v in versionen.liste(d)]
def aendere_marke(d, nr, q):
    """Titel, Beschreibung oder Reife einer vorhandenen Version ändern. Die Nummer bleibt."""
    with schloss:
        i = info(d); m = next((x for x in i["marken"].values() if x["nr"] == nr or x.get("frueher") == nr), None)
        if m is None: raise ValueError(f"Die Version {nr} gibt es nicht")
        if "reife" in q:
            m["reife"] = _wert(q["reife"], REIFE, "Die Reife"); n = nummer(m["nr"])
            if m["reife"] == "frei" and n and not n[0] and n == max(filter(None, (nummer(x["nr"]) for x in i["marken"].values()))):      # erste Freigabe
                for e in i["eintraege"]:
                    if e["version"] == m["nr"]: e["version"] = "1.0"
                m.update(frueher=m["nr"], nr="1.0")
        if str(q.get("titel") or "").strip(): m["titel"] = re.sub(r"\s+", " ", str(q["titel"])).strip()[:120]
        if "text" in q: m["text"] = str(q["text"] or "").strip()[:2000]
        _schreib(os.path.join(d, "info.json"), i); return m
def stand(d):
    """Neueste benannte Version und die zuletzt freigegebene."""
    M = [x["marke"] for x in verlauf(d) if "marke" in x]; f = next((m["nr"] for m in M if m.get("reife") == "frei"), "")
    return {"version": M[0]["nr"] if M else "", "reife": M[0].get("reife", "entwurf") if M else "", "frei": f}
def aktuelle(d): return stand(d)["version"]

# ---------- Ablage ----------
kurz = lambda p: hashlib.sha1(os.path.normcase(p).encode()).hexdigest()[:8]
def lade(daten): return _lies(os.path.join(daten, "_ablage", "ablage.json"), {"kategorien": [], "dateien": {}})
def lade_eintrag(a, p): return a["dateien"].get(p, {})
def sichere(daten, a): _schreib(os.path.join(daten, "_ablage", "ablage.json"), a)
def merke(daten):
    """Stand vor einer Sortierung durch Claude, für „Zurücknehmen“."""
    with schloss: a = lade(daten); a["projekte"] = {n: {k: info(os.path.join(daten, n))[k] for k in ("kategorie", "status")} for n in os.listdir(daten) if os.path.exists(os.path.join(daten, n, "projekt.json"))}; _schreib(os.path.join(daten, "_ablage", "vorher.json"), a)
def zurueck(daten):
    with schloss:
        v = _lies(os.path.join(daten, "_ablage", "vorher.json"), {})
        if not v: raise ValueError("Es gibt nichts zurückzunehmen")
        for n, x in v.pop("projekte", {}).items():
            if os.path.exists(os.path.join(daten, n, "projekt.json")): setze(os.path.join(daten, n), x)
        sichere(daten, v); os.remove(os.path.join(daten, "_ablage", "vorher.json"))
def ordne(daten, dateien, q):
    """dateien: Pfade. Felder: kategorie, projekt, art, notiz. Leerer Text entfernt die Angabe."""
    with schloss:
        a = lade(daten)
        if q.get("art"): _wert(q["art"], ARTEN, "Die Art")
        for p in dateien:
            e = a["dateien"].setdefault(p, {})
            for k in ("kategorie", "projekt", "art", "notiz"):
                if k in q: e[k] = _kat(q[k]) if k == "kategorie" else str(q[k] or "")[:1000]
            for k in [k for k, v in e.items() if not v]: del e[k]
            if not e: del a["dateien"][p]
        sichere(daten, a)
def umbenannt(daten, alt, neu):
    """Datei hat einen neuen Pfad: Zuordnung zieht mit."""
    with schloss:
        a = lade(daten); g = os.path.normcase(alt); a["dateien"] = {neu if os.path.normcase(k) == g else k: v for k, v in a["dateien"].items()}; sichere(daten, a)
def kategorien(daten, neu=None, umbenennen=None):
    with schloss:
        a = lade(daten)
        if neu is not None: a["kategorien"] = list(dict.fromkeys(filter(None, map(_kat, neu))))
        for alt, n in (umbenennen or {}).items():
            um = lambda k: _kat(_kat(n) + k[len(alt):]) if k == alt or k.startswith(alt + " / ") else k
            a["kategorien"] = list(dict.fromkeys(filter(None, map(um, a["kategorien"]))))
            for e in a["dateien"].values():
                if "kategorie" in e: e["kategorie"] = um(e["kategorie"])
            for x in os.listdir(daten):
                d = os.path.join(daten, x)
                if os.path.exists(os.path.join(d, "projekt.json")) and um(info(d)["kategorie"]) != info(d)["kategorie"]: setze(d, {"kategorie": um(info(d)["kategorie"])})
        sichere(daten, a)
def projektname(daten, alt, neu):
    with schloss:
        a = lade(daten)
        for e in a["dateien"].values():
            if e.get("projekt") == alt: e["projekt"] = neu
        sichere(daten, a)
