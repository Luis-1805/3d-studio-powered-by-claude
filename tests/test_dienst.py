"""Startet den Dienst mit leerem Projektordner und prüft Speichern, Import, Export, Bambu-Slicen und Zugriffsschutz. Aufruf: python tests/test_dienst.py"""
import base64, json, os, queue, subprocess, sys, tempfile, threading, time
H = os.path.dirname(os.path.abspath(__file__)); D = tempfile.mkdtemp(); K = tempfile.mkdtemp()

srv = subprocess.Popen([sys.executable, os.path.join(H, "..", "dienst.py"), "--daten", D], env={**os.environ, "STUDIO_KORB_TEST": K, "STUDIO_TEST": "1", "STUDIO_BAMBU_KONF": os.path.join(K, "bambu.conf"), "STUDIO_CLAUDE_TEST": os.path.join(H, "claude_attrappe.py")}, stdin=subprocess.PIPE, stdout=subprocess.PIPE); ok = 0; schlecht = []
def soll(n, w):
    global ok
    if w: ok += 1
    else: schlecht.append(n)
NR, WARTET, ER, sl = [0], {}, [], threading.Lock()
def lese():
    for z in srv.stdout:
        d = json.loads(z); (WARTET.pop(d["nr"]).put(d) if "nr" in d else ER.append(d))
threading.Thread(target=lese, daemon=True).start()
def ruf(p, d=None):
    q = queue.Queue()
    with sl: NR[0] += 1; n = NR[0]; WARTET[n] = q; srv.stdin.write((json.dumps({"nr": n, "was": p.removeprefix("/api/"), "q": d or {}}) + "\n").encode()); srv.stdin.flush()
    r = q.get(timeout=180); return (200, r["gut"]) if "gut" in r else (404 if r["fehler"].startswith("Unbekannt: ") else 400, r)
