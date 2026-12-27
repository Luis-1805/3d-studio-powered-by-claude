"""Claude im Studio: startet das Claude-Programm (Claude Code) je Nachricht im Hintergrund und gibt ihm nur die Studio-Werkzeuge (mcp_studio.py).
Kein Zugriff auf Shell oder Dateien. Es gilt die Anmeldung des Nutzers in Claude Code; das Studio sieht keine Zugangsdaten."""
import urllib.parse, base64, datetime, glob, json, os, re, shutil, subprocess, sys, tempfile, threading, time
import uuid, akte, orte, versionen
HIER = os.path.dirname(os.path.abspath(__file__)); HEIM = os.path.expanduser("~"); LEISE = 0x08000000 if os.name == "nt" else 0
LAUF, schloss = {}, threading.RLock(); _status = [0, None]; _info, _infoschloss = [0, None], threading.Lock()
GESPERRT = ("makerworld.com", "*.makerworld.com", "makerworld.com.cn", "*.makerworld.com.cn")      # untersagt automatische und KI-Zugriffe (Nutzungsbedingungen, Abschnitt 9)
FRIST = 1800                                                              # Sekunden je Nachricht

def programm():
    p = shutil.which("claude") or next((x for x in (os.path.join(HEIM, ".local", "bin", "claude.exe"),) if os.path.exists(x)), None)
    if p: return p
    L = os.environ.get("LOCALAPPDATA", ""); A = os.environ.get("APPDATA", "")   # sonst das mit der Claude-App gelieferte, neueste zuerst
    f = [x for m in (os.path.join(L, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe"), os.path.join(A, "Claude", "claude-code", "*", "claude.exe"), os.path.join(A, "Claude", "claude-code", "*", "*", "claude.exe")) for x in glob.glob(m)]
    return max(f, key=os.path.getmtime) if f else None

def umgebung():
    """Ohne geerbte Claude-Variablen einer fremden Sitzung. Es gilt die Anmeldung in Claude Code oder ein selbst gesetzter ANTHROPIC_API_KEY."""
    e = {k: v for k, v in os.environ.items() if k.upper() == "ANTHROPIC_API_KEY" or not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}; e["MCP_TOOL_TIMEOUT"] = "900000"; e["PYTHONIOENCODING"] = "utf-8"; return e

def befehl(*a):
    p = programm(); t = os.environ.get("STUDIO_CLAUDE_TEST")               # nur für tests/
    return [sys.executable, t, *a] if t else [p, *a]

def status(frisch=False):
    if os.environ.get("STUDIO_CLAUDE_TEST"): return {"da": True, "angemeldet": True}
    if not programm(): return {"da": False, "angemeldet": False}
    if frisch or time.time() - _status[0] > 60 or not _status[1]:
        try: j = json.loads(subprocess.run(befehl("auth", "status"), capture_output=True, env=umgebung(), timeout=30, creationflags=LEISE).stdout)
        except (ValueError, OSError, subprocess.TimeoutExpired): j = {}
        _status[:] = [time.time(), {"da": True, "angemeldet": bool(j.get("loggedIn"))}]
    return _status[1]

def _frage(*was):
    """Stellt dem Claude-Programm Steuerfragen, ohne eine Nachricht zu senden (verbraucht nichts). Antworten in gleicher Reihenfolge, None = keine."""
    p = subprocess.Popen(befehl("-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--restricted", "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands"),
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=tempfile.gettempdir(), env=umgebung(), creationflags=LEISE)
    uhr = threading.Timer(30, _ende, (p,)); uhr.daemon = True; uhr.start(); r = {}
    try:
        p.stdin.write(b"".join(json.dumps({"type": "control_request", "request_id": w, "request": {"subtype": w}}).encode() + b"\n" for w in was)); p.stdin.flush()
        for z in p.stdout:
            try: e = json.loads(z)
            except ValueError: continue
            if e.get("type") == "control_response": x = e["response"]; r[x.get("request_id")] = x.get("response") if x.get("subtype") == "success" else None
            if len(r) == len(was): break
    except OSError: pass
    finally: uhr.cancel(); _ende(p)
    return [r.get(w) for w in was]

def _limits(u):
    """Nutzungslimits des Kontos: [{art, name, prozent, ende}]. Leer bei Konten ohne solche Grenzen."""
    R = (u or {}).get("rate_limits") or {}; L = R.get("limits") or [{"kind": k, "percent": x.get("utilization"), "resets_at": x.get("resets_at")} for k, f in (("session", "five_hour"), ("weekly_all", "seven_day")) if (x := R.get(f))]; out = []
    for x in L:
        if x.get("percent") is None: continue
        s = x.get("scope") or {}; m = s.get("model") if isinstance(s, dict) else s; m = m.get("display_name") if isinstance(m, dict) else m
        try: ende = datetime.datetime.fromisoformat(x["resets_at"]).timestamp()
        except (KeyError, TypeError, ValueError): ende = 0
        out.append({"art": "sitzung" if x.get("kind") == "session" else "woche", "name": str(m or ""), "prozent": round(float(x["percent"])), "ende": ende})
    return out

def info(alter=60):
    """Modelle mit genauer Version und der Stand der Nutzungslimits, höchstens alter Sekunden alt."""
    with _infoschloss:
        if _info[1] and time.time() - _info[0] < max(5, alter): return _info[1]
        if not status()["angemeldet"]: return {"modelle": [], "limits": [], "zeit": 0}
        try: a, u = _frage("initialize", "get_usage")
        except OSError: a = u = None
        alt = _info[1] or {"modelle": [], "limits": [], "zeit": 0}
        M = [{"wert": "" if m["value"] == "default" else m["value"], "genau": m.get("resolvedModel") or m["value"], "name": m.get("displayName") or m["value"], "text": m.get("description") or "", "stufen": m.get("supportedEffortLevels") or [], "mehr": bool(m.get("overflow"))} for m in (a or {}).get("models") or []]
        _info[:] = [time.time(), {"modelle": M or alt["modelle"], "limits": _limits(u) if u else alt["limits"], "zeit": time.time() if u else alt["zeit"]}]
        return _info[1]

DRUCKER = [lambda *a: "Bambu Lab X2D, Druckraum 256 × 256 × 261 mm, 0,4-mm-Düse"]      # setzt der Server: gewählter Drucker
def nur_modell(d):
    """Leer, wenn das Projekt gedruckt werden soll."""
    return "ja" if d and akte.info(d).get("zweck") == "modell" else ""
def anleitung(art="studio", d=None):
    lies = lambda n: open(os.path.join(HIER, n), encoding="utf-8").read()
    if art == "ablage": return lies("anleitung_ablage.md")
    ordnung = "\n\n" + lies("anleitung_ordnung.md") + "\n\n" + lies("anleitung_internet.md")
    if art == "code":
        t = lies("anleitung_code.md").replace("{DRUCKER}", DRUCKER[0](os.path.basename(d) if d else None)) + ordnung + _regeln()
        t += nur_modell(d) and "\n\n" + lies("anleitung_modell.md")
        try: t += "\n\n# Notizen des Projekts (CLAUDE.md, aktueller Stand)\n" + open(os.path.join(d, "quelle", "CLAUDE.md"), encoding="utf-8").read()[:60000]
        except OSError: pass
        try: t += "\n\n# Ende der früheren Unterhaltung (Hintergrund, keine neuen Aufträge)\n…" + open(os.path.join(d, "quelle", "FRUEHERER_CHAT.md"), encoding="utf-8").read()[-8000:]
        except OSError: pass
        return t
    t = lies("anleitung.md").replace("{DRUCKER}", DRUCKER[0](os.path.basename(d) if d else None)) + ordnung + (nur_modell(d) and "\n\n" + lies("anleitung_modell.md")); v = json.load(open(os.path.join(HIER, "vorgaben.json"), encoding="utf-8")); z = []
    for typ, d in v.items():
        z.append(f"- `{typ}` ({d['name']}): " + ", ".join(f"{f['k']} = {f['l']}" + (f" [{'|'.join(f['o'])}]" if f.get("o") and len(f["o"]) < 8 else "") + (f" ({d['vorgabe'][f['k']]})" if isinstance(d["vorgabe"].get(f["k"]), (str, bool)) and typ != "code" and d["vorgabe"][f["k"]] != "" else "") for f in d["felder"]))
    t += "\n\n# Alle Schritte: Feld = Bedeutung [Auswahl] (Vorgabe)\n" + "\n".join(z)
    return t + _regeln()

def _regeln():
    t = ""; W = orte.WERKZEUG                               # Erfahrungsregeln kommen aus dem Skill des Nutzers, damit es nur eine Quelle gibt
    try: t += "\n\n# " + re.search(r"## (Konstruktionsregeln.*?)(?=\n## |\Z)", open(os.path.join(W, "skill", "SKILL.md"), encoding="utf-8").read(), re.S)[1]
    except (OSError, TypeError): pass
    try: t += "\n\n" + open(os.path.join(W, "passungen.md"), encoding="utf-8").read()
    except OSError: pass
    return t

def verlauf(d):
    try: return json.load(open(os.path.join(d, "chat.json"), encoding="utf-8"))
    except (OSError, ValueError): return {"sitzung": None, "verlauf": []}

def stand(i, d):
    with schloss: l = LAUF.get(i)
    v = l["v"] if l else verlauf(d); return {"laeuft": bool(l), "verlauf": v["verlauf"][-200:], "modell": v.get("modell"), "aufwand": v.get("aufwand")}

def _sichere(d, v):
    t = os.path.join(d, "chat.json.tmp")
    with open(t, "w", encoding="utf-8") as f: json.dump(v, f, ensure_ascii=False)
    versionen.ersetze(t, os.path.join(d, "chat.json"))

def bild_ablegen(d, roh, endung):
    """Bild für den Chat ins Projekt legen (bilder/chat_….png)."""
    n = f"chat_{uuid.uuid4().hex[:12]}.{endung}"; os.makedirs(os.path.join(d, "bilder"), exist_ok=True)
    with open(os.path.join(d, "bilder", n), "wb") as f: f.write(roh)
    return n

def dazu(i, **e):
    """Bild oder Auswahlfrage von Claude in die laufende Unterhaltung setzen."""
    with schloss:
        if i not in LAUF: raise ValueError("Das geht nur im Studio-Chat")
        LAUF[i]["v"]["verlauf"].append({"wer": "claude", "zeit": time.time(), **e})

def senden(i, d, daten, art, text, kontext="", bilder=(), modell="", aufwand="", antwort=None, melden=lambda *a: None, fertig=lambda *a: None, dateien=(), bloecke=()):
    st = status()
    if not st["da"]: raise ValueError("Das Claude-Programm wurde auf diesem PC nicht gefunden")
    if not st["angemeldet"] and not status(True)["angemeldet"]: raise ValueError("Bitte zuerst in Claude Code anmelden")
    if modell and not re.fullmatch(r"[a-z][\w.\-\[\]]{1,60}", modell): raise ValueError("Unbekanntes Modell")
    if aufwand not in ("", "auto", "low", "medium", "high", "xhigh", "max"): raise ValueError("Unbekannter Denkaufwand")
    with schloss:
        if i in LAUF: raise ValueError("Claude arbeitet noch an der letzten Nachricht")
        v = verlauf(d); f = next((e for e in v["verlauf"] if antwort and e.get("fid") == antwort.get("fid") and "antwort" not in e), None)
        if f: f["antwort"] = [[str(w)[:300] for w in x] for x in antwort["wahl"]][:len(f["fragen"])]
        v["modell"] = modell; v["aufwand"] = aufwand; v["verlauf"].append({"wer": "du", "text": text, "bilder": len(bilder), "bilddateien": [bild_ablegen(d, base64.b64decode(b), {"image/png": "png", "image/webp": "webp"}.get(m, "jpg")) for m, b in bilder], **({"dateien": list(dateien)} if dateien else {}), "zeit": time.time()}); LAUF[i] = l = {"v": v, "p": None, "stopp": False}
    _sichere(d, v); threading.Thread(target=_lauf, args=(i, d, daten, art, l, text, kontext, bilder, (modell, aufwand), melden, fertig, bloecke), daemon=True).start()

def stoppen(i):
    with schloss: l = LAUF.get(i)
    if l:
        l["stopp"] = True
        if l["p"]: _ende(l["p"])
def _ende(p):
    if p.poll() is None: subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=LEISE) if os.name == "nt" else p.kill()

def _lauf(i, d, daten, art, l, text, kontext, bilder, modell, melden, fertig, bloecke=()):
    v = l["v"]; ver = v["verlauf"]; ab = len(ver)
    def sag(**e): ver.append({"wer": "claude", "zeit": time.time(), **e})
    try:
        for versuch in (0, 1):
            f = _einmal(i, d, daten, art, l, text, kontext, bilder, modell, melden, sag, bloecke)
            if f == "sitzung" and versuch == 0: v["sitzung"] = None; kontext = "Der frühere Chatverlauf ist nicht mehr verfügbar. Lies zuerst das Projekt.\n" + kontext; continue
            break
        if l["stopp"]: sag(art="info", text="Angehalten. Bereits gesicherte Änderungen bleiben.")
        elif f == "sitzung": v["sitzung"] = None; sag(art="fehler", text="Claude konnte nicht an den früheren Verlauf anknüpfen. Bitte schick die Nachricht noch einmal")
        elif f: sag(art="fehler", text=f)
    except Exception as e: sag(art="fehler", text=f"Claude ließ sich nicht starten: {e}")
    finally:
        for e in ver: e.pop("offen", None)
        try: fertig(i, next((e["text"] for e in reversed(ver[ab:]) if e.get("werkzeug") in ("projekt_aendern", "skript_starten") and e["text"] and not e.get("fehl")), "") or text.split("\n")[0][:90])
        except Exception as e: print("Abschluss:", e)
        try: _sichere(d, v)
        except OSError as e: print("Chat nicht gespeichert:", e)
        with schloss: LAUF.pop(i, None)                                   # erst nach dem Speichern, sonst liest die Oberfläche den alten Verlauf
        melden(i)

def _titel(b):
    e = b.get("input") or {}; n = b["name"].split("__")[-1]
    if n == "skript_starten": return ("Gestartet: " + " ".join([str(e.get("skript", "")), *map(str, e.get("argumente") or [])]))[:200]
    if n in ("Read", "Edit", "Write"): return {"Read": "Gelesen: ", "Edit": "Geändert: ", "Write": "Geschrieben: "}[n] + os.path.basename(str(e.get("file_path", "")))
    if n == "WebSearch": return ("Im Internet gesucht: " + str(e.get("query", "")))[:200]
    if n == "WebFetch": return ("Webseite gelesen: " + (urllib.parse.urlsplit(str(e.get("url", ""))).hostname or ""))[:200]
    return str(e.get("notiz") or e.get("titel") or "")[:200]

def _einmal(i, d, daten, art, l, text, kontext, bilder, modell, melden, sag, bloecke=()):
    v, ver = l["v"], l["v"]["verlauf"]; ort = os.path.join(os.path.dirname(d), "_cache", "claude"); os.makedirs(ort, exist_ok=True)
    sp = os.path.join(ort, re.sub(r"\W", "_", i) + ".md")
    with open(sp, "w", encoding="utf-8") as f: f.write(anleitung(art, d) + (orte.SPRACHE[0] == "en" and "\n\n" + open(os.path.join(HIER, "anleitung_englisch.md"), encoding="utf-8").read() or ""))
    py = os.path.join(os.path.dirname(sys.executable), "python.exe") if sys.executable.lower().endswith("pythonw.exe") else sys.executable
    mcp = json.dumps({"mcpServers": {"studio": {"command": py, "args": [os.path.join(HIER, "mcp_studio.py"), "--daten", daten, *(["--ablage"] if art == "ablage" else ["--projekt", i, *(["--code"] if art == "code" else [])])]}}})
    werk = {"code": "Read,Edit,Write,Glob,Grep,WebSearch,WebFetch", "ablage": ""}.get(art, "WebSearch,WebFetch")      # Dateiwerkzeuge gelten nur im Quellordner (--restricted, Arbeitsordner); Internet in allen Projekten
    a = ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--restricted", "--tools", werk, "--allowedTools", "mcp__studio" + ("," + werk if werk else ""), "--disallowedTools", ",".join(f"WebFetch(domain:{d})" for d in GESPERRT), "--permission-mode", "dontAsk",
         "--setting-sources", "", "--strict-mcp-config", "--mcp-config", mcp, "--system-prompt-file", sp, "--disable-slash-commands"]
    if modell[0]: a += ["--model", modell[0]]
    if modell[1] not in ("", "auto"): a += ["--effort", modell[1]]
    if v["sitzung"]: a += ["--resume", v["sitzung"]]
    p = l["p"] = subprocess.Popen(befehl(*a), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=os.path.join(d, "quelle") if art == "code" else ort, env=umgebung(), creationflags=LEISE)
    if l["stopp"]: _ende(p)
    uhr = threading.Timer(FRIST, _ende, (p,)); uhr.daemon = True; uhr.start(); err = []; threading.Thread(target=lambda: err.append(p.stderr.read().decode("utf-8", "replace")), daemon=True).start()
    inhalt = [{"type": "image", "source": {"type": "base64", "media_type": m, "data": b}} for m, b in bilder] + list(bloecke) + [{"type": "text", "text": (f"<studio>\n{kontext}\n</studio>\n\n" if kontext else "") + text}]
    try: p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": inhalt}}).encode() + b"\n"); p.stdin.close()
    except OSError: pass
    akt, fertig, fehler, letzte = None, False, None, 0
    for zeile in p.stdout:
        try: e = json.loads(zeile)
        except ValueError: continue
        t = e.get("type")
        if t == "system" and e.get("subtype") == "init":
            neu_id = e.get("session_id")
            if any(s.get("name") == "studio" and s.get("status") == "failed" for s in e.get("mcp_servers", [])): fehler = "Die Studio-Werkzeuge ließen sich nicht starten"
        elif t == "stream_event":
            x = e.get("event", {})
            if x.get("type") == "content_block_delta" and x["delta"].get("type") == "text_delta":
                if akt is None: akt = {"wer": "claude", "zeit": time.time(), "text": "", "offen": True}; ver.append(akt)
                akt["text"] += x["delta"]["text"]
                if time.time() - letzte > .15: letzte = time.time(); melden(i)
        elif t == "assistant":
            if e.get("error", "").startswith("authentication"): _status[0] = 0; fehler = "Bitte zuerst in Claude Code anmelden"; continue
            for b in e["message"].get("content", []):
                if b["type"] == "text" and b["text"].strip():
                    if akt is None: ver.append({"wer": "claude", "zeit": time.time(), "text": b["text"], "modell": e["message"].get("model") or ""})
                    else: akt["text"] = b["text"]; akt["modell"] = e["message"].get("model") or ""; akt.pop("offen", None); akt = None
                elif b["type"] == "tool_use": sag(art="werkzeug", werkzeug=b["name"].split("__")[-1], text=_titel(b), tid=b["id"])
            melden(i)
        elif t == "user" and isinstance(e.get("message", {}).get("content"), list):
            for b in e["message"]["content"]:
                if b.get("type") == "tool_result" and b.get("is_error"):
                    for w in ver:
                        if w.get("tid") == b.get("tool_use_id"): w["fehl"] = True
            melden(i)
        elif t == "result":
            fertig = True
            if e.get("is_error"):
                m = " ".join(map(str, e.get("errors") or [])) or str(e.get("result") or "")
                if "No conversation found" in m: fehler = "sitzung"
                else: fehler = fehler or m[:400] or "Claude hat abgebrochen"
            else: v["sitzung"] = e.get("session_id") or neu_id
    p.wait(); uhr.cancel()
    if not fertig and not l["stopp"] and not fehler:
        t = (err or [""])[0].strip(); fehler = "sitzung" if "No conversation found" in t else "Claude wurde unerwartet beendet" + (f": {t[-300:]}" if t else "")
    return fehler
