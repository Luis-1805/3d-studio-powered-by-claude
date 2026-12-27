"""Updates gegen einen nachgebauten GitHub-Server: Version, Prüfsumme, Weiterleitung ohne Zugang, Schlüssel. Aufruf: python tests/test_update.py"""
import hashlib, http.server, json, os, shutil, sys, tempfile, threading
H = os.path.dirname(os.path.abspath(__file__)); O = tempfile.mkdtemp(); ok = 0; schlecht = []; D = {"v": "v2.1.0", "inhalt": b"MZ" + os.urandom(900_000), "summe": None, "offen": True, "koepfe": []}
def soll(n, w):
    global ok
    if w: ok += 1
    else: schlecht.append(n)
class S(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        z = s.headers.get("Authorization"); D["koepfe"].append((s.path, z)); aus = lambda c, b, **k: (s.send_response(c), [s.send_header(a.replace("_", "-"), w) for a, w in k.items()], s.send_header("Content-Length", str(len(b))), s.end_headers(), s.wfile.write(b))
        if s.path.startswith("/speicher"): return aus(400, b"") if z else aus(200, D["inhalt"])
        if not D["offen"] and z != "Bearer github_pat_" + "a" * 30: return aus(404, b"{}")
        if s.path.endswith("/releases/latest"): return aus(200, json.dumps({"tag_name": D["v"], "body": "Neu", "assets": [{"id": 8, "name": "paket-" + "a" * 16 + ".xz", "size": 500_000}, {"id": 7, "name": update.DATEI, "size": len(D["inhalt"]), "digest": "sha256:" + (D["summe"] or hashlib.sha256(D["inhalt"]).hexdigest())}]}).encode()) if D["v"] else aus(404, b"{}")
        if "/assets/7" in s.path: return aus(302, b"", Location=f"http://localhost:{s.server.server_port}/speicher")
        aus(200, b"[]")
srv = http.server.ThreadingHTTPServer(("", 0), S); threading.Thread(target=srv.serve_forever, daemon=True).start(); os.environ["STUDIO_UPDATE_TEST"] = f"http://127.0.0.1:{srv.server_port}"
sys.path.insert(0, os.path.join(H, "..")); import update
# Statt des echten Setups antwortet ein kleines Skript auf /laden. Das echte prüft tests/test_installer.py
echt, SETUP = update.subprocess.Popen, ["fertig"]
def _start(a, **k): assert a[1] == "/laden"; return echt([sys.executable, "-c", f"print(10, flush=True); print(60, flush=True); print({SETUP[0]!r})"], **k)
update.subprocess = type("S", (), {**vars(update.subprocess), "Popen": staticmethod(_start)})
update.ORT[0] = O; st = lambda: update.STAND["stand"]; f = lambda: os.path.join(O, "update", "2.1.0-" + update.DATEI); verlauf = []; update.MELDE[0] = lambda: verlauf.append(dict(update.STAND))
soll("Versionen", update.zahl("v2.10.0") > update.zahl("2.9.9") and update.zahl("Unfug") == (0, 0, 0)); update.pruefe("2.1.0", True); soll("aktuell", st() == "aktuell")
update.pruefe("2.0.0", False); soll(f"nur melden {update.STAND}", st() == "neu" and not os.path.exists(f())); update.pruefe("2.0.0", True); soll(f"geladen {update.STAND}", st() == "bereit" and open(f(), "rb").read() == D["inhalt"] and update.bereit() == f()); soll("Fortschritt", any(v["stand"] == "laedt" and v["prozent"] > 40 for v in verlauf))
soll(f"Größe samt Paketen {update.STAND}", update.STAND["laden"] == len(D["inhalt"]) + 500_000 and verlauf[-1]["stand"] == "bereit" and any(v.get("prozent", 0) > 80 for v in verlauf))
SETUP[0] = "fehler Kein Netz"; update.pruefe("2.0.0", True); soll(f"Pakete fehlen {update.STAND}", st() == "fehler" and update.STAND["fehler"] == "Kein Netz" and update.bereit() == ""); SETUP[0] = "zugang"; update.pruefe("2.0.0", True); soll("Pakete ohne Zugang", st() == "zugang"); SETUP[0] = "fertig"; update.pruefe("2.0.0", True); soll("dann doch", st() == "bereit")
n = len(D["koepfe"]); update.pruefe("2.0.0", True); soll("nicht doppelt geladen", st() == "bereit" and not any("assets" in p for p, _ in D["koepfe"][n:])); open(f(), "ab").write(b"x"); soll("verändert erkannt", update.bereit() == "")
D["summe"] = "0" * 64; update.pruefe("2.0.0", True); soll(f"falsche Prüfsumme {update.STAND}", st() == "fehler" and "beschädigt" in update.STAND["fehler"] and os.listdir(os.path.join(O, "update")) == []); D["summe"] = "kaputt"; update.pruefe("2.0.0", True); soll("ohne Prüfsumme", st() == "fehler"); D["summe"] = None
srv.shutdown(); srv.server_close(); update.pruefe("2.0.0", True); soll(f"offline {update.STAND}", st() == "fehler" and "erreichbar" in update.STAND["fehler"]); shutil.rmtree(O, ignore_errors=True)
print(f"{ok} bestanden, {len(schlecht)} fehlgeschlagen"); [print("FEHLT:", s) for s in schlecht]; sys.exit(bool(schlecht))
