"""Steuert die laufende App über den Testzugang ("3D Studio Powered by Claude.exe" --testzugang [Port]).
python app/steuern.py [--port 9387] BEFEHL …   bild datei.png [Breite] | klick "Text" [n] | klick x y | rechts "Text" | doppelt x y | text "…" | taste Enter [strg] | rad x y dy | zieh x1 y1 x2 y2 [rechts] | maus x y | liste [Filter] | warte s
Mehrere Befehle hintereinander mit einem einzelnen Komma trennen."""
import json, socket, sys, time
def ruf(d, port=9387):
    s = socket.create_connection(("127.0.0.1", port), 5); s.settimeout(30); s.sendall((json.dumps(d) + "\n").encode()); r = s.makefile(encoding="utf-8").readline(); s.close(); return json.loads(r)
def zahl(x):
    try: return float(x)
    except ValueError: return None
def befehl(a):
    n, r = a[0], a[1:]; Z = [zahl(x) for x in r]
    if n in ("klick", "rechts", "doppelt"):
        d = {"tu": "klick", "rechts": n == "rechts", "doppelt": n == "doppelt"}
        return {**d, "x": Z[0], "y": Z[1]} if len(r) > 1 and Z[0] is not None and Z[1] is not None else {**d, "text": r[0], "n": int(r[1]) if len(r) > 1 else 0}
    if n == "bild": return {"tu": "bild", "ziel": r[0]}
    if n == "text": return {"tu": "text", "text": r[0]}
    if n == "taste": return {"tu": "taste", "taste": r[0], "strg": "strg" in r, "shift": "shift" in r}
    if n == "rad": return {"tu": "rad", "x": Z[0], "y": Z[1], "dy": Z[2]}
    if n == "maus": return {"tu": "maus", "x": Z[0], "y": Z[1]}
    if n == "zieh": return {"tu": "zieh", "von": Z[:2], "nach": Z[2:4], "rechts": "rechts" in r}
    return {"tu": n}
if __name__ == "__main__":
    a = sys.argv[1:]; port = 9387
    if a[:1] == ["--port"]: port = int(a[1]); a = a[2:]
    l = [[]]
    for x in a: l.append([]) if x == "," else l[-1].append(x)
    for b in filter(None, l):
        if b[0] == "warte": time.sleep(float(b[1])); continue
        r = ruf(befehl(b), port)
        if b[0] == "liste": print("\n".join(f"{n!r} {x:.0f} {y:.0f}" for n, x, y in r if len(b) < 2 or b[1].lower() in n.lower())); continue
        if r.get("ok") is not True: print(" ".join(b), "->", r)
        if b[0] == "bild" and len(b) > 2:
            from PIL import Image
            i = Image.open(b[1]); i.resize((int(b[2]), i.height * int(b[2]) // i.width), Image.LANCZOS).save(b[1])
