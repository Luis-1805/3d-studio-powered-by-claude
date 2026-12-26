"""Steuert die App für Tests, wenn sie mit Testzugang läuft ("3D Studio Powered by Claude.exe" --testzugang). Nur von diesem PC aus erreichbar.
  python app/steuern.py bild a.png  klick "Messen"  warte 1  js "document.title"
Bildpunkte im Bild sind zugleich die Koordinaten für Klicks.
Befehle: bild <png> · klick <Text oder x,y> · rechts <x,y> · doppel <x,y> · ziehen <x,y> <x,y> · schweben <x,y> · rad <x,y> <Schritte, minus = hinein>
  tippen <Text> · taste <Name, z. B. Ctrl+S> · js <Code, auch await> · text [aus] · seite <Adresse nach #> · groesse <b,h> · warte <s> · log · --port N (9387)"""
import base64, json, os, socket, struct, sys, time, urllib.request
class Leitung:
    """Kleinster WebSocket für das DevTools-Protokoll, ohne Zusatzpakete."""
    def __init__(s, port):
        T = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5).read()); z = next(t for t in T if t["type"] == "page"); pfad = z["webSocketDebuggerUrl"].split(str(port), 1)[1]
        s.k = socket.create_connection(("127.0.0.1", port), 60); s.k.sendall(f"GET {pfad} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        s.f = s.k.makefile("rb"); assert b"101" in s.f.readline(), "Testzugang abgelehnt"
        while s.f.readline().strip(): pass
        s.n = 0; s.log = []
    def lies(s):
        d = b""
        while True:
            a, b = s.f.read(2); n = b & 127
            if n == 126: n = struct.unpack(">H", s.f.read(2))[0]
            elif n == 127: n = struct.unpack(">Q", s.f.read(8))[0]
            x = s.f.read(n)
            if a & 15 in (8, 9, 10): continue
            d += x
            if a & 128: return json.loads(d)
    def __call__(s, was, **p):
        s.n += 1; d = json.dumps({"id": s.n, "method": was, "params": p}).encode(); m = os.urandom(4); n = len(d)
        s.k.sendall(bytes([129]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n) if n < 65536 else bytes([255]) + struct.pack(">Q", n)) + m + bytes(b ^ m[i % 4] for i, b in enumerate(d)))
        while True:
            r = s.lies()
            if r.get("id") == s.n:
                if "error" in r: raise SystemExit(f"{was}: {r['error']['message']}")
                return r["result"]
            if r.get("method") == "Runtime.exceptionThrown": e = r["params"]["exceptionDetails"]; s.log.append("Fehler: " + (e.get("exception", {}).get("description") or e["text"]))
            if r.get("method") == "Runtime.consoleAPICalled": s.log.append(r["params"]["type"] + ": " + " ".join(str(a.get("value", a.get("description", ""))) for a in r["params"]["args"]))
