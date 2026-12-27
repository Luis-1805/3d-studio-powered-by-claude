"""Baut die App neu (nur nötig nach Änderungen in app/): python app/bauen.py
Mit --installer entsteht zusätzlich dist/3D-Studio-Powered-by-Claude-Setup.exe samt eigenem Python (aus dem Python, das dieses Skript ausführt).
Braucht Rust (Ziel x86_64-pc-windows-gnu). Zwischendateien liegen in %TEMP%/3dnb. Chromium (CEF, 132 MB) lädt das Skript einmal nach %TEMP%/3dn-cef und prüft die Prüfsumme."""
import ctypes, glob, hashlib, io, lzma, os, site, shutil, struct, subprocess, sys, tarfile, tempfile, time, tomllib, urllib.parse, urllib.request, zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from ctypes import wintypes as w
from PIL import Image, ImageDraw
A = os.path.dirname(os.path.abspath(__file__)); Z = os.path.dirname(A); BAU = os.path.join(tempfile.gettempdir(), "3dnb")

GRUND, LINKS, RECHTS = "#1f6f74", "#c9e2e2", "#8fc0c1"
def bild(n):
    """Symbol: Würfel auf der Farbe der Fassung, vierfach gerechnet und verkleinert."""
    s = n * 4; b = Image.new("RGBA", (s, s)); d = ImageDraw.Draw(b); d.rounded_rectangle((0, 0, s - 1, s - 1), s * .2, fill=GRUND); q = lambda *p: [(x * s, y * s) for x, y in p]
    d.polygon(q((.5, .17), (.8, .335), (.5, .5), (.2, .335)), fill="#ffffff"); d.polygon(q((.2, .335), (.5, .5), (.5, .84), (.2, .675)), fill=LINKS); d.polygon(q((.8, .335), (.5, .5), (.5, .84), (.8, .675)), fill=RECHTS)
    for l in (((.5, .5), (.5, .84)), ((.5, .5), (.2, .335)), ((.5, .5), (.8, .335))): d.line(q(*l), fill=GRUND, width=max(2, round(s * .022)))
    return b.resize((n, n), Image.LANCZOS)
