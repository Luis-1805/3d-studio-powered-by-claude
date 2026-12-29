"""Prüft das Weiterbauen in Skript-Projekten: Bearbeitungen auf Skript-Teilen, Maße im Skript, Neubauen, Claude-Werkzeuge. Aufruf: python tests/test_skript.py [Ordner behalten]"""
import json, os, queue, subprocess, sys, tempfile, threading, time
H = os.path.dirname(os.path.abspath(__file__)); Z = os.path.join(H, ".."); sys.path.insert(0, Z); import skriptmass
D = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(); K = tempfile.mkdtemp(); ok = 0; schlecht = []
def soll(n, w):
    global ok
    if w: ok += 1
    else: schlecht.append(n)
# Maße lesen und setzen
q = "# Kopf\r\nB, T, H = 40, 30, 20.5  # Breite, Tiefe, Höhe\r\nWAND = -2.4 # „Wand“ größer\r\nk = 3\r\nÜBER = 1; X = 2\r\nX = 3\r\nR = B / 2\r\nAN = True\r\nA = C = 4\r\ndef f():\r\n    INNEN = 5\r\n".encode()
L = skriptmass.lies(q); soll(f"Maße lesen {L}", [(m["name"], m["wert"], m["notiz"]) for m in L] == [("B", "40", "Breite"), ("T", "30", "Tiefe"), ("H", "20.5", "Höhe"), ("WAND", "-2.4", "„Wand“ größer"), ("ÜBER", "1", "")])
n = skriptmass.setze(q, "T", 32.25); soll("Maß setzen", n == q.replace(b"30,", b"32.25,")); soll("Negativ", skriptmass.setze(q, "WAND", 3) == q.replace(b"-2.4", b"3")); soll("BOM", skriptmass.setze(b"\xef\xbb\xbfA = 1\n", "A", 2) == b"\xef\xbb\xbfA = 2\n")
for a in (("X", 1), ("FEHLT", 1), ("B", float("nan")), ("B", 1e9)):
    try: skriptmass.setze(q, *a); schlecht.append(f"Setzt {a}")
    except ValueError: ok += 1
soll("Kaputtes Skript", skriptmass.lies(b"B = (") == [])

