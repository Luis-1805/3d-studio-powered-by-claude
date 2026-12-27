"""Updates aus den GitHub-Releases: nachsehen, laden, Prüfsumme vergleichen. Installiert wird erst beim Beenden oder auf Wunsch, das übernimmt die App."""
import ctypes, hashlib, json, os, re, shutil, subprocess, threading, urllib.error, urllib.parse, urllib.request
REPO = "Luis-1805/3d-studio-powered-by-claude"
DATEI = "3D-Studio-Powered-by-Claude-Setup.exe"
API = os.environ.get("STUDIO_UPDATE_TEST") or "https://api.github.com"      # nur für den Selbsttest eine andere Adresse
TEST = bool(os.environ.get("STUDIO_UPDATE_TEST")); ORT = [""]; GROESSE = 900_000_000; HIER = os.path.dirname(os.path.abspath(__file__))
_schloss = threading.Lock(); STAND = {"stand": "unbekannt"}; MELDE = [lambda: None]

class Zugang(ValueError): pass
class _OhneZugang(urllib.request.HTTPRedirectHandler):
    def redirect_request(s, req, fp, code, msg, headers, neu):
        """GitHub leitet Downloads auf einen Speicher um. Dorthin darf der Zugangsschlüssel nicht mit."""
        r = super().redirect_request(req, fp, code, msg, headers, neu)
        if r and urllib.parse.urlsplit(neu).netloc != urllib.parse.urlsplit(req.full_url).netloc: r.remove_header("Authorization")
        if r and not TEST and urllib.parse.urlsplit(neu).scheme != "https": raise ValueError("Unsichere Weiterleitung beim Update")
        return r
_auf = urllib.request.build_opener(_OhneZugang)

def schluessel(): return ""

def _hol(pfad, zugang="", art="application/vnd.github+json"):
    r = urllib.request.Request(pfad if "://" in pfad else API + pfad, headers={"User-Agent": "3D-Studio", "Accept": art, "X-GitHub-Api-Version": "2022-11-28", **({"Authorization": "Bearer " + zugang} if zugang else {})})
    try: return _auf.open(r, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404): raise Zugang("limit" if e.headers.get("X-RateLimit-Remaining") == "0" else str(e.code)) from None
        raise ValueError(f"GitHub antwortet mit Fehler {e.code}. Das Studio versucht es später noch einmal") from None
    except OSError: raise ValueError("GitHub ist nicht erreichbar. Besteht eine Internetverbindung?") from None

def zahl(v):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(v).strip()); return tuple(map(int, m.groups())) if m else (0, 0, 0)
def _neueste():
    pfad = f"/repos/{REPO}/releases/latest"
    try:
        with _hol(pfad, schluessel()) as a: return json.loads(a.read(3_000_000))
    except Zugang as e:
        if str(e) == "limit": raise ValueError("GitHub bittet um eine Pause. Das Studio versucht es später noch einmal") from None
        return None