def angaben(was):
    """Eigenschaften → Details: Produkt, Version und Beschreibung, damit Windows und Nutzer sehen, was das für ein Programm ist."""
    v = tomllib.load(open(os.path.join(A, "Cargo.toml"), "rb"))["package"]["version"]; z = tuple(map(int, v.split("."))) + (0,); voll = lambda b: b + b"\0" * (-len(b) % 4)
    def feld(name, wert, art, kinder=()):
        n = voll(b"\0" * 6 + (name + "\0").encode("utf-16-le")) + wert; k = b""
        for x in kinder: k = voll(k) + x
        b = (voll(n) if kinder else n) + k; return struct.pack("<3H", len(b), len(wert) // 2 if art else len(wert), art) + b[6:]
    texte = {"CompanyName": "Luis-1805 (GitHub)", "FileDescription": was, "FileVersion": v, "ProductName": NAME, "ProductVersion": v, "LegalCopyright": "Luis-1805"}
    fest = struct.pack("<13I", 0xFEEF04BD, 0x10000, z[0] << 16 | z[1], z[2] << 16, z[0] << 16 | z[1], z[2] << 16, 63, 0, 0x40004, 1, 0, 0, 0)
    return feld("VS_VERSION_INFO", fest, 0, [feld("StringFileInfo", b"", 1, [feld("040704b0", b"", 1, [feld(k, (w + "\0").encode("utf-16-le"), 1) for k, w in texte.items()])]), feld("VarFileInfo", b"", 1, [feld("Translation", struct.pack("<2H", 0x407, 1200), 0)])])
def ressourcen(exe, manifest=True, was=None):
    """Symbol, Angaben und Manifest in die Programmdatei schreiben."""
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.BeginUpdateResourceW.restype = w.HANDLE; k.UpdateResourceW.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.WORD, ctypes.c_char_p, w.DWORD]; k.EndUpdateResourceW.argtypes = [w.HANDLE, w.BOOL]
    h = k.BeginUpdateResourceW(exe, False); G = (16, 20, 24, 32, 40, 48, 64, 128, 256); kopf = struct.pack("<3H", 0, 1, len(G))
    def rein(typ, nr, d):
        if not k.UpdateResourceW(h, typ, nr, 0, d, len(d)): raise ctypes.WinError(ctypes.get_last_error())
    for i, n in enumerate(G, 1): p = io.BytesIO(); bild(n).save(p, "PNG"); rein(3, i, p.getvalue()); kopf += struct.pack("<4B2HIH", n % 256, n % 256, 0, 0, 1, 32, len(p.getvalue()), i)
    rein(14, 1, kopf)
    if was: rein(16, 1, angaben(was))
    if manifest: rein(24, 1, b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0" processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency><compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility><application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness><activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage></windowsSettings></application></assembly>')
    if not k.EndUpdateResourceW(h, False): raise ctypes.WinError(ctypes.get_last_error())

NAME = "3D Studio Powered by Claude"
KENN = "".join(w[0].upper() + w[1:] for w in NAME.split())        # eigener Bauordner je Fassung: Cargo verwechselt sonst die gleichnamigen Programme beider Fassungen
def passt(p):
    assert KENN.encode() in open(p, "rb").read(), f"{p} gehört nicht zu {NAME}"
# ---------- Chromium ----------
CEF, SHA1 = "cef_binary_150.0.26+g3457369+chromium-150.0.7871.323_windows64_minimal", "1aaa6f741402f2abea0f6a7d36779fec3c734398"
def cef():
    o = os.path.join(tempfile.gettempdir(), "3dn-cef"); z = os.path.join(o, CEF)
    l = os.path.join(o, "inhalt.txt")                                         # Windows räumt alte Dateien im Temp-Ordner einzeln weg
    if not os.path.isfile(l) or not all(os.path.isfile(os.path.join(z, n)) for n in open(l, encoding="utf-8").read().split("\n")):
        shutil.rmtree(z, ignore_errors=True); os.makedirs(o, exist_ok=True); p = os.path.join(o, "cef.tar.xz"); print("Chromium wird geladen (132 MB) …"); urllib.request.urlretrieve("https://cef-builds.spotifycdn.com/" + urllib.parse.quote(CEF) + ".tar.xz", p)
        with open(p, "rb") as f: assert hashlib.sha1(f.read()).hexdigest() == SHA1, "Die Prüfsumme von Chromium stimmt nicht"
        with tarfile.open(p) as t: t.extractall(o, filter="data")
        os.remove(p); open(l, "w", encoding="utf-8").write("\n".join(os.path.relpath(os.path.join(w, n), z) for w, _, f in os.walk(z) for n in f))
    return z
# ---------- Git ----------
GIT, GIT_SHA = "2.56.1.windows.2/MinGit-2.56.1.2-busybox-64-bit.zip", "5384d777e7254568dc79a137e7d04e2b6070076af399d574bff06c3f3ffa53f0"
def git():
    """Vom offiziellen MinGit nur git.exe mit seinen Bibliotheken: mehr brauchen die Versionen nicht (kein Netz, keine Shell)."""
    p = os.path.join(tempfile.gettempdir(), "3dn-git.zip"); o = os.path.join(Z, "git"); u = "ucrt64/"
    if not os.path.isfile(p): print("Git wird geladen (46 MB) …"); urllib.request.urlretrieve("https://github.com/git-for-windows/git/releases/download/v" + GIT, p)
    with open(p, "rb") as f: assert hashlib.sha256(f.read()).hexdigest() == GIT_SHA, "Die Prüfsumme von Git stimmt nicht"
    with zipfile.ZipFile(p) as z:
        q = {f"bin/{n}": f"{u}bin/{n}" for n in ("git.exe", "libiconv-2.dll", "libintl-8.dll", "libpcre2-8-0.dll", "libz-1.dll")} | {"LICENSE.txt": "LICENSE.txt"}
        for n in z.namelist():
            t = n.split("/")
            if n.startswith(u + "share/licenses/") and t[3] in ("gettext-runtime", "libiconv", "pcre2", "zlib") and t[-1]: q["lizenzen/" + "/".join(t[3:])] = n
        for ziel, n in q.items():
            d = z.read(n); w = os.path.join(o, ziel); os.makedirs(os.path.dirname(w), exist_ok=True)
            if not os.path.isfile(w) or open(w, "rb").read() != d: open(w, "wb").write(d)
def markt():
    """MakerWorld-Ansicht: markt/markt.exe ist bootstrap.exe aus CEF, sie lädt unsere markt.dll und schaltet die Sandbox ein."""
    c = cef(); cargo(os.path.join(A, "markt"), "markt", **D, CEF_ORDNER=c); o = os.path.join(Z, "markt"); os.makedirs(os.path.join(o, "locales"), exist_ok=True); e = os.path.join(BAU, "markt", NAME, "markt.exe"); os.makedirs(os.path.dirname(e), exist_ok=True); shutil.copy(os.path.join(c, "Release", "bootstrap.exe"), e); ressourcen(e, False)
    q = [e, os.path.join(BAU, "markt", "release", "markt.dll"), *(os.path.join(c, "Release", n) for n in ("chrome_elf.dll", "d3dcompiler_47.dll", "libEGL.dll", "libGLESv2.dll", "libcef.dll", "v8_context_snapshot.bin", "vk_swiftshader.dll", "vk_swiftshader_icd.json", "vulkan-1.dll")), *glob.glob(os.path.join(c, "Resources", "*.pak")), os.path.join(c, "Resources", "icudtl.dat"), os.path.join(c, "LICENSE.txt"), os.path.join(c, "CREDITS.html")]
    for p in q: shutil.copy(p, o)
    for s in ("de", "en-US"): shutil.copy(os.path.join(c, "Resources", "locales", s + ".pak"), os.path.join(o, "locales"))
# ---------- Installer ----------
PROGRAMM = ("*.py", "*.md", "vorgaben.json", "LICENSE", NAME + ".exe", "markt/**/*", "git/**/*", "daten/**/*", "werkzeug/**/*", "app/steuern.py")
def dateien():
    """(Pfad im Programmordner, Quelldatei): das Studio und ein eigenes Python ohne Entwicklerteile."""
    for m in PROGRAMM:
        for p in glob.glob(os.path.join(Z, m), recursive=True):
            if os.path.isfile(p) and "__pycache__" not in p and os.path.relpath(p, Z) != "fassung.py": yield os.path.relpath(p, Z), p
    P = sys.base_prefix; weg = {"__pycache__", "test", "tests", "idlelib", "tkinter", "ensurepip", "turtledemo", "lib2to3", "pip", "sample_data", "_assets"}                       # _assets: 90 MB Holz- und Metallbilder von threejs_materials für glTF, die das Studio nie zeigt
    for n in os.listdir(P):
        if n.lower().endswith(".dll") or n == "LICENSE.txt" or n in ("python.exe", "pythonw.exe"): yield "python/" + n, os.path.join(P, n)
    U = site.getusersitepackages()                                            # pip legt Pakete ohne Schreibrecht hier ab
    for o, hin in ((os.path.join(P, "DLLs"), "DLLs"), (os.path.join(P, "Lib"), "Lib"), (U, "Lib/site-packages")):
        for w, d, f in os.walk(o):
            d[:] = [x for x in d if x not in weg and not x.startswith("pip-")]
            for n in f:
                if not n.lower().endswith((".pyc", ".pyi", ".pdb", ".lib")) and not n.startswith(("tcl", "tk8", "_tkinter")) and n not in ("direct_url.json", "RECORD") and not n.startswith("_avif."): yield os.path.normpath(os.path.join("python", hin, os.path.relpath(os.path.join(w, n), o))), os.path.join(w, n)
def block(l):
    c = lzma.LZMACompressor(lzma.FORMAT_XZ, filters=[{"id": lzma.FILTER_X86}, {"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "dict_size": 1 << 26}]); o = []
    for rel, p in l:
        with open(p, "rb") as f: d = f.read()
        n = rel.replace("\\", "/").encode(); o.append(c.compress(struct.pack("<I", len(n)) + n + struct.pack("<Q", len(d)) + d))
    return b"".join([*o, c.compress(struct.pack("<I", 0)), c.flush()])
def gepackt(l):
    """Block aus dem Zwischenspeicher, sonst neu packen. Python, Chromium und Git ändern sich fast nie und sind in beiden Fassungen gleich."""
    h = hashlib.sha256(b"xz9x86")
    for rel, p in l:
        with open(p, "rb") as f: h.update(rel.replace("\\", "/").encode() + b"\0" + hashlib.file_digest(f, "sha256").digest())
    o = os.path.join(BAU, "pakete"); z = os.path.join(o, h.hexdigest()); os.makedirs(o, exist_ok=True)
    if os.path.isfile(z): os.utime(z); return open(z, "rb").read()
    d = block(l); t = f"{z}.{os.getpid()}"; open(t, "wb").write(d); os.replace(t, z); return d
def installer():
    alt = os.path.join(Z, "dist", NAME.replace(" ", "-") + "-Setup.exe"); os.path.exists(alt) and os.remove(alt)         # schlägt der Bau fehl, bleibt kein veraltetes Setup liegen
    e = os.path.join(BAU, KENN + "-installer", "release", "fertig.exe"); shutil.copy(os.path.join(os.path.dirname(e), "installer.exe"), e); passt(e); ressourcen(e, was=NAME + " Installer")
    alle = {r.replace("\\", "/").lower(): (r, p) for r, p in dateien()}; fehlt = [m for m in ("numpy", "scipy", "matplotlib", "build123d", "manifold3d", "trimesh", "pil") if f"python/lib/site-packages/{m}/__init__.py" not in alle and not any(k.startswith(f"python/lib/site-packages/{m}.") for k in alle)]; assert not fehlt, f"Im Python fehlen: {fehlt}"
    alle = sorted(alle.values(), key=lambda x: (-os.path.getsize(x[1]), x[0])); bl = {n: [0, []] for n in ("programm", "libcef", "rest", "py1", "py2", "py3", "py4")}
    def wohin(r):
        """Getrennt nach dem, was sich zusammen ändert: Ein Update lädt nur Pakete, die anders geworden sind."""
        r = r.replace("\\", "/")
        if r.startswith("python/"): return min(("py1", "py2", "py3", "py4"), key=lambda n: bl[n][0])
        return "libcef" if r == "markt/libcef.dll" else "rest" if r.startswith(("markt/", "git/")) and not r.endswith(("markt.exe", "markt.dll")) else "programm"
    for x in alle: b = bl[wohin(x[0])]; b[0] += os.path.getsize(x[1]) + 500; b[1].append(x)
    bl = list(bl.values())
    for b in bl: b[1].sort(key=lambda x: (os.path.splitext(x[0])[1], x[0]))               # Ähnliches nebeneinander packt besser
    with ProcessPoolExecutor(4) as pool: teile = list(pool.map(gepackt, [b[1] for b in bl]))
    for n in glob.glob(os.path.join(BAU, "pakete", "*")): time.time() - os.path.getmtime(n) > 14 * 86400 and os.remove(n)
    o = os.path.join(Z, "dist"); os.makedirs(o, exist_ok=True); ziel = os.path.join(o, NAME.replace(" ", "-") + "-Setup.exe"); summen = [hashlib.sha256(t).digest() for t in teile]
    for n in glob.glob(os.path.join(o, "paket-*.xz")): os.remove(n)
    for h, t in zip(summen, teile): open(os.path.join(o, f"paket-{h.hex()[:16]}.xz"), "wb").write(t)           # diese Dateien gehören mit ins Release, das Setup lädt sie von dort
    with open(ziel, "wb") as f, open(e, "rb") as q: f.write(q.read()); [f.write(h + struct.pack("<Q", len(t))) for h, t in zip(summen, teile)]; f.write(struct.pack("<I", len(teile)) + b"3DSTUDW2")
    print("Installer:", ziel, round(os.path.getsize(ziel) / 1e6, 1), "MB, lädt", round(sum(map(len, teile)) / 1e6), "MB in", len(teile), "Paketen", [round(len(t) / 1e6, 1) for t in teile], "für", round(sum(b[0] for b in bl) / 1e6), "MB,", len(alle), "Dateien, SHA-256", hashlib.sha256(open(ziel, "rb").read()).hexdigest())

if __name__ == "__main__":
    s = subprocess.run(["rustc", "--print", "sysroot"], capture_output=True, text=True, check=True).stdout.strip()
    e = {**os.environ, "PATH": os.path.join(s, "lib", "rustlib", "x86_64-pc-windows-gnu", "bin", "self-contained") + os.pathsep + os.environ["PATH"]}; e.pop("RUSTFLAGS", None)
    def cargo(ort, ziel, **x): subprocess.run(["cargo", "build", "--release", "--locked", "--target-dir", os.path.join(BAU, ziel)], cwd=ort, env={**e, **x}, check=True)
    cargo(os.path.join(A, "dlltool"), "dlltool")                              # Rusts eigenes dlltool braucht einen Assembler, der nicht dabei ist
    D = {"CARGO_ENCODED_RUSTFLAGS": "\x1f".join(["-Cdlltool=" + os.path.join(BAU, "dlltool", "release", "dlltool.exe").replace("\\", "/"), "--remap-path-prefix=" + os.path.expanduser("~") + "=~"])}      # keine eigenen Pfade im Programm
    v = {tomllib.load(open(os.path.join(A, *o, "Cargo.toml"), "rb"))["package"]["version"] for o in ((), ("installer",))}; assert len(v) == 1, f"App und Installer haben verschiedene Versionen: {v}"
    p = io.BytesIO(); bild(256).save(p, "PNG"); s = os.path.join(A, "symbol.png")
    if not os.path.exists(s) or open(s, "rb").read() != p.getvalue(): open(s, "wb").write(p.getvalue())
    with ThreadPoolExecutor() as pool:                                        # App und Installer gleichzeitig
        for x in [pool.submit(cargo, A, KENN, **D)] + ([pool.submit(cargo, os.path.join(A, "installer"), KENN + "-installer", **D)] if "--installer" in sys.argv else []): x.result()
    r = os.path.join(BAU, KENN, "release"); neu = os.path.join(r, "fertig.exe"); shutil.copy(os.path.join(r, "studio3d.exe"), neu); passt(neu); ressourcen(neu, was=NAME); shutil.copy(neu, os.path.join(Z, NAME + ".exe"))
    markt(); git()
    print("App:", os.path.join(Z, NAME + ".exe"), os.path.getsize(neu) // 1024, "KB")
    if "--installer" in sys.argv: installer()
