"""Baut die App neu (nur nötig, wenn src/main.rs geändert wurde): python app/bauen.py
Mit --installer entsteht zusätzlich dist/3D-Studio-Powered-by-Claude-Setup.exe samt eigenem Python (aus dem Python, das dieses Skript ausführt).
Braucht Rust (Ziel x86_64-pc-windows-gnu). Zwischendateien liegen in %TEMP%/3d-studio-pbc-bau."""
import ctypes, glob, hashlib, io, lzma, os, site, shutil, struct, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from ctypes import wintypes as w
from PIL import Image, ImageDraw
A = os.path.dirname(os.path.abspath(__file__)); Z = os.path.dirname(A); BAU = os.path.join(tempfile.gettempdir(), "3d-studio-pbc-bau")

def bild(n):
    """Symbol: Würfel auf Petrol, vierfach gerechnet und verkleinert."""
    s = n * 4; b = Image.new("RGBA", (s, s)); d = ImageDraw.Draw(b); d.rounded_rectangle((0, 0, s - 1, s - 1), s * .2, fill="#1f6f74"); q = lambda *p: [(x * s, y * s) for x, y in p]
    d.polygon(q((.5, .17), (.8, .335), (.5, .5), (.2, .335)), fill="#ffffff"); d.polygon(q((.2, .335), (.5, .5), (.5, .84), (.2, .675)), fill="#c9e2e2"); d.polygon(q((.8, .335), (.5, .5), (.5, .84), (.8, .675)), fill="#8fc0c1")
    for l in (((.5, .5), (.5, .84)), ((.5, .5), (.2, .335)), ((.5, .5), (.8, .335))): d.line(q(*l), fill="#1f6f74", width=max(2, round(s * .022)))
    return b.resize((n, n), Image.LANCZOS)