try:
    v = next(x for x in json.load(open(os.path.join(H, "..", "daten", "vorlagen.json"), encoding="utf-8")) if x["name"] == "Dose mit Deckel")
    s, r = ruf("/api/neu", {"name": "Test: Dose/1", "doc": v}); i = r["id"]; soll("Name bereinigt", s == 200 and ":" not in i and "/" not in i)
    doc = r["doc"]; doc["params"][0]["wert"] = "90"; soll("Speichern", ruf("/api/speichern", {"id": i, "doc": doc})[0] == 200); soll("Laden", ruf("/api/laden", {"id": i})[1]["doc"]["params"][0]["wert"] == "90")
    ruf("/api/version", {"id": i, "art": "sichern", "notiz": "passt"}); vs = ruf("/api/version", {"id": i, "art": "liste"})[1]["versionen"]; soll(f"Version {vs}", [x["text"] for x in vs][0] == "passt" and "Projekt angelegt" in vs[-1]["text"] and ruf("/api/version", {"id": i, "art": "laden", "version": vs[0]["id"]})[1]["doc"]["params"][0]["wert"] == "90")
    b = ruf("/api/bauen", {"id": i, "doc": doc})[1]; soll("Maße", [round(k["rahmen"][3] - k["rahmen"][0], 3) for k in b["koerper"]] == [90, 90]); soll("Cache", all("netz" not in k for k in ruf("/api/bauen", {"id": i, "doc": doc, "bekannt": [k["key"] for k in b["koerper"]]})[1]["koerper"]))
    doc.update(filamente=[{"profil": "Bambu PETG Basic", "farbe": "#8A949E"}, {"profil": "Bambu PETG HF", "farbe": "#3E8E7E"}], filament={"a4": 2})
    for zus in (False, True):
        s, e = ruf("/api/export", {"id": i, "doc": doc, "mf3": True, "step": True, "zusammen": zus, "koerper": [{"id": "a1", "farbe": "#8A949E", "lage": "x+y+z"}, {"id": "a4", "farbe": "#3E8E7E", "lage": "x+y+z"}]}); soll(f"Export {zus}: {e}", s == 200 and len(e["dateien"]) == 5)
        s, g = ruf("/api/slicen", {"pfad": e["mf3"]}); print("Slicen zweifarbig:", g); soll(f"Slicen {zus}", s == 200 and g["platten"][0].get("gramm"))
    n = ruf("/api/netz", {"pfad": e["mf3"]})[1]["teile"]; soll("3MF zurücklesen", len(n) == 2 and n[1]["farbe"].upper() == "#3E8E7E" and abs(n[0]["volumen"] - b["koerper"][0]["volumen"]) < 60)
    g = ruf("/api/netz", {"pfad": e["mf3"]})[1]; soll(f"Plattenname und Filamente {g['platten']} {g['filamente']}", g["platten"][0]["name"].startswith("Test") and [(f["typ"], f["profil"]) for f in g["filamente"]] == [("PETG", "Bambu PETG Basic"), ("PETG", "Bambu PETG HF")] and all(t["platte"] == 0 and t["rahmen"][0] > 0 and t["rahmen"][3] < 256 for t in g["teile"]))
    # Verschiedene Kunststoffe: eigene Platten mit Namen, Druckdaten im Hintergrund
    dm = {**doc, "filamente": [{"profil": "Bambu PETG Basic", "farbe": "#8A949E"}, {"profil": "Bambu PLA Matte", "farbe": "#FFFFFF"}]}; s, em = ruf("/api/export", {"id": i, "doc": dm, "mf3": True, "koerper": [{"id": "a1", "lage": "x+y+z"}, {"id": "a4", "lage": "x+y+z"}]}); g = ruf("/api/netz", {"pfad": em["mf3"]})[1]
    soll(f"Zwei Platten {g['platten']}", em["platten"] == 2 and sorted(p["name"] for p in g["platten"]) == ["Deckel", "Dose"] and g["platten"][1]["x"] > 300 and {t["platte"] for t in g["teile"]} == {0, 1} and all(g["platten"][t["platte"]]["x"] < t["rahmen"][0] < g["platten"][t["platte"]]["x"] + 256 for t in g["teile"]))
    d = ruf("/api/druck", {"pfad": em["mf3"], "platten": 2, "rechne": True})[1]; soll("Druck wartet", len(d["offen"]) == 2)
    for _ in range(90):
        d = ruf("/api/druck", {"pfad": em["mf3"], "platten": 2})[1]
        if not d["offen"]: break
        time.sleep(1)
    soll(f"Druckdaten {d}", d["summe"]["platten"] == 2 and d["summe"]["zeit"] > 600 and len(d["summe"]["filamente"]) == 2 and abs(sum(f["gramm"] for f in d["summe"]["filamente"]) - d["summe"]["gramm"]) < .1)
    s, u = ruf("/api/druck_entwurf", {"id": i, "doc": dm, "koerper": [{"id": "a1", "lage": "x+y+z"}]}); soll(f"Entwurf {u}", s == 200 and u["anzahl"] == 1); ruf("/api/druck", {"pfad": u["pfad"], "ende": True})
    t = g["teile"][0]; s, u = ruf("/api/filamente_setzen", {"pfad": em["mf3"], "filamente": [{"profil": "Bambu ABS", "farbe": "#112233"}, {"profil": "Bambu PLA Matte", "farbe": "#FFFFFF"}, {"profil": "Bambu ASA", "farbe": "#445566"}], "teile": [{"objekt": t["objekt"], "teil": t["teil"], "nr": 3}]}); g2 = ruf("/api/netz", {"pfad": u.get("pfad", em["mf3"])})[1]
    soll(f"Filamente setzen {u} {g2['filamente']}", s == 200 and [f["typ"] for f in g2["filamente"]] == ["ABS", "PLA", "ASA"] and g2["teile"][0]["filament"] == 3 and u["pfad"] != em["mf3"]); x = ruf("/api/slicen", {"pfad": u["pfad"], "nur": [t["platte"] + 1]})[1]["platten"][0]; soll(f"Umgestellte Datei slict {x}", x["gramm"] and not x["fehler"] and x["filamente"][0]["typ"] == "ASA")
    soll("Falsches Filament", ruf("/api/filamente_setzen", {"pfad": em["mf3"], "filamente": [{"profil": "Unfug", "farbe": "#112233"}]})[0] == 400)
    # Teile und Platten einer 3MF löschen und umbenennen
    ae = lambda p, **k: ruf("/api/datei_aendern", {"pfad": p, **k}); kn = lambda t: {k: t[k] for k in ("objekt", "instanz", "teil")}; tt = g["teile"]
    s, u = ae(em["mf3"], weg=[kn(tt[0])], namen=[{**kn(tt[1]), "name": "Kappe & Ü"}]); g3 = ruf("/api/netz", {"pfad": u.get("pfad", em["mf3"])})[1]; soll(f"Teil gelöscht {u}", s == 200 and u["pfad"].endswith("(bearbeitet).3mf") and [t["name"] for t in g3["teile"]] == ["Kappe & Ü"] and len(g3["platten"]) == 2 and os.path.exists(em["mf3"]))
    s, u = ae(em["mf3"], platten_weg=[1], platten={"2": "Rest"}, filamente=[{"profil": "Bambu PETG Basic", "farbe": "#112233"}, {"profil": "Bambu PLA Matte", "farbe": "#00FF00"}]); g3 = ruf("/api/netz", {"pfad": u.get("pfad", em["mf3"])})[1]; b0_ = min(g3["teile"][0]["rahmen"][0], g3["teile"][0]["rahmen"][1])
    soll(f"Platte gelöscht {u} {g3['platten']}", s == 200 and [(p["nr"], p["name"]) for p in g3["platten"]] == [(1, "Rest")] and len(g3["teile"]) == 1 and g3["teile"][0]["platte"] == 0 and 0 <= b0_ < 256 and g3["filamente"][1]["farbe"].upper()[:7] == "#00FF00"); x = ruf("/api/slicen", {"pfad": u["pfad"]})[1]["platten"][0]; soll(f"Rest slict {x}", x["gramm"] and not x["fehler"])
    n0_ = len(os.listdir(K)); s, r = ae(u["pfad"], namen=[{**kn(g3["teile"][0]), "name": "Neu"}], ziel="gleich"); soll("Datei ersetzt, alte im Papierkorb", s == 200 and r["pfad"] == u["pfad"] and ruf("/api/netz", {"pfad": u["pfad"]})[1]["teile"][0]["name"] == "Neu" and len(os.listdir(K)) == n0_ + 1)
    soll("Letztes Teil bleibt", ae(u["pfad"], weg=[kn(g3["teile"][0])], ziel="gleich")[0] == 400 and ae(u["pfad"], platten_weg=[1])[0] == 400 and ae(em["mf3"], weg=[{"objekt": "999", "instanz": 0, "teil": "1"}])[0] == 400 and len(os.listdir(K)) == n0_ + 1 and not os.listdir(os.path.dirname(u["pfad"])).count("b.3mf"))
    for y in os.listdir(K): os.remove(os.path.join(K, y))
    # Versionsmodell
    V = lambda **k: ruf("/api/version", {"id": i, **k}); nr = lambda: ruf("/api/version", {"id": i, "art": "liste"})[1]["version"]; folge = [nr()]
    for st in ("fix", "klein", "gross"): V(art="sichern", notiz=st, stufe=st); folge.append(nr())
    ruf("/api/eintrag", {"id": i, "art": "testdruck", "titel": "Probe"}); r1 = V(art="liste")[1]["reife"]; V(art="marke", nr=folge[-1], reife="frei"); folge.append(nr())
    for st in ("fix", "klein", "gross"): V(art="sichern", notiz=st, stufe=st); folge.append(nr())
    soll(f"Versionsfolge {folge} {r1}", folge == ["0.1", "0.1.1", "0.2", "0.3", "1.0", "1.0.1", "1.1", "2.0"] and r1 == "test" and V(art="liste")[1]["frei"] == "1.0" and next(e for e in ruf("/api/akte", {"id": i})[1]["eintraege"] if e["titel"] == "Probe")["version"] == "1.0")
    im = ruf("/api/import", {"id": i, "pfad": e["mf3"]})[1]; soll(f"Import {im}", [t["name"] for t in im["teile"]] == ["Dose", "Deckel"] and all(abs(k) < 128 for t in im["teile"] for k in [t["ort"][0] + 128, t["ort"][1] + 128]))
    s, r = ruf("/api/bauen", {"id": i, "doc": {"name": "", "params": [], "schritte": [{"id": "i", "typ": "import", "name": "i", "p": {"datei": im["datei"], "teil": "0", "s": "1"}}, {"id": "l", "typ": "loch", "name": "l", "p": {"ziel": "i", "d": "5", "z": "20"}}]}}); soll("Netz bohren", not r["fehler"] and r["koerper"][0]["volumen"] < n[0]["volumen"])
    soll("Code bricht nicht den Server", ruf("/api/bauen", {"id": i, "doc": {"name": "", "params": [], "schritte": [{"id": "c", "typ": "code", "name": "c", "p": {"code": "import os; os._exit(3)"}}]}})[0] == 400 and ruf("/api/bauen", {"id": i, "doc": doc})[0] == 200)
    soll("Kopie", ruf("/api/duplizieren", {"id": i})[0] == 200); soll("Papierkorb", os.path.isdir(ruf("/api/loeschen", {"id": i})[1]["ort"]))
    # Claude: echte MCP-Werkzeuge, gespieltes Claude-Programm
    P = ruf("/api/neu", {"name": "KI"})[1]["id"]
    def mcp(*rufe, extra=("--projekt",)):
        z = [json.dumps({"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": w, "arguments": a}}) for n, (w, a) in enumerate(rufe)]
        r = subprocess.run([sys.executable, os.path.join(H, "..", "mcp_studio.py"), "--daten", D, *(["--ablage"] if "--ablage" in extra else ["--projekt", P, *[x for x in extra if x == "--code"]])], input="\n".join(z), capture_output=True, text=True, encoding="utf-8", timeout=600); return [json.loads(l)["result"] for l in r.stdout.splitlines()]
    q = lambda i, typ, **p: {"tu": "hinzufuegen", "id": i, "typ": typ, "p": p}
    r = mcp(("projekt_aendern", {"notiz": "Platte mit Loch", "params": [{"name": "B", "wert": 50}], "schritte": [q("platte", "quader", b="B", t=30, h=5), q("loch1", "loch", d=6, z=5)]}),
            ("geometrie", {}), ("projekt_aendern", {"notiz": "Kante", "schritte": [q("rund", "rundung", punkte=[{"m": [25, 15, 2.5]}], r=4)]}), ("projekt_aendern", {"notiz": "zu gross", "schritte": [q("kaputt", "rundung", wahl="alle", r=40)]}),
            ("projekt_aendern", {"notiz": "x", "schritte": [q("f", "quader", breite=3)]}), ("projekt_aendern", {"notiz": "x", "schritte": [q("f", "import", datei="C:/Windows/win.ini")]}), ("ansehen", {}), ("pruefen", {}), ("projekt_aendern", {"notiz": "Breiter", "params": [{"name": "B", "wert": "70"}]}), ("projekt_lesen", {}), ("versionen", {}), ("exportieren", {}))
    T = [x["content"][0].get("text", "") for x in r]; soll("KI baut " + T[0], not r[0].get("isError") and json.loads(T[0])["koerper"][0]["masse"] == [50, 30, 5]); soll("KI Geometrie", "m=[25.0, 15.0, 2.5]" in T[1])
    soll("KI Kante " + T[2], not r[2].get("isError")); soll("KI Fehler abgelehnt " + T[3], r[3].get("isError") and "unverändert" in T[3]); soll("KI unbekanntes Feld", r[4].get("isError") and "breite" in T[4]); soll("KI fremde Datei", bool(r[5].get("isError")))
    soll("KI Bild", len(r[6]["content"][0].get("data", "")) > 5000); soll("KI Prüfung", '"wand"' in T[7]); j = json.loads(T[9]); soll("Rundung wächst mit", j["koerper"][0]["masse"][0] == 70 and "rel" in json.dumps(j["schritte"]) and not j.get("fehler") and [s["id"] for s in j["schritte"]] == ["platte", "loch1", "rund"])
    soll("KI Versionen " + T[10], [z.split("  ")[-1] for z in T[10].splitlines()] == ["Claude: Breiter", "Claude: Kante", "Claude: Platte mit Loch", "Du: Projekt angelegt"]); soll("KI Export " + T[11], '"gramm"' in T[11])
    r = mcp(("version_laden", {"version": T[10].splitlines()[2].split()[0]}), ("projekt_lesen", {}), ("versionen", {})); soll("KI Version laden", json.loads(r[1]["content"][0]["text"])["koerper"][0]["masse"][0] == 50 and len(r[2]["content"][0]["text"].splitlines()) == 5)
    # Code nur mit Freigabe
    import threading; erg = []; code = {"notiz": "Code", "schritte": [q("c", "code", code="teil = Box(3, 3, 3)")]}
    for ja in (False, True):
        th = threading.Thread(target=lambda: erg.append(mcp(("projekt_aendern", code))[0])); th.start(); f = []
        for _ in range(100):
            f = ruf("/api/chat", {"id": P})[1]["freigaben"]
            if f: break
            time.sleep(.1)
        soll("Freigabe gefragt", len(f) == 1 and "Box" in f[0]["code"]); ruf("/api/freigeben", {"nr": f[0]["nr"], "ja": ja}); th.join(60)
    soll("Code abgelehnt/erlaubt", bool(erg[0].get("isError")) and not erg[1].get("isError"))
    # Gleichzeitig geändert, Chat
    l = ruf("/api/laden", {"id": P})[1]; mcp(("projekt_aendern", {"notiz": "a", "params": [{"name": "B", "wert": "44"}]})); l["doc"]["params"][0]["wert"] = "1"; soll("Konflikt erkannt", ruf("/api/speichern", {"id": P, "doc": l["doc"], "basis": l["rev"]})[1].get("konflikt"))
    def chat(t, warte=True):
        s = ruf("/api/chat_senden", {"id": P, "text": t, "kontext": "Auswahl: nichts"})
        for _ in range(300):
            c = ruf("/api/chat", {"id": P})[1]
            if not warte or not c["laeuft"]: break
            time.sleep(.1)
        return s[0], c
    s, c = chat("mach B 60"); soll(f"Chat {c}", s == 200 and [v["wer"] for v in c["verlauf"]] == ["du", "claude", "claude"] and c["verlauf"][1]["werkzeug"] == "projekt_aendern" and "Fertig äöü" in c["verlauf"][2]["text"]); soll("Chat ändert Projekt", ruf("/api/laden", {"id": P})[1]["doc"]["params"][0]["wert"] == "60")
    s, c = chat("weiter"); soll("Sitzung fortgesetzt", "resume=S1" in c["verlauf"][-1]["text"])
    s, c = chat("mit Modell"); soll("Standardmodell", "m=- e=-" in c["verlauf"][-1]["text"] and c["verlauf"][-1]["modell"] == "claude-opus-5-6")
    soll("Unbekanntes Modell", ruf("/api/chat_senden", {"id": P, "text": "x", "modell": "--boese"})[0] == 400 and ruf("/api/chat_senden", {"id": P, "text": "x", "aufwand": "viel"})[0] == 400)
    f = ruf("/api/claude_info", {})[1]; soll(f"Modelle und Limit {f}", [m["genau"] for m in f["modelle"]] == ["claude-opus-5-6", "claude-opus-5-6", "claude-opus-5-5"] and f["limits"][0]["art"] == "sitzung" and f["limits"][0]["prozent"] == 82 and f["limits"][1] == {"art": "woche", "name": "Fable", "prozent": 16, "ende": 0})
    PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    ruf("/api/chat_senden", {"id": P, "text": "frag mich", "modell": "claude-opus-5-5", "aufwand": "high", "bilder": ["data:image/png;base64," + PNG]})
    for _ in range(300):
        c = ruf("/api/chat", {"id": P})[1]
        if not c["laeuft"]: break
        time.sleep(.1)
    V = c["verlauf"]; q0 = next((e for e in V if e.get("art") == "frage"), {}); b0 = next((e for e in V if e.get("art") == "bild"), {}); du = [e for e in V if e["wer"] == "du"][-1]
    soll(f"Modell gewählt {V[-1]}", "m=claude-opus-5-5 e=high" in V[-1]["text"] and c["modell"] == "claude-opus-5-5" and c["aufwand"] == "high"); soll(f"Bild und Frage im Chat {V[-5:]}", b0.get("text") == "So sieht es aus" and [o["titel"] for o in q0["fragen"][0]["optionen"]] == ["2 mm", "3 mm"])
    cb = lambda n: (lambda s, r: (s, open(r["bild"], "rb").read() if s == 200 else b""))(*ruf("/api/chatbild", {"id": P, "n": n})); soll("Chatbilder", cb(b0["bild"])[1][:4] == b"\x89PNG" and cb(du["bilddateien"][0])[1] == base64.b64decode(PNG) and cb("../projekt.json")[0] == 400 and cb("chat_x.png")[0] == 400)
    ruf("/api/chat_senden", {"id": P, "text": "3 mm", "antwort": {"fid": q0["fid"], "wahl": [["3 mm"]]}}); time.sleep(1.5); c = ruf("/api/chat", {"id": P})[1]; soll("Antwort gemerkt", next(e for e in c["verlauf"] if e.get("art") == "frage").get("antwort") == [["3 mm"]])
    # Angehängte Dateien
    O = os.path.join(D, "..", os.path.basename(D) + "_anhang"); os.makedirs(O, exist_ok=True); dp = lambda n, d: (open(os.path.join(O, n), "wb").write(d), os.path.join(O, n))[1]
    ecke = [[0, 0, 0], [9, 0, 0], [0, 9, 0], [0, 0, 9]]; stl = b"solid x\n" + b"".join(b"facet normal 0 0 0\nouter loop\n" + b"".join(b"vertex %d %d %d\n" % tuple(ecke[k]) for k in d) + b"endloop\nendfacet\n" for d in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))) + b"endsolid x\n"
    L = [dp("Datenblatt.pdf", b"%PDF-1.4 x"), dp("Maße.txt", "Breite 40 mm, Höhe ü".encode("cp1252")), dp("liste.csv", "a;b".encode("utf-16")), dp("Teil.stl", stl)]
    def haenge(l, t="zeig anhang"):
        r = ruf("/api/chat_senden", {"id": P, "text": t, "dateien": l})
        for _ in range(300):
            c = ruf("/api/chat", {"id": P})[1]
            if not c["laeuft"]: break
            time.sleep(.1)
        return r, c
    (s, _), c = haenge(L); du = [e for e in c["verlauf"] if e["wer"] == "du"][-1]; B = json.loads([e for e in c["verlauf"] if e.get("text", "").startswith("[{")][-1]["text"]); k = os.path.join(D, P, "import", "Teil.stl")
    soll(f"Dateien im Chat {B}", s == 200 and du["dateien"] == ["Datenblatt.pdf", "Maße.txt", "liste.csv", "Teil.stl"] and [b["type"] for b in B] == ["document", "document", "document", "text", "text"] and B[0]["source"]["media_type"] == "application/pdf" and B[1]["source"]["data"] == "Breite 40 mm, Höhe ü" and B[2]["source"]["data"] == "a;b" and "Teil.stl" in B[3]["text"] and open(k, "rb").read() == stl)
    haenge([L[3]]); soll("Modell nicht doppelt", [x for x in os.listdir(os.path.dirname(k)) if x.startswith("Teil")] == ["Teil.stl"]); soll("Angehängtes Modell importieren", not mcp(("datei_importieren", {"pfad": k}))[0].get("isError"))
    soll("Falsche Dateien", all(haenge([p])[0][0] == 400 for p in (dp("x.exe", b"MZ\0\0"), dp("falsch.pdf", b"kein"), os.path.join(O, "weg.txt"), O))); soll("Modell nicht in der Ablage", ruf("/api/chat_senden", {"id": "_ablage", "text": "x", "dateien": [L[3]]})[0] == 400); [os.remove(os.path.join(O, x)) for x in os.listdir(O)]; os.rmdir(O)
    soll("Frage nur im Chat", bool(mcp(("frage_stellen", {"fragen": [{"frage": "a", "optionen": [{"titel": "b"}, {"titel": "c"}]}]}))[0].get("isError")))
    soll("Kein Leeren des Chats", ruf("/api/chat_neu", {"id": P})[0] == 404 and len(ruf("/api/chat", {"id": P})[1]["verlauf"]) > 2); chat("neu"); n0 = len(ruf("/api/chat", {"id": P})[1]["verlauf"])
    stop = []; leser = [threading.Thread(target=lambda: [(ruf("/api/chat", {"id": P}), time.sleep(.01)) for _ in iter(lambda: bool(stop), True)]) for _ in range(6)]; [x.start() for x in leser]
    for n in range(6): s, c = chat(f"n{n}")
    stop.append(1); [x.join() for x in leser]; soll(f"Keine Antwort geht verloren {len(c['verlauf'])}", len(c["verlauf"]) == n0 + 12)
    s, c = chat("warte", False); soll("Läuft", c["laeuft"] and ruf("/api/chat_senden", {"id": P, "text": "x"})[0] == 400 and ruf("/api/loeschen", {"id": P})[0] == 400); time.sleep(1); ruf("/api/chat_stopp", {"id": P}); time.sleep(1.5); c = ruf("/api/chat", {"id": P})[1]; soll("Angehalten", not c["laeuft"] and "Angehalten" in c["verlauf"][-1]["text"])
    # Versionen mit Namen, Akte
    v = ruf("/api/version", {"id": P, "art": "liste"})[1]["versionen"]; soll(f"Chat bekommt Versionsnamen {v[:2]}", any(x.get("marke", {}).get("titel") == "B auf 60" and x["marke"]["nr"] == "0.1" for x in v))
    r = mcp(("version_abschliessen", {"titel": "Platte 60 breit", "beschreibung": "Test"}), ("akte_eintragen", {"art": "testdruck", "titel": "Erste Probe", "notiz": "0,2 mm Spiel"}), ("projekt_info", {"kategorie": "Werkstatt/Skadis", "status": "test"}), ("akte_lesen", {}), ("projekt_info", {"status": "quatsch"})); A = json.loads(r[3]["content"][0]["text"])
    soll(f"Akte {A}", A["kategorie"] == "Werkstatt / Skadis" and A["status"] == "test" and A["eintraege"][-1]["ergebnis"] == "offen" and A["eintraege"][-1]["version"] and any(e["art"] == "druckdatei" for e in A["eintraege"])); soll("Falscher Status", bool(r[4].get("isError")))
    e = A["eintraege"][-1]["id"]; ruf("/api/eintrag", {"id": P, "eintrag": e, "ergebnis": "gut"}); soll("Ergebnis", ruf("/api/akte", {"id": P})[1]["eintraege"][-1]["ergebnis"] == "gut"); soll("Akte fremde Datei", ruf("/api/eintrag", {"id": P, "titel": "x", "datei": r"C:\Windows\win.ini"})[0] == 400)
    # Skript-Projekt
    C = os.path.join(D, "Skript"); os.makedirs(os.path.join(C, "quelle")); json.dump({"name": "Skript", "art": "code", "params": [], "schritte": []}, open(os.path.join(C, "projekt.json"), "w"))
    bau = "import sys, os; from cad import *\nimport manifold3d as m\nB = 30\nt = m.Manifold.cube([B, 20, 5]); stl(t, 'teil.stl'); print('gebaut', B, sys.argv[1:], [k for k in os.environ if k.startswith('CLAUDE')])\n"
    open(os.path.join(C, "quelle", "bau.py"), "w").write(bau); ruf("/api/version", {"id": "Skript", "art": "sichern", "notiz": "Übernommen"})
    def mcode(*rufe): global P; alt = P; P = "Skript"; r = mcp(*rufe, extra=["--code"]); P = alt; return r
    erg.clear(); th = threading.Thread(target=lambda: erg.append(mcode(("skript_starten", {"skript": "bau.py", "argumente": ["a b"]}))[0])); th.start(); f = []
    for _ in range(100):
        f = ruf("/api/chat", {"id": "Skript"})[1]["freigaben"]
        if f: break
        time.sleep(.1)
    soll(f"Skript fragt {f}", bool(f) and f[0]["art"] == "skript"); ruf("/api/freigeben", {"nr": f[0]["nr"], "ja": True, "immer": True}); th.join(60); T = erg[0]["content"][0]["text"]; soll("Skript läuft " + T, "gebaut 30 ['a b'] []" in T and "teil.stl" in T)
    open(os.path.join(C, "quelle", "bau.py"), "w").write(bau.replace("30", "50")); r = mcode(("skript_starten", {"skript": "bau.py"}), ("skript_starten", {"skript": "../projekt.json"}), ("skript_starten", {"skript": "../../../server.py"}), ("ansehen", {"datei": "teil.stl"}), ("pruefen", {"datei": "teil.stl"}), ("version_abschliessen", {"titel": "Breiter"}), ("versionen", {}), ("leitfaden", {}))
    soll("Dauerhaft erlaubt", "gebaut 50" in r[0]["content"][0]["text"]); soll("Nur im Projekt", bool(r[1].get("isError")) and bool(r[2].get("isError"))); soll("Datei ansehen", len(r[3]["content"][0].get("data", "")) > 3000); soll("Datei prüfen", '"masse": [50' in r[4]["content"][0]["text"]); soll("Leitfaden", len(r[7]["content"][0]["text"]) > 5000)
    z = r[6]["content"][0]["text"].splitlines(); soll(f"Skript-Versionen {z}", "[0.2] Breiter" in z[0] and "[0.1] Übernommen" in z[1]); ruf("/api/version", {"id": "Skript", "art": "laden", "version": z[1].split()[0]}); soll("Skript zurück", "B = 30" in open(os.path.join(C, "quelle", "bau.py")).read())
    # Einzelne Modelle löschen
    Q = os.path.join(C, "quelle"); K0 = len(os.listdir(K))
    for n in ("alt.stl", "neu.stl", "probe.stl", "lies.md"): open(os.path.join(Q, n), "wb").write(b"solid " + n.encode())
    for a, n, no in (("modell", "alt.stl", ""), ("testdruck", "probe.stl", ""), ("modell", "neu.stl", "")): ruf("/api/eintrag", {"id": "Skript", "titel": n, "art": a, "datei": "quelle/" + n, "notiz": no})
    we = lambda *n, **k: ruf("/api/modell_entfernen", {"id": "Skript", "dateien": list(n), **k})
    soll("Skript genannt", we("teil.stl", pruefe=True)[1] == {"skripte": ["bau.py"]} and we("alt.stl", pruefe=True)[1] == {"skripte": []} and os.path.exists(os.path.join(Q, "alt.stl")))
    soll("Löschen nur Modelle im Projekt", [we(n)[0] for n in ("../projekt.json", "bau.py", "CLAUDE.md", "fehlt.stl")] == [400] * 4 and os.path.exists(os.path.join(Q, "bau.py")))
    r = we("alt.stl", "probe.stl")[1]; t = {e["titel"] for e in ruf("/api/akte", {"id": "Skript"})[1]["eintraege"]}; soll(f"Modell gelöscht {r} {t}", r == {"ok": 2, "nicht": []} and not os.path.exists(os.path.join(Q, "alt.stl")) and os.path.exists(os.path.join(Q, "neu.stl")) and len(os.listdir(K)) == K0 + 2 and t >= {"probe.stl", "neu.stl"} and "alt.stl" not in t)
    # Umbenennen, Duplizieren, Notizen
    S_ = lambda a, **k: ruf("/api/" + a, {"id": "Skript", **k}); s, r = S_("modell_umbenennen", datei="neu.stl", name="Halter: rot"); e = next(e for e in S_("akte")[1]["eintraege"] if e["titel"] == "neu.stl"); soll(f"Umbenannt {r} {e}", s == 200 and os.path.basename(r["pfad"]) == "Halter_ rot.stl" and not e["fehlt"] and e["pfad"].lower() == r["pfad"].lower())
    # Aktuelles, Testdrucke, Vorlagen und frühere Fassungen auseinanderhalten
    f5 = ruf("/api/neu", {"name": "Faecher"})[1]["id"]; dq = os.path.join(D, f5, "quelle"); jp = os.path.join(D, f5, "projekt.json"); jj = json.load(open(jp, encoding="utf-8")); jj["art"] = "code"; json.dump(jj, open(jp, "w", encoding="utf-8")); F_ = lambda a, **k: ruf("/api/" + a, {"id": f5, **k})
    def fd(r): os.makedirs(os.path.dirname(os.path.join(dq, r)), exist_ok=True); open(os.path.join(dq, r), "wb").write(b"solid " + r.encode())
    def fa(): return {x["rel"]: x["fach"] for x in F_("dateien", start=True)[1]["dateien"]}
    fd("original/vorlage.3mf"); soll(f"Nur Vorlage {fa()}", fa() == {"original/vorlage.3mf": "modell"})
    fd("eigene/v0.1/Halter.3mf"); fd("eigene/v0.1/halter.stl"); fd("tests/v0.1/Probe.3mf"); F_("version", art="sichern", notiz="Eins"); time.sleep(1.1); fd("eigene/v0.2/Halter.3mf"); fd("tests/v0.2/Probe.3mf"); F_("version", art="sichern", notiz="Zwei")
    soll(f"Fächer {fa()}", fa() == {"original/vorlage.3mf": "vorlage", "eigene/v0.1/Halter.3mf": "alt", "eigene/v0.1/halter.stl": "alt", "tests/v0.1/Probe.3mf": "alt", "eigene/v0.2/Halter.3mf": "modell", "tests/v0.2/Probe.3mf": "test"})
    F_("eintrag", art="testdruck", titel="Probe 1", datei="quelle/tests/v0.1/Probe.3mf", version="0.1"); soll("Offener Testdruck bleibt sichtbar", fa()["tests/v0.1/Probe.3mf"] == "test")
    soll("Von Hand verschoben", F_("modell_fach", datei="eigene/v0.1/Halter.3mf", fach="jetzt")[0] == 200 and fa()["eigene/v0.1/Halter.3mf"] == "modell" and F_("modell_fach", datei="../projekt.json", fach="alt")[0] == 400 and F_("modell_fach", datei="eigene/v0.1/Halter.3mf", fach="x")[0] == 400)
    F_("modell_umbenennen", datei="eigene/v0.1/Halter.3mf", name="Alt"); soll("Fach zieht beim Umbenennen mit", fa()["eigene/v0.1/Alt.3mf"] == "modell"); fd("neu.3mf"); soll("Neues ist sofort da", fa()["neu.3mf"] == "modell")
    s, r = S_("modell_duplizieren", datei="Halter_ rot.stl"); soll(f"Dupliziert {r}", s == 200 and open(r["pfad"], "rb").read() == b"solid neu.stl" and S_("modell_umbenennen", datei="Halter_ rot.stl", name="Halter_ rot Kopie")[0] == 400 and S_("modell_umbenennen", datei="bau.py", name="x")[0] == 400)
    n = os.path.join(Q, "lies.md"); t = S_("dokument", pfad=n)[1]["text"]; soll("Notiz geändert", S_("dokument_schreiben", pfad=n, alt=t, text="Neu\nÜ")[0] == 200 and open(n, encoding="utf-8").read() == "Neu\nÜ" and S_("dokument_schreiben", pfad=n, alt=t, text="x")[0] == 400 and S_("dokument_schreiben", pfad=os.path.join(Q, "bau.py"), alt="", text="x")[0] == 400); soll("Notiz gelöscht", we("lies.md")[1]["ok"] == 1 and not os.path.exists(n))
    for n in os.listdir(K): os.remove(os.path.join(K, n))
    # Aufräumen
    M = os.path.join(D, "..", os.path.basename(D) + "_m"); os.makedirs(M); ruf("/api/einstellungen", {"ordner": [M]})
    for n, x in (("a", b"solid 1"), ("a(2)", b"solid 1"), ("a(3)", b"solid 1"), ("b", b"solid 2")): open(os.path.join(M, n + ".stl"), "wb").write(x)
    k = {d["pfad"]: d["kopie"] for d in ruf("/api/bibliothek", {})[1]["dateien"] if d.get("kopie")}; soll("Kopien erkannt", sorted(os.path.basename(p) for p in k) == ["a(2).stl", "a(3).stl"])
    r = mcp(("ablage_lesen", {}), extra=["--ablage"])[0]["content"][0]["text"]; ids = {z.split(" | ")[1].split("/")[-1]: z.split(" | ")[0] for z in r.splitlines() if ".stl" in z}
    r = mcp(("kategorien_setzen", {"liste": ["Werkstatt", "Auto"]}), ("ablage_ordnen", {"zuordnungen": [{"dateien": [ids["a.stl"], ids["b.stl"]], "kategorie": "Werkstatt / Skadis", "projekt": P, "art": "testdruck"}, {"projekte": [P], "status": "fertig"}]}), ("ablage_ordnen", {"zuordnungen": [{"dateien": ["gibtsnich"], "kategorie": "x"}]}), ("kategorien_setzen", {"umbenennen": {"Werkstatt": "Garage"}}), extra=["--ablage"])
    b = ruf("/api/bibliothek", {})[1]; x = next(d for d in b["dateien"] if d["name"] == "b"); soll(f"Ablage {x} {b['kategorien']}", x["kategorie"] == "Garage / Skadis" and x["projekt"] == P and x["art"] == "testdruck" and "Garage" in b["kategorien"] and "Werkstatt" not in b["kategorien"] and next(p for p in b["projekte"] if p["id"] == P)["status"] == "fertig"); soll("Ablage falsche id", bool(r[2].get("isError"))); soll("Akte zeigt Zuordnung", len(ruf("/api/akte", {"id": P})[1]["zugeordnet"]) == 2)
    s0 = ruf("/api/chat_senden", {"id": "_ablage", "text": "sortiere"})[0]; time.sleep(2); c = ruf("/api/chat", {"id": "_ablage"})[1]; soll(f"Ablage-Chat {c}", s0 == 200 and not c["laeuft"] and "Fertig" in c["verlauf"][-1]["text"]); mcp(("ablage_ordnen", {"zuordnungen": [{"dateien": [ids["b.stl"]], "kategorie": "Falsch"}]}), extra=["--ablage"]); ruf("/api/ablage_zurueck", {}); soll("Sortierung zurück", next(d for d in ruf("/api/bibliothek", {})[1]["dateien"] if d["name"] == "b")["kategorie"] == "Garage / Skadis")
    open(os.path.join(M, "a(3).stl"), "wb").write(b"solid 9"); r = ruf("/api/entfernen", {"pfade": list(k), "behalten": k})[1]; soll(f"Nur echte Kopien {r}", r["ok"] == 1 and len(r["nicht"]) == 1 and sorted(os.listdir(M)) == ["a(3).stl", "a.stl", "b.stl"])
    p = lambda n: os.path.join(M, n); r = ruf("/api/entfernen", {"pfade": [p("a.stl")], "behalten": {p("a.stl"): p("a.stl")}})[1]; soll("Original bleibt", r["ok"] == 0)
    r = ruf("/api/entfernen", {"pfade": [p("a.stl"), p("b.stl"), r"C:\Windows\win.ini"], "projekte": [P]})[1]; soll(f"Mehrere {r}", r["ok"] == 3 and os.listdir(M) == ["a(3).stl"] and len(os.listdir(K)) == 3)
    # Downloads von MakerWorld: Dateien samt Windows-Vermerk legt der Test selbst an, das Studio ruft nichts ab
    import zipfile
    F = os.path.join(M, "dl"); os.makedirs(F); ruf("/api/einstellungen", {"ordner": [F]}); MW_ = "HostUrl=https://makerworld.bblmw.com/x"; pj = lambda: {p["id"]: p["mw"] for p in ruf("/api/bibliothek", {})[1]["projekte"]}; orig = lambda i: sorted(os.listdir(os.path.join(D, i, "quelle", "original")))
    def mf(n, x="", zone=MW_, T=None):
        p = os.path.join(F, n)
        with zipfile.ZipFile(p, "w") as z: [z.writestr(a, b) for a, b in (T or {"3D/3dmodel.model": f"<model>{x}</model>"}).items()]
        if zone is not None: open(p + ":Zone.Identifier", "w").write("[ZoneTransfer]\nZoneId=3\n" + zone)
    mf("Schon da.3mf", "alt"); vor = pj(); time.sleep(3); soll("Ohne Öffnen passiert nichts", pj() == vor); ruf("/api/markt_warten", {})
    mf("Test-Halter (1).3mf"); mf("Kopie.3mf"); mf("Privat.3mf", "p", "HostUrl=about:internet"); mf("Anderswo.3mf", "f", "HostUrl=https://boese.example/makerworld.com"); mf("Selbst.3mf", "s", None); mf("Halb.3mf", "h"); open(os.path.join(F, "Halb.abc.3mf.part"), "w").close()
    mf("teile.zip", T={"a/deckel.stl": "solid d", "../../boese.stl": "solid b", "lies.txt": "x"}); mf("leer.zip", T={"lies.txt": "x"}); open(os.path.join(F, "kaputt.zip"), "wb").write(b"x"); open(os.path.join(F, "kaputt.zip:Zone.Identifier"), "w").write(MW_)
    time.sleep(9); neu = {k: v for k, v in pj().items() if k not in vor}; soll(f"Nur passende Downloads {neu}", len(neu) == 3 and {"Privat", "teile"} < set(neu) and neu.keys() & {"Test-Halter", "Kopie"} and set(map(str, neu.values())) == {"{'link': ''}"}); mi = next(iter(neu.keys() & {"Test-Halter", "Kopie"}))
    soll("Original bleibt im Download-Ordner", os.path.exists(os.path.join(F, "Test-Halter (1).3mf")) and orig(mi) == [mi + ".3mf"]); soll("ZIP", orig("teile") == ["boese.stl", "deckel.stl"] and not os.path.exists(os.path.join(D, "boese.stl")))
    os.remove(os.path.join(F, "Halb.abc.3mf.part")); time.sleep(5); soll("Fertiger Download folgt", "Halb" in pj())
    lk = "https://makerworld.com/de/models/4711-test-halter"; soll("Link merken", ruf("/api/mw_link", {"id": mi, "link": lk + "?from=search#profileId-2"})[1] == {"mw": {"link": lk}} and ruf("/api/laden", {"id": mi})[1]["mw"] == {"link": lk} and ruf("/api/mw_link", {"id": mi, "link": "https://boese.example/makerworld.com/models/4711"})[0] == 400)
    la = lambda n, l: ruf("/api/download", {"pfad": os.path.join(F, n), "link": l}); l2 = "https://makerworld.com/en/models/99-x"; mf("Direkt.3mf", "d"); r = la("Direkt.3mf", l2 + "#profileId-3")[1]; soll(f"Direkter Download {r}", r["neu"] and pj()[r["projekt"]] == {"link": l2})
    mf("Profil B.3mf", "d2"); r2 = la("Profil B.3mf", "https://makerworld.com/de/models/99"); soll(f"Gleiche Seite, gleiches Projekt {r2}", r2[1]["projekt"] == r["projekt"] and not r2[1]["neu"] and orig(r["projekt"]) == ["Direkt.3mf", "Profil B.3mf"]); soll("Gleiche Datei nur einmal", not la("Direkt.3mf", l2)[1]["neu"] and len(orig(r["projekt"])) == 2)
    open(os.path.join(F, "bild.png"), "wb").write(b"x"); soll("Kein Modell", la("bild.png", l2)[0] == la("fehlt.stl", l2)[0] == 400); n0 = set(pj()); time.sleep(5); soll(f"Nicht doppelt gemeldet {set(pj()) - n0}", set(pj()) == n0)
    soll("Kein Abruf von MakerWorld", all(ruf("/api/" + n, {})[0] == 404 for n in ("mw_suchen", "mw_laden", "mw_konto", "mw_sammlungen", "claude_anmelden")))
    sys.path.insert(0, os.path.join(H, "..")); import claude_chat; soll("Claude gesperrt", "makerworld.com" in claude_chat.GESPERRT)
    lg = ruf("/api/neu", {"name": "X2D Cable Management & Filament Track Switch Mount – eigene Fassung"}); soll(f"Langer Name {lg}", lg[0] == 200 and lg[1]["id"] == lg[1]["id"].strip() and ruf("/api/laden", {"id": lg[1]["id"]})[0] == 200)
    import glob, shutil; m3 = glob.glob(os.path.join(D, "**", "export", "**", "*.3mf"), recursive=True)[0]
    sys.path.insert(0, os.path.join(H, "..")); import netzdatei, numpy as np
    g = {"bett": [180, 180], "drucker": "A1 mini 0.4 mm", "platten": [{"x": 0, "y": 0}, {"x": 216, "y": 0}], "teile": [{"platte": 0, "v": np.array([[90., 90, 0]])}, {"platte": 1, "v": np.array([[306., 90, 0]])}]}; netzdatei.auf_bett(g, [256, 256], "X2D")
    soll(f"Fremde Platten auf eigenem Bett {g}", g["bett"] == [256, 256] and g["fremd"] == "A1 mini" and np.allclose(g["teile"][0]["v"], [[128, 128, 0]]) and np.allclose(g["teile"][1]["v"], [[128 + 307.2, 128, 0]]) and abs(g["platten"][1]["x"] - 307.2) < .01)
    soll("Bett kommt vom eigenen Drucker", ruf("/api/bibliothek", {})[1]["bett"] == [256, 256, 261] and ruf("/api/netz", {"pfad": m3})[1]["bett"] == [256, 256])
    j = ruf("/api/neu", {"name": "Zuordnung", "doc": {"farben": {"a1": "#112233", "a4": "#445566"}}})[1]["id"]
    # Alte Projekte mit einer Farbe je Körper
    ruf("/api/speichern", {"id": j, "doc": {"name": j, "params": [], "schritte": [], "farben": {"a1": "#112233", "a4": "#445566"}}}); n = ruf("/api/laden", {"id": j})[1]["doc"]
    soll(f"Alte Farben {n}", "farben" not in n and [n["filamente"][n["filament"][k] - 1]["farbe"] for k in ("a1", "a4")] == ["#112233", "#445566"])
    # Druckerwahl
    st = lambda **k: ruf("/api/einstellungen", k); D0 = ruf("/api/drucker", {})[1]; soll("Druckerliste", {"X2D", "A1 mini", "P1S"} <= {d["name"] for d in D0["drucker"]} and D0["wahl"]["name"] == "X2D" and D0["bett"][0] == 256)
    alt_i = i; i = ruf("/api/neu", {"name": "Druckerwahl"})[1]["id"]
    soll("Unbekannter Drucker", st(drucker="Bambu Lab Z9 0.4 nozzle")[0] == 400); mk = lambda b: {"name": "D", "params": [], "schritte": [{"id": "a", "typ": "quader", "name": "a", "p": {"b": str(b), "t": "30", "h": "4"}}, {"id": "b", "typ": "quader", "name": "b", "p": {"b": "20", "t": "20", "h": "4", "x": "150"}}], "filamente": [{"profil": "Bambu PETG Basic", "farbe": "#8A949E"}, {"profil": "Bambu PETG HF", "farbe": "#3E8E7E"}], "filament": {"b": 2}}
    ex = lambda b, **k: ruf("/api/export", {"id": i, "doc": mk(b), "mf3": True, "koerper": [{"id": "a", "lage": "x+y+z"}, {"id": "b", "lage": "x+y+z"}], **k}); soll("Zu groß für X2D", ex(300)[0] == 400)
    for dr, b, maxb in (("Bambu Lab A1 mini 0.4 nozzle", 100, 180), ("Bambu Lab H2D 0.4 nozzle", 300, 350)):
        soll("Drucker " + dr, st(drucker=dr)[0] == 200 and ruf("/api/bibliothek", {})[1]["bett"][0] == maxb and (lambda g: (g["name"], g["duese"]))(ruf("/api/bibliothek", {})[1]["geraet"]) == (dr[10:-11], 0.4)); s, e = ex(b); print("Export", dr, e) if s != 200 else 0; soll(f"Export {dr} {e}", s == 200)
        g = ruf("/api/netz", {"pfad": e["mf3"]})[1]; x = ruf("/api/slicen", {"pfad": e["mf3"]})[1]["platten"][0]; m = g["platten"][0]; soll(f"Bett {g['bett']} {g['drucker']} {g['fremd']}", g["bett"][0] == maxb and dr[10:].split(" 0")[0] in g["drucker"] and not g["fremd"] and all(m["x"] <= t["rahmen"][0] and t["rahmen"][3] <= m["x"] + maxb for t in g["teile"]))
        soll(f"Slicen {x}", x["gramm"] > 0 and not x["fehler"] and not x["warnung"] and [f["typ"] for f in x["filamente"]] == ["PETG", "PETG"])
    st(drucker="Bambu Lab A1 mini 0.4 nozzle"); soll("Zu groß für A1 mini", ex(200)[0] == 400)
    kn = ruf("/api/pruefen", {"id": i, "doc": mk(200)})[1]["koerper"]; soll("Prüfung kennt den Druckraum", [k["bett"] for k in kn] == [False, True])
    erg.clear(); st(drucker="Bambu Lab X2D 0.4 nozzle"); soll("Zurück auf X2D", ex(100)[0] == 200 and ruf("/api/drucker", {})[1]["wahl"] == D0["wahl"])
    # High Flow, Düse je Projekt
    import zipfile; cf = lambda p: json.loads(zipfile.ZipFile(p).read("Metadata/project_settings.config")); ge = lambda: ruf("/api/akte", {"id": i})[1]["geraet"]; du = lambda x: ruf("/api/info", {"id": i, "duese": x})[0]
    st(fluss="high"); e = ex(100)[1]; c = cf(e["mf3"]); x = ruf("/api/slicen", {"pfad": e["mf3"]})[1]["platten"][0]; soll(f"High Flow {c['nozzle_volume_type']} {x}", c["nozzle_volume_type"] == ["High Flow"] * 2 and x["gramm"] and not x["fehler"]); st(drucker="Bambu Lab A1 0.4 nozzle"); soll("A1 ohne High Flow", ruf("/api/drucker", {})[1]["wahl"]["fluss"] == "standard"); st(drucker="Bambu Lab X2D 0.4 nozzle", fluss="standard")
    soll("Düse je Projekt", du({"mm": "0.6", "fluss": "high"}) == 200 and (ge()["duese"], ge()["fluss"]) == (.6, "high") and ruf("/api/bibliothek", {})[1]["geraet"]["duese"] == .4 and "0,6-mm-Düse (High Flow)" in ruf("/api/drucker", {"id": i})[1]["satz"] and du({"mm": "0.2", "fluss": "high"}) == 400 and du({"mm": "9"}) == 400)
    e = ex(100)[1]; c = cf(e["mf3"]); x = ruf("/api/slicen", {"pfad": e["mf3"]})[1]["platten"][0]; soll(f"Export mit Projektdüse {c['printer_settings_id']} {x}", c["printer_settings_id"] == "Bambu Lab X2D 0.6 nozzle" and c["nozzle_volume_type"] == ["High Flow"] * 2 and x["gramm"] and not x["fehler"])
    st(drucker="Bambu Lab A1 mini 0.4 nozzle"); soll("Düse wandert mit dem Drucker", (ge()["name"], ge()["duese"], ge()["fluss"]) == ("A1 mini", .6, "standard")); st(drucker="Bambu Lab X2D 0.4 nozzle"); du(None); soll("Wieder allgemein", ge()["duese"] == .4)
    # Original eines fremden Druckers: beim Öffnen auf den eigenen umstellen
    st(drucker="Bambu Lab P1S 0.4 nozzle"); e = ex(100)[1]; st(drucker="Bambu Lab X2D 0.4 nozzle"); import shutil; og = os.path.join(D, mi, "quelle", "original", "p1s.3mf"); shutil.copyfile(e["mf3"], og); h0 = open(og, "rb").read(); r = ruf("/api/oeffnen", {"pfad": og, "womit": "bambu"})[1]
    soll(f"Umgestellt {r}", r["hinweis"] and "text" in r["hinweis"] and cf(r["pfad"])["printer_settings_id"] == "Bambu Lab X2D 0.4 nozzle" and cf(r["pfad"])["filament_colour"] == ["#8A949E", "#3E8E7E"] and open(og, "rb").read() == h0 and "eigene" in r["pfad"]); soll("Eigene Dateien bleiben", ruf("/api/oeffnen", {"pfad": e["mf3"], "womit": "bambu"})[1] == {"hinweis": None, "pfad": os.path.realpath(e["mf3"])})
    pl = ruf("/api/platte", {"b": 256, "t": 256})[1]["platte"]; soll("Druckplatte von Bambu", pl and len(pl["stl"]) > 1000 and len(pl["schrift"]) == 2 and ruf("/api/platte", {"b": 123, "t": 9})[1]["platte"] is None)
    i = alt_i
    # Andere Projekte lesen und Teile übernehmen
    P = "Druckerwahl"; ruf("/api/speichern", {"id": P, "doc": mk(100)}); nz = ruf("/api/neu", {"name": "Ziel"})[1]["id"]; tx = lambda r: r["content"][0].get("text", "")
    def an(ziel, *rufe, code=False): global P; alt = P; P = ziel; r = mcp(*rufe, extra=["--code"] if code else []); P = alt; return r
    r = an(nz, ("projekte_liste", {}), ("anderes_projekt_lesen", {"projekt": P}), ("anderes_projekt_lesen", {"projekt": "Skript"}), ("anderes_projekt_lesen", {"projekt": "Skript", "datei": "bau.py"}), ("anderes_projekt_ansehen", {"projekt": P}), ("anderes_projekt_lesen", {"projekt": "Skript", "datei": "../projekt.json"}), ("anderes_projekt_lesen", {"projekt": "../x"}), ("anderes_projekt_lesen", {"projekt": nz}), ("aus_projekt_uebernehmen", {"projekt": P, "teile": ["b"]}), ("aus_projekt_uebernehmen", {"projekt": "Skript", "datei": "teil.stl"}), ("aus_projekt_uebernehmen", {"projekt": P, "teile": ["zz"]}))
    soll(f"Projektliste {tx(r[0])[:200]}", "Skript-Projekt" in tx(r[0]) and P in tx(r[0]) and '"Ziel"' not in tx(r[0])); soll(f"Fremdes lesen {[tx(x)[:90] for x in r[1:4]]}", '"schritte"' in tx(r[1]) and "bau.py" in tx(r[2]) and "teil.stl" in tx(r[2]) and "Manifold.cube" in tx(r[3])); soll("Fremdes ansehen", len(r[4]["content"][0].get("data", "")) > 3000); soll("Fremdzugriff begrenzt", all(r[n].get("isError") for n in (5, 6, 7, 10)))
    kz = ruf("/api/bauen", {"id": nz, "doc": ruf("/api/laden", {"id": nz})[1]["doc"]})[1]["koerper"]; mz = sorted(tuple(round(k["rahmen"][n + 3] - k["rahmen"][n]) for n in range(3)) for k in kz); soll(f"Übernommen {tx(r[8])[:150]} {tx(r[9])[:150]} {mz}", mz == [(20, 20, 4), (50, 20, 5)]); soll("Quelle unverändert", len(ruf("/api/laden", {"id": P})[1]["doc"]["schritte"]) == 2)
    r = an("Skript", ("aus_projekt_uebernehmen", {"projekt": P, "teile": ["a"]}), code=True); soll(f"Ins Skript-Projekt {tx(r[0])}", "uebernommen/" in tx(r[0]) and os.listdir(os.path.join(D, "Skript", "quelle", "uebernommen"))[0].endswith(".step"))
    # Modell ohne Druck, Druckversion und andere Formate
    qa = {"id": "a1", "typ": "quader", "name": "Rumpf", "p": {"b": "40", "t": "20", "h": "10"}}; mo = ruf("/api/neu", {"name": "Schiff", "zweck": "modell"})[1]["id"]; ruf("/api/speichern", {"id": mo, "doc": {**ruf("/api/laden", {"id": mo})[1]["doc"], "schritte": [qa, {**qa, "id": "a2", "name": "Mast", "p": {"b": "2", "t": "2", "h": "30", "z": "10", "op": "neu"}}]}})
    la = lambda i: ruf("/api/laden", {"id": i})[1]; soll("Zweck", la(mo)["zweck"] == "modell" and la(P)["zweck"] == "druck" and next(p for p in ruf("/api/bibliothek")[1]["projekte"] if p["id"] == mo)["zweck"] == "modell")
    vor = la(mo)["doc"]; dv = ruf("/api/druckversion", {"id": mo, "faktor": 2, "koerper": ["a1", "a2"]})[1]["id"]; x = la(dv); bk = ruf("/api/bauen", {"id": dv, "doc": x["doc"]})[1]["koerper"]; ma = sorted(round(k["rahmen"][3] - k["rahmen"][0]) for k in bk)
    soll(f"Druckversion {dv} {ma}", ma == [4, 80] and max(k["rahmen"][5] for k in bk) == 80 and (x["zweck"], x["vorlage"]) == ("druck", mo) and la(mo)["druckversion"] == dv and la(mo)["doc"] == vor and ruf("/api/druckversion", {"id": mo})[1]["id"] == dv)
    d2 = ruf("/api/druckversion", {"id": mo, "faktor": 1, "koerper": [], "neu": True})[1]["id"]; soll("Neue Druckversion", d2 != dv and la(mo)["druckversion"] == d2)
    nn = ruf("/api/umbenennen", {"id": mo, "name": "Segler"})[1]["id"]; soll(f"Verweise nach Umbenennen {nn}", la(d2)["vorlage"] == nn); ruf("/api/loeschen", {"id": d2}); soll("Druckversion weg", not la(nn).get("druckversion"))
    Z = os.path.join(D, "Zielordner"); os.makedirs(Z); al = lambda a, **k: ruf("/api/speichern_als", {"art": a, "ziel": os.path.join(Z, "x y." + a), **k}); pk = dict(id=nn, doc=vor, koerper=[{"id": "a1", "farbe": "#C2473D"}, {"id": "a2", "farbe": "#3E8E7E"}]); r = {a: al(a, **pk) for a in ("stl", "3mf", "obj", "glb", "step")}; import trimesh
    gr = lambda f: [round(float(v), 2) for v in sorted(trimesh.load(f).extents)]; soll(f"Formate {r}", all(x[0] == 200 and os.path.getsize(x[1]["pfad"]) > 500 for x in r.values()) and gr(r["stl"][1]["pfad"]) == gr(r["obj"][1]["pfad"]) == [20, 40, 40] and gr(r["glb"][1]["pfad"]) == [.02, .04, .04])
    dz = ruf("/api/netz", {"pfad": r["3mf"][1]["pfad"]})[1]; soll(f"3MF mit Namen und Farben {[(t['name'], t['farbe']) for t in dz['teile']]}", [t["name"] for t in dz["teile"]] == ["Rumpf", "Mast"]); st_ = open(r["step"][1]["pfad"], encoding="utf-8", errors="replace").read(); soll("STEP mit Namen und Farben", "Rumpf" in st_ and "Mast" in st_ and "COLOUR_RGB" in st_)
    w = {a: ruf("/api/speichern_als", {"pfad": r["3mf"][1]["pfad"], "art": a, "ziel": os.path.join(Z, "aus." + a)}) for a in ("stl", "obj", "glb", "3mf")}; soll(f"Datei umwandeln {w}", all(x[0] == 200 for x in w.values()) and gr(w["stl"][1]["pfad"]) == [20, 40, 40]); soll("STL wird kein STEP", ruf("/api/speichern_als", {"pfad": w["stl"][1]["pfad"], "art": "step", "ziel": os.path.join(Z, "n.step")})[0] == 400 and al("exe", **pk)[0] == 400)
    # Filamente aus Bambu Studio auf diesem PC
    json.dump({"presets": {"filaments": ["Bambu PLA Basic @BBL X2D 0.4 nozzle", "Bambu PETG HF @BBL X2D 0.4 nozzle"], "filament_colors": "#C12E1F,#000000"}, "access_code": "GEHEIM2"}, open(os.path.join(K, "bambu.conf"), "w"))
    sp = ruf("/api/spulen", {"tu": "abgleich"})[1]; soll(f"Zuletzt in Bambu Studio {sp}", sp["quelle"] == "pc" and [(x["profil"], x["farbe"]) for x in sp["liste"]] == [("Bambu PLA Basic", "#C12E1F"), ("Bambu PETG HF", "#000000")] and "GEHEIM2" not in json.dumps(sp))
    soll("Selbst bauen", st(selbst=True)[1].get("selbst") is True and st(selbst="ja")[1]["selbst"] is True and st(selbst=False)[1]["selbst"] is False)
    soll("Sprache der Webseite", st(web_sprache="en")[1]["web_sprache"] == "en" and st(web_sprache="unsinn")[1]["web_sprache"] == "en")
    w = {"projekt": "step", "datei": "bambu"}; soll("Letzter Exportweg", st(export_weg={**w, "fremd": "x"})[1]["export_weg"] == w and ruf("/api/bibliothek", {})[1]["export_weg"] == w)
    en = lambda: [f.get("name") for f in ruf("/api/spulen", {"tu": "abgleich"})[1]["liste"]]; vor = st(sprache="unsinn")[0]; soll("Sprache umschalten", vor == 200 and st(sprache="en")[0] == 200 and len(en()) == 2 and st(sprache="de")[0] == 200)
    # Skripte und Code ohne Nachfrage, nur nach Einstellung des Nutzers
    soll("Fragt zuerst", D0["freigabe"] == "fragen" and st(freigabe="unsinn")[1]["freigabe"] == "fragen"); st(freigabe="alle"); P = "Druckerwahl"; r = mcp(("projekt_aendern", {"notiz": "Code 2", "schritte": [q("c2", "code", code="teil = Box(4, 4, 4)")]})); soll(f"Code ohne Frage {r}", not r[0].get("isError")); st(freigabe="fragen")
    # Schutz
    soll("Projektpfad", ruf("/api/laden", {"id": "../x"})[0] == 400); soll("Fremde Datei", ruf("/api/netz", {"pfad": r"C:\Windows\win.ini"})[0] == 400)
    from multiprocessing.connection import Client; from multiprocessing import AuthenticationError; lt = json.load(open(os.path.join(D, "_cache", "leitung.json")))
    def fremd(k):
        try: c = Client(lt["pipe"], authkey=k); c.send_bytes(b'["bibliothek", {}]'); return "gut" in json.loads(c.recv_bytes())
        except (AuthenticationError, OSError, EOFError): return False
    soll("Pipe nur mit Schlüssel", not fremd(b"falsch") and fremd(lt["schluessel"].encode()))
    ns = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace").stdout; soll("Kein offener Port", not [z for z in ns.splitlines() if z.split()[-1:] == [str(srv.pid)]])
finally: srv.kill()
print(ok, "Prüfungen ok"); print("\n".join("FEHLER " + s for s in schlecht)); sys.exit(bool(schlecht))
