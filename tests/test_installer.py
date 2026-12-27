"""Der gebaute Installer gegen ein nachgebautes GitHub: Download, Abbruch, falsche Pakete, Updates, Entfernen. Vorher: python app/bauen.py --installer. Aufruf: python tests/test_installer.py"""
import glob, hashlib, http.server, json, os, re, shutil, subprocess, sys, tempfile, threading, time
H = os.path.dirname(os.path.abspath(__file__)); Z = os.path.dirname(H); sys.path[:0] = [Z, os.path.join(Z, "app")]
import bauen, update
EIGEN = "3D-Studio-PbC"
SETUP = os.path.join(Z, "dist", update.DATEI); PAKETE = {os.path.basename(p): p for p in glob.glob(os.path.join(Z, "dist", "paket-*.xz"))}; V = bauen.tomllib.load(open(os.path.join(Z, "app", "Cargo.toml"), "rb"))["package"]["version"]
O = tempfile.mkdtemp(prefix="3ds-inst-"); LA, PR, ZIEL = (os.path.join(O, x) for x in ("la", "probe", "Mein Studio")); [os.makedirs(x) for x in (LA, PR, os.path.join(O, "lade"))]; ich = shutil.copy(SETUP, os.path.join(O, "lade")); LAGER = os.path.join(LA, EIGEN, "pakete")
ok = 0; schlecht = []; D = {"offen": True, "kaputt": "", "schnitt": set(), "log": []}; GEHEIM = "github_pat_" + "a" * 30
def soll(n, w):
    global ok
    if w: ok += 1
    else: schlecht.append(n); print("FEHLT:", n, flush=True)