srv = subprocess.Popen([sys.executable, os.path.join(Z, "dienst.py"), "--daten", D], env={**os.environ, "STUDIO_KORB_TEST": K, "STUDIO_TEST": "1", "STUDIO_BAMBU_KONF": os.path.join(K, "bambu.conf"), "STUDIO_CLAUDE_TEST": os.path.join(H, "claude_attrappe.py")}, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
NR, WARTET, sl = [0], {}, threading.Lock()
def lese():
    for z in srv.stdout:
        d = json.loads(z)
        if "nr" in d: WARTET.pop(d["nr"]).put(d)
threading.Thread(target=lese, daemon=True).start()
def ruf(p, **d):
    a = queue.Queue()
    with sl: NR[0] += 1; n = NR[0]; WARTET[n] = a; srv.stdin.write((json.dumps({"nr": n, "was": p, "q": d}) + "\n").encode()); srv.stdin.flush()
    r = a.get(timeout=240); return r["gut"] if "gut" in r else r
def mcp(*rufe):
    e = "".join(json.dumps({"id": n, "method": "tools/call", "params": {"name": a, "arguments": b}}) + "\n" for n, (a, b) in enumerate(rufe))
    r = subprocess.run([sys.executable, os.path.join(Z, "mcp_studio.py"), "--daten", D, "--projekt", "Skript", "--code"], input=e.encode(), capture_output=True); return [json.loads(z)["result"] for z in r.stdout.decode().splitlines()]
text = lambda r: r["content"][0].get("text", "")
def schritt(i, typ, **p): return {"id": i, "typ": typ, "name": i, "aktiv": True, "p": {**json.load(open(os.path.join(Z, "vorgaben.json"), encoding="utf-8"))[typ]["vorgabe"], **p}}
vol = lambda r: {k["id"]: round(k["volumen"]) for k in r["koerper"]}
try:
    C = os.path.join(D, "Skript"); Q = os.path.join(C, "quelle"); os.makedirs(Q); json.dump({"name": "Skript", "art": "code", "params": [], "schritte": []}, open(os.path.join(C, "projekt.json"), "w"))
    open(os.path.join(Q, "halter.py"), "w", encoding="utf-8", newline="\n").write("""import sys, os, json
from modell import *
B, T, H = 40, 30, 20   # Breite, Tiefe, Höhe
LOCH = 6               # Bohrung
t = Box(B, T, H, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Cylinder(LOCH / 2, 100)
speichern(t, "halter")
speichern(Pos(100, 0, 5) * Cylinder(8, 10), "stift", lage="x+y+z")
import cad
cad.stl(m3.Manifold.cube([B, 10, 5]), "netz.stl")
json.dump({"titel": "Halter", "filamente": [{"farbe": "#8A949E"}], "objekte": [{"name": n, "pos": [x, 100], "drehung": 0, "teile": [{"name": n, "stl": n + ".stl", "filament": 1}]} for n, x in (("halter", 60), ("stift", 40), ("netz", 170))]}, open("spec.json", "w"))
print("gebaut", B)
""")
    ruf("version", id="Skript", art="sichern", notiz="Übernommen"); ruf("info", id="Skript", skripte=True)
    m = ruf("masse", id="Skript"); soll(f"Maße im Projekt {m}", m["skripte"][0]["skript"] == "halter.py" and len(m["skripte"][0]["masse"]) == 4 and m["bauen"] == []); soll("Ohne Bauplan", "Claude" in ruf("neu_bauen", id="Skript").get("fehler", ""))
    r = mcp(("skript_starten", {"skript": "halter.py"}), ("skript_starten", {"skript": "ausgabe.py", "argumente": ["spec.json", "Halter"]})); soll(f"Skripte laufen {[text(x)[-600:] for x in r]}", all('"ergebnis": 0' in text(x) for x in r)); print(os.listdir(Q))
    m = ruf("masse", id="Skript"); soll(f"Bauplan {m}", m["bauen"] == ["halter.py", "ausgabe.py"] and not m["offen"])
    # Einzelne STL mit STEP daneben: exakt
    a = ruf("aufsatz", id="Skript", datei="halter.stl"); doc = a["doc"]; S = doc["schritte"]; soll(f"Aufsatz {a}", len(S) == 1 and S[0]["p"]["datei"] == "quelle/halter.step" and doc["quelle"] == "halter.stl")
    b = ruf("bauen", id="Skript", doc=doc); v0 = vol(b)["halter"]; soll(f"Exakt {b['fehler']}", b["koerper"][0]["art"] == "exakt" and abs(v0 - (24000 - 565)) < 3)
    S += [schritt("bohrung", "loch", ziel="halter", x="12", y="0", z="H1", d="4", tiefe="0"), schritt("ecken", "rundung", ziel="halter", wahl="punkte", punkte=[{"m": [20, 15, 10]}], r="3")]; doc["params"] = [{"name": "H1", "wert": "50", "notiz": ""}]
    b = ruf("bauen", id="Skript", doc=doc, mit_doc=True); soll(f"Schritte {b['fehler']}", not b["fehler"] and vol(b)["halter"] < v0 - 200); doc = b["doc"]
    s = ruf("speichern", id="Skript", auf=a["auf"], doc=doc, basis=a["rev"]); soll(f"Speichern {s}", s.get("rev") not in (None, a["rev"])); soll("Konflikt", ruf("speichern", id="Skript", auf=a["auf"], doc={**doc, "params": []}, basis=a["rev"]) == {"konflikt": True})
    soll("Hauptprojekt unberührt", json.load(open(os.path.join(C, "projekt.json"))) == {"name": "Skript", "art": "code", "params": [], "schritte": []}); d = ruf("dateien", id="Skript", start=True); soll(f"Liste {d['bearbeitungen']}", d["bearbeitungen"] == [{"id": "halter", "name": "halter", "quelle": "halter.stl", "schritte": 2, "fehlt": False}])
    soll("Wieder öffnen", ruf("aufsatz", id="Skript", datei="halter.stl")["doc"] == doc); soll("Fremde Namen", all("fehler" in ruf("laden", id="Skript", auf=x) for x in ("../projekt", "..\\projekt", "fehlt")))
    # Maß ändern und neu bauen: Die Schritte wandern mit
    alt = open(os.path.join(Q, "halter.py"), encoding="utf-8").read(); m = ruf("mass_setzen", id="Skript", skript="halter.py", name="B", alt="40", wert=60); soll(f"Maß geändert {m}", m["offen"] and m["skripte"][0]["masse"][0]["wert"] == "60" and open(os.path.join(Q, "halter.py"), encoding="utf-8").read() == alt.replace("= 40,", "= 60,"))
    soll("Veraltet", "inzwischen" in ruf("mass_setzen", id="Skript", skript="halter.py", name="B", alt="40", wert=70).get("fehler", "")); g = ruf("neu_bauen", id="Skript"); soll(f"Neu gebaut {g}", g.get("gut") and [x["passt"] for x in g["bearbeitungen"]] == [True] and "Halter.3mf" in " ".join(g["neue_dateien"])); soll("Wieder aktuell", not ruf("masse", id="Skript")["offen"])
    b = ruf("bauen", id="Skript", doc=doc); r = b["koerper"][0]["rahmen"]; soll(f"Folgt dem Skript {r} {b['fehler']}", r[3] - r[0] == 60 and not b["fehler"]); vn = [x["text"] for x in ruf("version", id="Skript", art="liste")["versionen"]]; soll(f"Versionstext {vn[:4]}", "B 40 → 60" in vn and any("Bearbeitung" in x for x in vn))
    # Passt ein Schritt nicht mehr, sagt es das Studio
    p = os.path.join(Q, "halter.py"); gut = open(p, encoding="utf-8").read(); open(p, "w", encoding="utf-8", newline="\n").write(gut.replace("t = Box(B, T, H, align=(Align.CENTER, Align.CENTER, Align.MIN))", "t = extrude(Circle(30), H)")); g = ruf("neu_bauen", id="Skript"); f = g["bearbeitungen"][0]; soll(f"Unpassend gemeldet {f}", not f["passt"] and "ecken" in f["fehler"] and "bohrung" not in f["fehler"])
    open(p, "w", encoding="utf-8", newline="\n").write(gut + "raise SystemExit('kaputt')\n"); g = ruf("neu_bauen", id="Skript"); soll(f"Fehler im Skript {g}", g["gut"] is False and "kaputt" in g["ausgabe"]); open(p, "w", encoding="utf-8", newline="\n").write(gut); soll("Wieder gut", ruf("neu_bauen", id="Skript")["gut"])
    # 3MF mit mehreren Teilen
    mf = next(x["rel"] for x in ruf("dateien", id="Skript")["dateien"] if x["typ"] == "3mf"); e = ruf("aufsatz", id="Skript", datei=mf, teile=[2]); s = e["doc"]["schritte"]; soll(f"Nur ein Teil {s}", len(s) == 1 and s[0]["p"]["tn"] == "netz" and s[0]["p"]["datei"].endswith(".3mf"))
    e = ruf("aufsatz", id="Skript", datei=mf, teile=[0, 1, 2]); s = e["doc"]["schritte"]; b = ruf("bauen", id="Skript", doc=e["doc"]); art = {k["id"]: k["art"] for k in b["koerper"]}; soll(f"Rest dazu {art} {b['fehler']}", art == {"netz": "netz", "halter": "exakt", "stift": "exakt"} and all(a["rahmen"][3] < b_["rahmen"][0] or b_["rahmen"][3] < a["rahmen"][0] or a["rahmen"][4] < b_["rahmen"][1] or b_["rahmen"][4] < a["rahmen"][1] for a in b["koerper"] for b_ in b["koerper"] if a is not b_) and all(abs(k["rahmen"][2]) < 1e-3 for k in b["koerper"])); soll(f"Filament {e['doc']['filamente']}", len(e["doc"]["filamente"]) >= 1)
    # Umbenennen zieht mit, Löschen warnt
    n = ruf("modell_umbenennen", id="Skript", datei="netz.stl", name="platte"); a2 = ruf("aufsatz", id="Skript", datei="platte.stl"); ruf("modell_umbenennen", id="Skript", datei="platte.stl", name="netz"); x = ruf("laden", id="Skript", auf=a2["auf"])["doc"]; soll(f"Umbenannt {x}", x["quelle"] == "netz.stl" and x["schritte"][0]["p"]["datei"] == "quelle/netz.stl"); soll("Löschen nennt Bearbeitung", any("Bearbeitung" in t for t in ruf("modell_entfernen", id="Skript", dateien=["netz.stl"], pruefe=True)["skripte"]))
    # Export und Entwurf
    x = ruf("export", id="Skript", auf=a["auf"], doc=doc, mf3=True, step=True, koerper=[{"id": "halter", "lage": "x+y+z"}]); soll(f"Export {x}", os.path.basename(x.get("mf3", "")) == "halter.3mf")
    # Claude
    r = mcp(("bearbeitungen_lesen", {}), ("bearbeitungen_lesen", {"bearbeitung": "halter"}), ("bearbeitung_aendern", {"bearbeitung": "halter", "notiz": "Loch größer", "schritte": [{"tu": "aendern", "id": "bohrung", "p": {"d": 5}}]}), ("bearbeitung_ansehen", {"bearbeitung": "halter", "pruefen": True}), ("bearbeitung_geometrie", {"bearbeitung": "halter"}), ("bearbeitung_aendern", {"bearbeitung": "halter", "notiz": "x", "schritte": [{"tu": "aendern", "id": "ecken", "p": {"r": 500}}]}), ("bearbeitung_anlegen", {"datei": "stift.stl"}), ("bearbeitung_loeschen", {"bearbeitung": "stift"}), ("skript_starten", {"skript": "halter.py"}), ("bearbeitung_aendern", {"notiz": "x"}), ("anleitung", {}))
    soll("Claude liest", '"eigene_schritte": 2' in text(r[0]) and '"bohrung"' in text(r[1])); soll("Claude ändert " + text(r[2])[:200], '"uebernommen": true' in text(r[2]) and ruf("laden", id="Skript", auf="halter")["doc"]["schritte"][1]["p"]["d"] == "5"); soll("Claude sieht", len(r[3]["content"][0].get("data", "")) > 3000 and "ueberhang" in r[3]["content"][1]["text"].lower()); soll("Geometrie", "ante" in text(r[4]))
    soll("Fehler bleibt draußen", r[5].get("isError") and ruf("laden", id="Skript", auf="halter")["doc"]["schritte"][2]["p"]["r"] == "3"); soll("Anlegen " + text(r[6])[:200], '"bearbeitung": "stift"' in text(r[6]) and not os.path.exists(os.path.join(C, "aufsatz", "stift.json"))); soll("Skript meldet Bearbeitungen", "bearbeitungen_des_nutzers" in text(r[8])); soll("Ohne Angabe", r[9].get("isError")); soll("Anleitung", "rundung" in text(r[10]))
    # Versionen halten Skript und Bearbeitung zusammen
    V = ruf("version", id="Skript", art="liste")["versionen"]; erst = V[-1]["id"]; vor = next(v["id"] for v in V if v["text"] == "Loch größer"); ruf("version", id="Skript", art="laden", version=erst); soll("Zurück ohne Bearbeitung", ruf("dateien", id="Skript")["bearbeitungen"] == [] and "= 40," in open(p, encoding="utf-8").read())
    ruf("version", id="Skript", art="laden", version=vor); soll("Zurück mit Bearbeitung", ruf("laden", id="Skript", auf="halter")["doc"]["schritte"][1]["p"]["d"] == "5" and "= 60," in open(p, encoding="utf-8").read())
    ruf("aufsatz_weg", id="Skript", auf="halter"); soll("Gelöscht", "fehler" in ruf("laden", id="Skript", auf="halter"))
    if len(sys.argv) > 1: ruf("version", id="Skript", art="laden", version=vor); ruf("neu_bauen", id="Skript")
finally:
    srv.stdin.close(); srv.wait(30)
print(f"{ok} Prüfungen bestanden", "FEHLT: " + "\n  ".join(schlecht) if schlecht else "")
sys.exit(bool(schlecht))