TASTEN = {"Enter": 13, "Escape": 27, "Tab": 9, "Delete": 46, "Backspace": 8, "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Home": 36, "End": 35, "F5": 116}
def lauf(a):
    port = 9387
    if "--port" in a: i = a.index("--port"); port = int(a[i + 1]); a = a[:i] + a[i + 2:]
    L = Leitung(port); L("Runtime.enable"); L("Page.enable")
    def js(c):
        r = L("Runtime.evaluate", expression=c, awaitPromise=True, returnByValue=True, replMode=True)
        if "exceptionDetails" in r: raise SystemExit("JS: " + r["exceptionDetails"].get("exception", {}).get("description", r["exceptionDetails"]["text"]))
        return r["result"].get("value")
    def ort(t):
        try: x, y = map(float, t.split(",")); return x, y
        except ValueError: pass
        r = js("(()=>{const t=%s,s=e=>e.offsetParent!==null||e.closest('dialog');const L=[...(document.querySelector('dialog[open]:last-of-type')||document).querySelectorAll('button,a,[role=button],summary,input,select,label')].filter(s),n=e=>[(e.textContent||'').trim(),e.getAttribute('aria-label'),e.title];const e=L.find(e=>n(e).includes(t))||L.find(e=>n(e).some(x=>x&&x.includes(t)));if(!e)return null;e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return[r.x+r.width/2,r.y+r.height/2]})()" % json.dumps(t))
        if not r: raise SystemExit(f"Nichts mit „{t}“ gefunden")
        return r
    def maus(t, p, **k): L("Input.dispatchMouseEvent", type=t, x=p[0], y=p[1], **k)
    def klick(p, k="left", n=1):
        maus("mouseMoved", p)
        for i in range(1, n + 1): maus("mousePressed", p, button=k, clickCount=i, buttons=2 if k == "right" else 1); maus("mouseReleased", p, button=k, clickCount=i)
    a = list(a); nimm = lambda: a.pop(0)
    while a:
        b = nimm()
        if b == "bild": n = nimm(); open(n, "wb").write(base64.b64decode(L("Page.captureScreenshot", format="png", clip=dict(zip(("x", "y", "width", "height", "scale"), js("[0,0,innerWidth,innerHeight,1/devicePixelRatio]"))))["data"])); print("Bild:", n)
        elif b in ("klick", "rechts", "doppel"): klick(ort(nimm()), "right" if b == "rechts" else "left", 2 if b == "doppel" else 1)
        elif b == "schweben": maus("mouseMoved", ort(nimm()))
        elif b == "ziehen":
            p, q = ort(nimm()), ort(nimm()); maus("mouseMoved", p); maus("mousePressed", p, button="left", clickCount=1, buttons=1)
            for i in range(1, 11): maus("mouseMoved", (p[0] + (q[0] - p[0]) * i / 10, p[1] + (q[1] - p[1]) * i / 10), button="left", buttons=1)
            maus("mouseReleased", q, button="left", clickCount=1)
        elif b == "rad":
            p, n = ort(nimm()), int(nimm())
            for _ in range(abs(n)): maus("mouseWheel", p, deltaX=0, deltaY=100 if n > 0 else -100); time.sleep(.03)
        elif b == "tippen": L("Input.insertText", text=nimm())
        elif b == "taste":
            *m, t = nimm().split("+"); mod = sum({"Alt": 1, "Ctrl": 2, "Shift": 8}[x] for x in m); k = {"key": t, "code": t if t in TASTEN else "Key" + t.upper(), "windowsVirtualKeyCode": TASTEN.get(t) or ord(t.upper()), "modifiers": mod}
            L("Input.dispatchKeyEvent", type="keyDown", **k, **({"text": "\r"} if t == "Enter" else {"text": t} if len(t) == 1 and not mod else {})); L("Input.dispatchKeyEvent", type="keyUp", **k)
        elif b == "js": print(json.dumps(js(nimm()), ensure_ascii=False, indent=1))
        elif b == "text": print(js("(document.querySelector('dialog[open]:last-of-type')||document.body).innerText"))
        elif b == "seite": js("location.hash=%s;setTimeout(()=>location.reload(),50);1" % json.dumps(nimm())); time.sleep(1.5)
        elif b == "groesse": x, y = nimm().split(","); L("Emulation.setDeviceMetricsOverride", width=int(x), height=int(y), deviceScaleFactor=1, mobile=False)
        elif b == "warte": e = time.time() + float(nimm()); time.sleep(max(0, e - time.time()))
        elif b == "log": js("1"); print("\n".join(L.log) or "keine Meldungen")
        else: raise SystemExit(f"Unbekannter Befehl {b}\n{__doc__}")
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
    try: lauf(sys.argv[1:]) if sys.argv[1:] else print(__doc__)
    except (ConnectionRefusedError, urllib.error.URLError): sys.exit("Der Testzugang ist zu. Starte die App mit: \"3D Studio Powered by Claude.exe\" --testzugang")