def _setze(**x): STAND.clear(); STAND.update(x); MELDE[0]()
def _ordner(): return os.path.join(ORT[0], "update")
def pruefe(jetzt, laden):
    """Nachsehen und bei Bedarf laden. Ein fertig geladenes Update wird vor jeder Verwendung neu geprüft."""
    if not _schloss.acquire(blocking=False): return
    try:
        _setze(stand="sucht"); r = _neueste()
        if not r or zahl(r.get("tag_name")) <= zahl(jetzt): shutil.rmtree(_ordner(), ignore_errors=True); shutil.rmtree(os.path.join(ORT[0], "pakete"), ignore_errors=True); return _setze(stand="aktuell")
        a = next((a for a in r.get("assets") or [] if a.get("name") == DATEI), None); v = ".".join(map(str, zahl(r["tag_name"]))); summe = re.fullmatch(r"sha256:([0-9a-f]{64})", str((a or {}).get("digest") or ""))
        info = {"version": v, "text": str(r.get("body") or "")[:20000], "seite": f"https://github.com/{REPO}/releases/tag/{r['tag_name']}", "groesse": (a or {}).get("size", 0), "laden": _groesse(r, a) if a else 0}
        if not a or not summe or not 0 < a["size"] < GROESSE: return _setze(stand="fehler", fehler=f"Version {v} ist da, aber ohne prüfbaren Installer", **info)
        z = os.path.join(_ordner(), f"{v}-{DATEI}")
        if not _stimmt(z, summe[1]):
            if not laden: return _setze(stand="neu", **info)
            _lade(a, r, z, summe[1], info)
        _pakete(z, info); _setze(stand="bereit", datei=z, summe=summe[1], **info)
    except Zugang: _setze(stand="zugang")
    except (ValueError, OSError, subprocess.SubprocessError, KeyError) as e: _setze(stand="fehler", fehler=str(e) if isinstance(e, ValueError) else "Das Update ließ sich nicht laden. Das Studio versucht es später noch einmal")
    finally: _schloss.release()
def _groesse(r, a):
    """Was das Update insgesamt lädt: das kleine Setup und die Pakete, die hier noch nicht genauso installiert sind."""
    try:
        with open(os.path.join(HIER, "pakete.txt"), encoding="utf-8") as f: da = {z[1:17] for z in f if z.startswith("#")}
    except OSError: da = set()
    return a["size"] + sum(x["size"] for x in r.get("assets") or [] if (m := re.fullmatch(r"paket-([0-9a-f]{16})\.xz", str(x.get("name")))) and m[1] not in da)
def _pakete(z, info):
    """Das Setup holt seine Pakete selbst und prüft sie. Hier schon vorab, damit nach dem Schließen nichts mehr zu laden ist."""
    vorn = info["groesse"] / info["laden"] * 100; ende = ""; _setze(stand="laedt", prozent=int(vorn), **info)
    with subprocess.Popen([z, "/laden", "/D=" + HIER], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=os.path.dirname(z), creationflags=0x08000000) as p:
        for b in p.stdout:
            ende = b.decode("utf-8", "replace").strip()
            if ende.isdigit() and (n := int(vorn + (100 - vorn) * int(ende) / 100)) > STAND["prozent"]: STAND["prozent"] = n; MELDE[0]()
    if ende == "zugang": raise Zugang("pakete")
    if ende != "fertig": raise ValueError(ende.removeprefix("fehler ") if ende.startswith("fehler ") else "Das Update ließ sich nicht laden. Das Studio versucht es später noch einmal")
def _stimmt(p, summe):
    try:
        with open(p, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest() == summe
    except OSError: return False
def _lade(a, r, z, summe, info):
    shutil.rmtree(_ordner(), ignore_errors=True); os.makedirs(_ordner(), exist_ok=True)
    if shutil.disk_usage(_ordner()).free < info["laden"] * 5: raise ValueError("Für das Update ist zu wenig Platz auf der Festplatte")
    _setze(stand="laedt", prozent=0, **info); t = z + ".teil"
    with _hol(f"/repos/{REPO}/releases/assets/{int(a['id'])}", "", "application/octet-stream") as q, open(t, "wb") as f:
            n = p = 0
            while b := q.read(1 << 18):
                f.write(b); n += len(b)
                if n > a["size"]: raise ValueError("Der Download ist größer als angekündigt")
                if n * 100 // info["laden"] >= p + 2: p = n * 100 // info["laden"]; STAND["prozent"] = p; MELDE[0]()
    if not _stimmt(t, summe): os.path.exists(t) and os.remove(t); raise ValueError("Der Download ist beschädigt und wurde verworfen. Das Studio versucht es später noch einmal")
    os.replace(t, z)
def bereit():
    """Pfad des geprüften Installers oder leer."""
    return STAND["datei"] if STAND.get("stand") == "bereit" and _stimmt(STAND["datei"], STAND["summe"]) else ""
