"""Versionskontrolle je Projekt mit Git (eigenes .git im Projektordner). Unabhängig von der Git-Einstellung des Nutzers.
sichern(d, text, wer) legt nur dann eine Version an, wenn sich etwas geändert hat (oder erzwingen=True). Verlauf wird nie umgeschrieben."""
import hashlib, json, os, re, shutil, subprocess, threading, time
schloss = threading.RLock()
IGNORIERT = "info.json\nmw.json\nquelle/**/_viewer/\nquelle/**/_bau/\nquelle/_bau/\nquelle/**/__pycache__/\nquelle/__pycache__/\n" + "".join(f"quelle/**/*.{e}\n" for e in ("stl", "3mf", "step", "png", "jpg", "zip", "npz", "log", "b64.txt")) + "export/\nimport/\nbilder/\nvorschau.png\nchat.json\n*.tmp\n"
class GitFehler(Exception): pass

def ersetze(t, p):
    """os.replace mit Geduld: Windows verweigert es, solange jemand die Zieldatei gerade liest."""
    for n in range(40):
        try: return os.replace(t, p)
        except PermissionError:
            if n == 39: raise
            time.sleep(.05)

def git_da():
    """Das mitgelieferte Git, sonst das auf dem PC installierte, sonst None."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "git", "bin", "git.exe"); return p if os.path.isfile(p) else shutil.which("git")

def git(d, *a, roh=False):
    g = git_da()
    if not g: raise GitFehler("Git fehlt, deshalb gibt es keine Versionen. Installiere das Studio noch einmal")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}; env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    r = subprocess.run([g, "-C", d, "-c", "user.name=Du", "-c", "user.email=studio@localhost", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", "-c", "core.quotepath=false", *a],
                       capture_output=True, env=env, creationflags=0x08000000 if os.name == "nt" else 0)
    if r.returncode: raise GitFehler("Versionskontrolle: " + r.stderr.decode("utf-8", "replace").strip()[:300])
    return r.stdout if roh else r.stdout.decode("utf-8", "replace")

def rev(d, p=None):
    with open(p or os.path.join(d, "projekt.json"), "rb") as f: return hashlib.sha1(f.read()).hexdigest()[:12]

def _anlegen(d):
    if os.path.isdir(os.path.join(d, ".git")): return
    git(d, "init", "-q", "-b", "main")
    with open(os.path.join(d, ".gitignore"), "w", encoding="utf-8", newline="\n") as f: f.write(IGNORIERT)

def stand(d):
    """Zuletzt gesichertes Projekt oder None."""
    if not os.path.isdir(os.path.join(d, ".git")): return None
    try: return json.loads(git(d, "show", "HEAD:projekt.json", roh=True))
    except (GitFehler, ValueError): return None

def sichern(d, text=None, wer="Du", erzwingen=False):
    with schloss:
        _anlegen(d); alt = stand(d); git(d, "add", "-A"); ge = [z[3:].strip('"') for z in git(d, "status", "--porcelain").splitlines()]
        if not ge and not erzwingen: return None
        if not text:
            with open(os.path.join(d, "projekt.json"), encoding="utf-8") as f: neu = json.load(f)
            text = "Geändert: " + ", ".join(f"Bearbeitung „{os.path.basename(x)[:-5]}“" if x.startswith("aufsatz/") and x.endswith(".json") else os.path.basename(x) for x in ge[:4]) + (f" und {len(ge) - 4} weitere" if len(ge) > 4 else "") if neu.get("art") == "code" else beschreibe(alt, neu)
        r = rev(d); git(d, "commit", "-q", "--allow-empty", f"--author={wer} <{'claude' if wer == 'Claude' else 'studio'}@localhost>", "-m", re.sub(r"\s+", " ", text).strip()[:200] or "Änderung", "-m", f"Stand: {r}")
        v = os.path.join(d, "vorschau.png")
        if wer != "Claude" and os.path.exists(v) and os.path.getmtime(v) >= os.path.getmtime(os.path.join(d, "projekt.json")): bild_ablegen(d, r, open(v, "rb").read())
        return r

def bild_ablegen(d, r, png):
    os.makedirs(os.path.join(d, "bilder"), exist_ok=True)
    with open(os.path.join(d, "bilder", r + ".png"), "wb") as f: f.write(png)

def kopf(d):
    try: return re.search(r"Stand: (\w+)", git(d, "log", "-1", "--format=%b"))[1]
    except (GitFehler, TypeError): return None

_merk = {}                                                                 # Ordner -> (Stand, Liste): git nur fragen, wenn sich der Stand geändert hat
def _kopf_rev(d):
    try:
        with open(os.path.join(d, ".git", "HEAD"), encoding="ascii") as f: k = f.read().strip()
        if not k.startswith("ref: "): return k
        with open(os.path.join(d, ".git", *k[5:].split("/")), encoding="ascii") as f: return k + f.read().strip()
    except (OSError, ValueError): return None                              # z. B. gepackte Verweise: immer frisch lesen
def liste(d, n=300):
    if not os.path.isdir(os.path.join(d, ".git")): return []
    k = _kopf_rev(d); m = _merk.get(d)
    L = m[1] if k and m and m[0] == k and (len(m[1]) < m[2] or m[2] >= n) else None
    if L is None: L = _liste(d, max(n, 300)); _merk[d] = (k, L, max(n, 300))
    return [{**v, "bild": bool(v["stand"]) and os.path.exists(os.path.join(d, "bilder", v["stand"] + ".png"))} for v in L[:n]]
def _liste(d, n):
    out = []
    for z in git(d, "log", f"-n{n}", "--format=%H%x1f%an%x1f%at%x1f%s%x1f%b%x1e").split("\x1e"):
        t = z.strip("\n").split("\x1f")
        if len(t) < 5: continue
        m = re.search(r"Stand: (\w+)", t[4]); r = m[1] if m else ""
        out.append({"id": t[0], "wer": t[1], "zeit": int(t[2]), "text": t[3], "stand": r})
    return out

def lade(d, i):
    if not re.fullmatch(r"[0-9a-f]{7,40}", str(i)): raise GitFehler("Ungültige Version")
    return json.loads(git(d, "show", f"{i}:projekt.json", roh=True))

def hole_quelle(d, i):
    """Setzt den Quellordner eines Skript-Projekts auf einen früheren Stand. Vorher muss gesichert sein."""
    if not re.fullmatch(r"[0-9a-f]{7,40}", str(i)): raise GitFehler("Ungültige Version")
    git(d, "restore", f"--source={i}", "--staged", "--worktree", "--", "quelle")
    git(d, "rm", "-r", "-q", "-f", "--ignore-unmatch", "--", "aufsatz")          # Bearbeitungen des Nutzers gehören zum selben Stand
    if git(d, "ls-tree", i, "aufsatz").strip(): git(d, "restore", f"--source={i}", "--staged", "--worktree", "--", "aufsatz")

FELD = {"b": "Breite", "t": "Tiefe", "h": "Höhe", "r": "Radius/Breite", "d": "Durchmesser", "w": "Wand", "op": "Wirkung", "formen": "Skizze", "punkte": "Auswahl", "a": "Abstand", "l": "Länge", "text": "Text", "code": "Code"}
def beschreibe(alt, neu):
    """Kurzer Satz, was sich zwischen zwei Projektständen geändert hat."""
    if not alt: return "Projekt angelegt" if not neu.get("schritte") else f"Projekt angelegt mit {len(neu['schritte'])} Schritten"
    s = []; A, N = ({x["id"]: x for x in p.get("schritte", [])} for p in (alt, neu)); PA, PN = ({x["name"]: x["wert"] for x in p.get("params", [])} for p in (alt, neu))
    s += [f"{k} {PA[k]} → {v}" if k in PA else f"Parameter {k} = {v}" for k, v in PN.items() if PA.get(k) != v]; s += [f"Parameter {k} entfernt" for k in PA if k not in PN]
    s += [f"„{v['name']}“ hinzugefügt" for k, v in N.items() if k not in A]; s += [f"„{v['name']}“ entfernt" for k, v in A.items() if k not in N]
    for k, v in N.items():
        if k not in A or A[k] == v: continue
        a = A[k]
        if a.get("aktiv", True) != v.get("aktiv", True): s.append(f"„{v['name']}“ {'ein' if v.get('aktiv', True) else 'aus'}geschaltet")
        if a["name"] != v["name"]: s.append(f"„{a['name']}“ heißt jetzt „{v['name']}“")
        g = [x for x in v["p"] if a["p"].get(x) != v["p"][x]]
        if g and set(g) <= {"x", "y", "z"}: s.append(f"„{v['name']}“ verschoben")
        elif g and set(g) <= {"rx", "ry", "rz"}: s.append(f"„{v['name']}“ gedreht")
        elif len(g) == 1 and isinstance(v["p"][g[0]], str) and len(v["p"][g[0]]) < 24 and g[0] not in ("ziel", "quelle", "werkzeug", "code"): s.append(f"„{v['name']}“: {FELD.get(g[0], g[0])} {a['p'].get(g[0], '')} → {v['p'][g[0]]}")
        elif g: s.append(f"„{v['name']}“ geändert ({', '.join(dict.fromkeys(FELD.get(x, x) for x in g[:3]))})")
    if not s and [x["id"] for x in alt.get("schritte", [])] != [x["id"] for x in neu.get("schritte", [])]: s.append("Reihenfolge der Schritte geändert")
    if not s and alt.get("farben") != neu.get("farben"): s.append("Farben geändert")
    return ("; ".join(s[:4]) + (f" und {len(s) - 4} weitere" if len(s) > 4 else "")) or "Kleine Änderung"