def ressourcen(exe):
    """Symbol und Manifest in die Programmdatei schreiben."""
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.BeginUpdateResourceW.restype = w.HANDLE; k.UpdateResourceW.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.WORD, ctypes.c_char_p, w.DWORD]; k.EndUpdateResourceW.argtypes = [w.HANDLE, w.BOOL]
    h = k.BeginUpdateResourceW(exe, False); G = (16, 20, 24, 32, 40, 48, 64, 128, 256); kopf = struct.pack("<3H", 0, 1, len(G))
    def rein(typ, nr, d):
        if not k.UpdateResourceW(h, typ, nr, 0, d, len(d)): raise ctypes.WinError(ctypes.get_last_error())
    for i, n in enumerate(G, 1): p = io.BytesIO(); bild(n).save(p, "PNG"); rein(3, i, p.getvalue()); kopf += struct.pack("<4B2HIH", n % 256, n % 256, 0, 0, 1, 32, len(p.getvalue()), i)
    rein(14, 1, kopf)
    rein(24, 1, b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency><compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility><application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness><activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage></windowsSettings></application></assembly>')
    if not k.EndUpdateResourceW(h, False): raise ctypes.WinError(ctypes.get_last_error())

NAME = "3D Studio Powered by Claude"
# ---------- Installer ----------
PROGRAMM = ("*.py", "*.md", "vorgaben.json", "LICENSE", NAME + ".exe", "WebView2Loader.dll", "web/**/*", "werkzeug/**/*", "app/steuern.py")
def dateien():
    """(Pfad im Programmordner, Quelldatei): das Studio und ein eigenes Python ohne Entwicklerteile."""
    for m in PROGRAMM:
        for p in glob.glob(os.path.join(Z, m), recursive=True):
            if os.path.isfile(p) and "__pycache__" not in p: yield os.path.relpath(p, Z), p
    P = sys.base_prefix; weg = {"__pycache__", "test", "tests", "idlelib", "tkinter", "ensurepip", "turtledemo", "lib2to3", "pip"}
    for n in os.listdir(P):
        if n.lower().endswith((".dll", ".txt")) or n in ("python.exe", "pythonw.exe"): yield "python/" + n, os.path.join(P, n)
    U = site.getusersitepackages()                                            # pip legt Pakete ohne Schreibrecht hier ab
    for o, hin in ((os.path.join(P, "DLLs"), "DLLs"), (os.path.join(P, "Lib"), "Lib"), (U, "Lib/site-packages")):
        for w, d, f in os.walk(o):
            d[:] = [x for x in d if x not in weg and not x.startswith("pip-")]
            for n in f:
                if not n.lower().endswith((".pyc", ".pyi", ".pdb", ".lib")) and not n.startswith(("tcl", "tk8", "_tkinter")) and n not in ("direct_url.json", "RECORD"): yield os.path.normpath(os.path.join("python", hin, os.path.relpath(os.path.join(w, n), o))), os.path.join(w, n)
def block(l):
    c = lzma.LZMACompressor(lzma.FORMAT_XZ, filters=[{"id": lzma.FILTER_LZMA2, "preset": 6, "dict_size": 1 << 26}]); o = []
    for rel, p in l:
        with open(p, "rb") as f: d = f.read()
        n = rel.replace("\\", "/").encode(); o.append(c.compress(struct.pack("<I", len(n)) + n + struct.pack("<Q", len(d)) + d))
    return b"".join([*o, c.compress(struct.pack("<I", 0)), c.flush()])
def installer():
    cargo(os.path.join(A, "installer"), "installer", **D); e = os.path.join(BAU, "installer", "release", "fertig.exe"); shutil.copy(os.path.join(os.path.dirname(e), "installer.exe"), e); ressourcen(e)
    alle = {r.replace("\\", "/").lower(): (r, p) for r, p in dateien()}; fehlt = [m for m in ("numpy", "scipy", "matplotlib", "build123d", "manifold3d", "trimesh", "pil") if f"python/lib/site-packages/{m}/__init__.py" not in alle and not any(k.startswith(f"python/lib/site-packages/{m}.") for k in alle)]; assert not fehlt, f"Im Python fehlen: {fehlt}"
    alle = sorted(alle.values(), key=lambda x: -os.path.getsize(x[1])); K = 8; bl = [[0, []] for _ in range(K)]
    for x in alle: b = min(bl, key=lambda b: b[0]); b[0] += os.path.getsize(x[1]) + 500; b[1].append(x)
    for b in bl: b[1].sort(key=lambda x: (os.path.splitext(x[0])[1], x[0]))               # Ähnliches nebeneinander packt besser
    with ProcessPoolExecutor(4) as pool: teile = list(pool.map(block, [b[1] for b in bl]))
    os.makedirs(os.path.join(Z, "dist"), exist_ok=True); ziel = os.path.join(Z, "dist", NAME.replace(" ", "-") + "-Setup.exe")
    with open(ziel, "wb") as f, open(e, "rb") as q: f.write(q.read()); [f.write(t) for t in teile]; f.write(struct.pack(f"<{K}QI", *map(len, teile), K) + b"3DSTUDIO")
    print("Installer:", ziel, os.path.getsize(ziel) >> 20, "MB aus", sum(b[0] for b in bl) >> 20, "MB,", len(alle), "Dateien, SHA-256", hashlib.sha256(open(ziel, "rb").read()).hexdigest())

if __name__ == "__main__":
    s = subprocess.run(["rustc", "--print", "sysroot"], capture_output=True, text=True, check=True).stdout.strip()
    e = {**os.environ, "PATH": os.path.join(s, "lib", "rustlib", "x86_64-pc-windows-gnu", "bin", "self-contained") + os.pathsep + os.environ["PATH"]}; e.pop("RUSTFLAGS", None)
    def cargo(ort, ziel, **x): subprocess.run(["cargo", "build", "--release", "--locked", "--target-dir", os.path.join(BAU, ziel)], cwd=ort, env={**e, **x}, check=True)
    cargo(os.path.join(A, "dlltool"), "dlltool")                              # Rusts eigenes dlltool braucht einen Assembler, der nicht dabei ist
    D = {"CARGO_ENCODED_RUSTFLAGS": "\x1f".join(["-Cdlltool=" + os.path.join(BAU, "dlltool", "release", "dlltool.exe").replace("\\", "/"), "--remap-path-prefix=" + os.path.expanduser("~") + "=~"])}      # keine eigenen Pfade im Programm
    cargo(A, "app", **D)
    r = os.path.join(BAU, "app", "release"); neu = os.path.join(r, "fertig.exe"); shutil.copy(os.path.join(r, "studio3d.exe"), neu); ressourcen(neu); shutil.copy(neu, os.path.join(Z, NAME + ".exe"))
    L = glob.glob(os.path.join(r, "build", "webview2-com-sys*", "**", "x64", "WebView2Loader.dll"), recursive=True); shutil.copy(max(L, key=os.path.getmtime), Z)      # muss neben der App liegen
    print("App:", os.path.join(Z, NAME + ".exe"), os.path.getsize(neu) // 1024, "KB")
    if "--installer" in sys.argv: installer()
