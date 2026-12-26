"""Vorschauen: anlegen über die echten Claude-Werkzeuge, mitwachsen, Umgebung, Fundstücke aus Claude Code. Aufruf: python tests/test_vorschau.py"""
import base64, json, os, queue, shutil, struct, subprocess, sys, tempfile, threading
H = os.path.dirname(os.path.abspath(__file__)); D = tempfile.mkdtemp(); ok = 0; schlecht = []
srv = subprocess.Popen([sys.executable, os.path.join(H, "..", "dienst.py"), "--daten", D], env={**os.environ, "STUDIO_TEST": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE); NR, WARTET, ER, sl = [0], {}, [], threading.Lock()
def soll(n, w):
    global ok
    if w: ok += 1
    else: schlecht.append(n)
def lese():
    for z in srv.stdout: d = json.loads(z); (WARTET.pop(d["nr"]).put(d) if "nr" in d else ER.append(d))
threading.Thread(target=lese, daemon=True).start()
def ruf(was, **d):
    q = queue.Queue()
    with sl: NR[0] += 1; WARTET[NR[0]] = q; srv.stdin.write((json.dumps({"nr": NR[0], "was": was, "q": d}) + "\n").encode()); srv.stdin.flush()
    r = q.get(timeout=180); return r.get("gut", {"FEHLER": r.get("fehler")})
def mcp(P, *rufe, code=False):
    z = [json.dumps({"jsonrpc": "2.0", "id": n, "method": "tools/call", "params": {"name": w, "arguments": a}}) for n, (w, a) in enumerate(rufe)]
    r = subprocess.run([sys.executable, os.path.join(H, "..", "mcp_studio.py"), "--daten", D, "--projekt", P, *(["--code"] if code else [])], input="\n".join(z), capture_output=True, text=True, encoding="utf-8", timeout=600); return [json.loads(l)["result"] for l in r.stdout.splitlines()]
def stl(p, x=0.0, g=10.0):
    e = [(x + g * (i & 1), g * (i >> 1 & 1), g * (i >> 2)) for i in range(8)]; F = [(0, 2, 1), (1, 2, 3), (4, 5, 6), (5, 7, 6), (0, 1, 4), (1, 5, 4), (2, 6, 3), (3, 6, 7), (0, 4, 2), (2, 4, 6), (1, 3, 5), (3, 7, 5)]
    b = b"\0" * 80 + struct.pack("<I", 12) + b"".join(struct.pack("<12fH", 0, 0, 0, *e[a], *e[c], *e[d], 0) for a, c, d in F); open(p, "wb").write(b); return b
try:
    P = ruf("neu", name="Halter")["id"]; q = lambda i, typ, **p: {"id": i, "typ": typ, "p": p}
    teile = [{"name": "Halter", "farbe": "#c6613f", "koerper": ["platte"], "pos": ["B/2", 0, 0]}, {"name": "Rohr (geschätzt)", "farbe": "#7fa7c9", "deckkraft": .3, "fremd": True, "schritte": [q("r", "zylinder", d="B/2", h=80)], "drehung": [90, 0, 0], "pos": [0, 0, 30]}]
    r = mcp(P, ("projekt_aendern", {"notiz": "Platte", "params": [{"name": "B", "wert": 50}], "schritte": [{"tu": "hinzufuegen", **q("platte", "quader", b="B", t=30, h=5)}]}), ("vorschau_zeigen", {"name": "Eingebaut", "text": "Mit Rohr", "teile": teile}), ("vorschau_zeigen", {"name": "Kaputt", "teile": [{"name": "x", "koerper": ["gibtsnicht"]}]}),
            ("vorschau_zeigen", {"name": "Code", "teile": [{"name": "x", "schritte": [q("c", "code", code="1")]}]}), ("vorschau_zeigen", {"name": "Fremd", "teile": [{"name": "x", "datei": "C:/Windows/win.ini"}]}), ("vorschau_zeigen", {"name": "Zwei", "teile": [{"name": "x", "koerper": ["platte"], "datei": "a.stl"}]}), ("vorschau_zeigen", {"name": "Eingebaut"}), ("vorschauen_lesen", {}))
    T = [x["content"][0].get("text", "") for x in r]; soll("anlegen " + T[1], not r[1].get("isError") and [round(x) for x in json.loads(T[1])["teile"][0]["rahmen"]] == [0, -15, 0, 50, 15, 5]); v = json.loads(T[1]); soll("Bild", len(base64.b64decode(r[1]["content"][1]["data"])) > 3000); open(os.path.join(tempfile.gettempdir(), "vorschau_test.png"), "wb").write(base64.b64decode(r[1]["content"][1]["data"]))
    soll(f"Drehung {v['teile'][1]}", [round(x, 1) for x in v["teile"][1]["rahmen"]] == [-12.5, -80, 17.5, 12.5, 0, 42.5]); soll("abgelehnt " + "|".join(T[2:6]), all(x.get("isError") for x in r[2:6])); soll("nur zeigen", not r[6].get("isError") and json.loads(T[6])["vorschau"] == v["vorschau"]); soll("lesen", '"B/2"' in T[7])
    soll("Ereignis", any(e.get("art") == "vorschau" and e["vorschau"] == v["vorschau"] for e in ER)); L = ruf("vorschauen", id=P)["vorschauen"]; soll(f"Liste {L}", [(x["name"], x["fremd"]) for x in L] == [("Eingebaut", 1)])
    n = ruf("vorschau_netz", id=P, vorschau=v["vorschau"]); soll("Netz", [(k["name"], k["deckkraft"], k["fremd"], "netz" in k) for k in n.get("koerper", [])] == [("Halter", 1.0, False, True), ("Rohr (geschätzt)", .3, True, True)])
    r = mcp(P, ("projekt_aendern", {"notiz": "Breiter", "params": [{"name": "B", "wert": 80}]}), ("vorschau_zeigen", {"vorschau": v["vorschau"], "name": "Am Rohr"})); n = ruf("vorschau_netz", id=P, vorschau=v["vorschau"]); soll("wächst mit", [round(k["rahmen"][3] - k["rahmen"][0]) for k in n["koerper"]] == [80, 40]); soll("umbenannt", n["vorschau"]["name"] == "Am Rohr")
    b = ruf("vorschau_bild", id=P, vorschau=v["vorschau"], png="data:," + base64.b64encode(b"x").decode()); soll("Bild abgelegt", os.path.exists(b["bild"]) and ruf("vorschauen", id=P)["vorschauen"][0]["bild"] == b["bild"]); soll("Name", ruf("vorschau_name", id=P, vorschau=v["vorschau"], name="Neu") == {} and ruf("vorschau_name", id=P, vorschau=v["vorschau"], name=" ")["FEHLER"])
    soll("Versionen", any("Vorschau" in x["text"] for x in ruf("version", id=P, art="liste")["versionen"])); d = ruf("duplizieren", id=P)["id"]; soll("Kopie nimmt Vorschauen mit", len(ruf("vorschauen", id=d)["vorschauen"]) == 1); r = mcp(P, ("vorschau_loeschen", {"vorschau": "Neu"})); soll("löschen", not r[0].get("isError") and ruf("vorschauen", id=P)["vorschauen"] == [] and not os.path.exists(b["bild"]))
    # Skript-Projekt mit Ansichten aus Claude Code
    S = ruf("neu", name="Skript")["id"]; w = os.path.join(D, S, "quelle"); os.makedirs(os.path.join(w, "_bau", "viewer")); json.dump({"name": S, "art": "code"}, open(os.path.join(D, S, "projekt.json"), "w")); a = stl(os.path.join(w, "teil.stl")); open(os.path.join(w, "_bau", "viewer", "m.stl.b64.txt"), "w").write(base64.b64encode(a).decode())
    json.dump([{"name": "Einbau", "legend": [["#9AA3AB", "Drucker"]], "layers": [{"stl": "teil.stl", "color": "#8A949E"}, {"stl": "teil.stl", "color": "#9aa3ab", "opacity": .3, "pos": [20, 0, 0]}, {"stl": "../../raus.stl", "color": "#9aa3ab"}]}], open(os.path.join(w, "tabs.json"), "w")); open(os.path.join(w, "_bau", "viewer", "index.html"), "w").write('<script>const MODELS=[{"name":"Gesamt","layers":[{"file":"m.stl.b64.txt","color":"#14b3b3","opacity":1}]}];</script>')
    L = ruf("vorschauen", id=S).get("vorschauen", []); soll(f"Fundstücke {L}", [(x["name"], x["teile"]) for x in L] == [("Einbau", ["Teil", "Drucker"]), ("Gesamt", ["Teile"])]); n = [ruf("vorschau_netz", id=S, vorschau=x["id"]) for x in L]; soll("Fundstück rechnen", [round(x, 1) for x in n[0]["koerper"][1]["rahmen"]] == [20, 0, 0, 30, 10, 10] and "vb" in n[1]["koerper"][0]["netz"]); soll("Fundstück bleibt", "FEHLER" in ruf("vorschau_weg", id=S, vorschau=L[0]["id"]))
    r = mcp(S, ("vorschau_zeigen", {"name": "Neu", "teile": [{"name": "Teil", "datei": "teil.stl", "drehung": [0, 0, 90]}, {"name": "Glas", "fremd": True, "deckkraft": .2, "schritte": [q("g", "quader", b=50, t=50, h=4, z=-4)]}]}), ("vorschau_zeigen", {"name": "Einbau"}), code=True); soll("Skript-Projekt " + r[0]["content"][0]["text"], json.loads(r[0]["content"][0]["text"])["teile"][0]["rahmen"][0] == -10); soll("Fundstück zeigen", not r[1].get("isError")); soll("Liste", len(ruf("vorschauen", id=S)["vorschauen"]) == 3)
    os.remove(os.path.join(w, "teil.stl")); n = ruf("vorschau_netz", id=S, vorschau="Neu"); soll(f"fehlende Datei {n.get('hinweise')}", len(n["koerper"]) == 1 and "teil.stl" in n["hinweise"][0])
finally:
    srv.stdin.close(); srv.wait(20); shutil.rmtree(D, ignore_errors=True)
print(f"{ok} bestanden, {len(schlecht)} fehlgeschlagen"); [print("FEHLT:", s) for s in schlecht]; sys.exit(bool(schlecht))