class S(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def leer(s, c, b=b"{}", **k): s.send_response(c); [s.send_header(a, w) for a, w in k.items()]; s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        z = s.headers.get("Authorization"); r = s.headers.get("Range"); D["log"].append((s.path, z, r)); port = s.server.server_port; n = s.path.split("/")[-1]
        if not s.path.startswith("/speicher/"):
            if not D["offen"]: return s.leer(404)
            if s.path == f"/{update.REPO}/releases/download/v{V}/{n}" and n in PAKETE: return s.leer(302, b"", Location=f"http://localhost:{port}/speicher/{n}")
            return s.leer(404)
        if z: return s.leer(400)
        g = os.path.getsize(PAKETE[n]); ab = int(re.match(r"bytes=(\d+)-", r)[1]) if r else 0; s.send_response(206 if r else 200); s.send_header("Content-Length", str(g - ab)); s.end_headers(); halb = n in D["schnitt"] and not r; ende = g // 2 if halb else g
        with open(PAKETE[n], "rb") as f:
            f.seek(ab)
            while f.tell() < ende:
                b = f.read(min(1 << 20, ende - f.tell()))
                if n == D["kaputt"] and f.tell() == ende: b = b[:-1] + bytes([b[-1] ^ 1])
                try: s.wfile.write(b)
                except OSError: return
        if halb: s.close_connection = True
srv = http.server.ThreadingHTTPServer(("", 0), S); threading.Thread(target=srv.serve_forever, daemon=True).start()
e = {**os.environ, "LOCALAPPDATA": LA, "STUDIO_SPRACHE": "de", "STUDIO_ABSEITS": "1", "STUDIO_PROBE": PR, "STUDIO_PAKETE_TEST": f"http://127.0.0.1:{srv.server_port}"}; e.pop("STUDIO_GH_TEST", None)
def lauf(*a, **k): D["log"].clear(); t = time.time(); r = subprocess.run([ich, *a, "/D=" + ZIEL], env={**e, **k}, capture_output=True, timeout=600); return r.returncode, r.stdout.decode("utf-8", "replace").split(), r.stderr.decode("utf-8", "replace").strip(), round(time.time() - t, 1)
geholt = lambda: {p.split("/")[-1] for p, _, _ in D["log"] if p.startswith("/speicher/")}
def pruefe_inhalt(was):
    q = {r.replace("\\", "/").lower(): p for r, p in bauen.dateien()}; anders = []
    for r, p in q.items():
        try:
            with open(p, "rb") as a, open(os.path.join(ZIEL, r), "rb") as b: hashlib.file_digest(a, "sha256").digest() == hashlib.file_digest(b, "sha256").digest() or anders.append(r)
        except OSError: anders.append(r)
    soll(f"{was}: Inhalt wie die Quelle {anders[:5]}", not anders and len(q) > 4000)
try:
    print("Setup", round(os.path.getsize(SETUP) / 1e6, 1), "MB, Pakete", round(sum(map(os.path.getsize, PAKETE.values())) / 1e6), "MB"); klein = min(PAKETE, key=lambda p: os.path.getsize(PAKETE[p])); gross = max(PAKETE, key=lambda p: os.path.getsize(PAKETE[p])); soll("Setup ist klein", os.path.getsize(SETUP) < 8e6)
    c, _, f, _ = lauf("/S", STUDIO_PAKETE_TEST="http://127.0.0.1:9"); soll(f"ohne Netz {f}", c == 1 and "Verbindung" in f and not os.path.exists(ZIEL))
    D["offen"] = False; c, _, f, _ = lauf("/S"); soll(f"Release fehlt {f}", c == 1 and not os.path.exists(ZIEL)); D["offen"] = True
    D["kaputt"] = klein; c, _, f, _ = lauf("/S"); soll(f"falsches Paket verworfen {f}", c == 1 and "beschädigt" in f and not os.path.exists(ZIEL) and not os.path.exists(os.path.join(LAGER, klein))); D["kaputt"] = ""; shutil.rmtree(LAGER, ignore_errors=True)
    D["schnitt"] = {gross}; c, a, f, t = lauf("/laden"); z = [int(x) for x in a if x.isdigit()]; soll(f"vorab laden {a[-3:]} {f}", c == 0 and a[-1] == "fertig" and z == sorted(z)); soll("Abbruch geht weiter, wo er war", any(p.endswith(gross) and r == f"bytes={os.path.getsize(PAKETE[gross]) // 2}-" for p, _, r in D["log"])); soll("alle Pakete im Zwischenspeicher", set(os.listdir(LAGER)) == set(PAKETE)); D["schnitt"] = set()
    soll("Speicher bekommt den Schlüssel nicht", all(z is None for p, z, _ in D["log"] if p.startswith("/speicher/")))
    c, _, f, t = lauf("/S", STUDIO_PAKETE_TEST="http://127.0.0.1:9"); soll(f"danach ohne Netz installiert {f}", c == 0 and os.path.isfile(os.path.join(ZIEL, bauen.NAME + ".exe")) and os.listdir(PR) == [bauen.NAME + ".lnk"]); print("Auspacken", t, "s"); soll("Zwischenspeicher geleert", not os.path.exists(LAGER)); pruefe_inhalt("Installation")
    # Update: Python und Chromium sind gleich geblieben, nur das Programm ist neu
    P = os.path.join(ZIEL, "pakete.txt"); t = open(P, encoding="utf-8").read(); pr = next(b for b in t.split("\n#") if "\tdienst.py" in b)[:64]; alt = t.replace(V, "2.2.9", 1).replace(pr, "0" * 64); open(P, "w", encoding="utf-8", newline="").write(alt); os.remove(os.path.join(ZIEL, "dienst.py"))
    open(os.path.join(ZIEL, "eigenes.txt"), "w").write("x"); open(os.path.join(ZIEL, "alt.py"), "w").write("x"); open(os.path.join(ZIEL, "dateien.txt"), "a", encoding="utf-8").write("\nalt.py"); c, _, f, t = lauf("/S"); print("Update", t, "s"); soll(f"Update lädt nur das Programm {f} {geholt()}", c == 0 and geholt() == {f"paket-{pr[:16]}.xz"}); pruefe_inhalt("Update"); soll("Altes weg, Fremdes bleibt", not os.path.exists(os.path.join(ZIEL, "alt.py")) and os.path.exists(os.path.join(ZIEL, "eigenes.txt")))
    d = os.path.join(ZIEL, "python", "python312.dll"); open(P, "w", encoding="utf-8", newline="").write(alt.replace("0" * 64, pr)); open(d, "ab").write(b"x"); lauf("/S"); soll("verändertes Paket kommt neu", len(geholt()) == 1 and hashlib.file_digest(open(d, "rb"), "sha256").digest() == hashlib.file_digest(open(os.path.join(sys.base_prefix, "python312.dll"), "rb"), "sha256").digest())
    [os.link(p, os.path.join(O, "lade", n)) if os.path.splitdrive(p)[0] == os.path.splitdrive(O)[0] else shutil.copy(p, os.path.join(O, "lade")) for n, p in PAKETE.items()]; c, _, f, _ = lauf("/S", STUDIO_PAKETE_TEST="http://127.0.0.1:9"); soll(f"Reparatur mit Paketen neben dem Setup {f}", c == 0 and not geholt()); pruefe_inhalt("Reparatur")
    os.remove(os.path.join(ZIEL, "eigenes.txt")); subprocess.run([os.path.join(ZIEL, "Entfernen.exe"), "--entfernen", "/S"], env=e, timeout=60); t = time.time()
    while os.path.exists(ZIEL) and time.time() - t < 60: time.sleep(.5)
    time.sleep(2); soll("restlos entfernt", not os.path.exists(ZIEL) and os.listdir(PR) == [] and not os.path.exists(os.path.join(LA, EIGEN)))
finally: srv.shutdown(); shutil.rmtree(O, ignore_errors=True)
print(f"{ok} bestanden, {len(schlecht)} fehlgeschlagen"); sys.exit(bool(schlecht))
