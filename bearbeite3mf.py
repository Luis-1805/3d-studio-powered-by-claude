"""Teile und Druckplatten aus einer Bambu-3MF nehmen oder umbenennen. Alles andere (Lage, Druckeinstellungen, Bemalung) bleibt wie es ist.
Teile sind (Objekt, Instanz, Teil), so wie netzdatei.voll_3mf sie nennt; Platten zählen ab 1."""
import json, math, os, re, xml.etree.ElementTree as ET, zipfile
MS, KONF = "Metadata/model_settings.config", "Metadata/project_settings.config"
_attr = lambda t, n: (m := re.search(rb'(?<![\w:])' + n + rb'="([^"]*)"', t)) and m[1].decode()
_meta = lambda e: {m.get("key"): m for m in e.findall("metadata")}
def _setze(e, k, w):
    m = _meta(e).get(k)
    if m is None: m = ET.Element("metadata", {"key": k}); e.insert(0, m)
    m.set("value", w)

def aendern(von, nach, weg=(), namen=None, platten=None, platten_weg=()):
    """namen: {(Objekt, Teil): Name}, platten: {Nummer: Name}. Mindestens ein Teil muss bleiben."""
    with zipfile.ZipFile(von) as a:
        N = a.namelist(); haupt = next((n for n in N if n.lower() == "3d/3dmodel.model"), None)
        if not haupt or MS not in N or KONF not in N: raise ValueError("Diese 3MF stammt nicht aus Bambu Studio, ihre Teile lassen sich nicht einzeln bearbeiten. „Als Projekt bearbeiten“ geht trotzdem")
        m = a.read(haupt); ms = ET.fromstring(a.read(MS)); cfg = json.loads(a.read(KONF)); neu = {}; fort = set()
        IT = [x[0] for x in re.finditer(rb"<item\b[^>]*?/>|<item\b[^>]*>.*?</item>", m, re.S)]; ids = [_attr(t, b"objectid") for t in IT]; zahl = {}; stueck = []
        for i in ids: stueck.append((i, zahl.get(i, 0))); zahl[i] = zahl.get(i, 0) + 1
        reihe = list(dict.fromkeys(ids)); obj = {o.get("id"): o for o in ms.iter("object")}; PL = list(ms.iter("plate")); wo = {}
        inst = lambda i: ((x := {k: v.get("value") for k, v in _meta(i).items()}).get("object_id"), int(x.get("instance_id") or 0))
        for n, p in enumerate(PL):
            for i in p.findall("model_instance"): wo[inst(i)] = n
        pw = {int(n) - 1 for n in platten_weg}
        if pw - set(range(len(PL))): raise ValueError("Diese Druckplatte gibt es nicht")
        # Welche Stücke fallen ganz weg, bei welchen nur einzelne Teile?
        W = {}; ganz = {s for s in stueck if wo.get(s) in pw}; teilweg = {}
        for o, n, t in weg:
            if (str(o), int(n)) not in stueck: raise ValueError("Dieses Teil gibt es in der Datei nicht mehr")
            W.setdefault((str(o), int(n)), set()).add(str(t))
        for s, T in W.items():
            fest = {p.get("id") for p in obj[s[0]].findall("part") if p.get("subtype", "normal_part") == "normal_part"} if s[0] in obj else set()
            if fest <= T or not fest: ganz.add(s)
            else: teilweg.setdefault(s[0], set()).update(T & fest)
        if len(ganz) == len(stueck): raise ValueError("Mindestens ein Teil muss bleiben. Zum Entfernen von allem lösche die ganze Datei")
        betroffen = {wo[s] for s in ganz if s in wo} | {wo[s] for s in stueck if s[0] in teilweg and s in wo}
        # Baum: Stücke raus, bei gelöschten Platten rücken die folgenden nach
        try: xy = [[float(k) for k in p.split("x")] for p in cfg["printable_area"]]; bett = [max(p[k] for p in xy) - min(p[k] for p in xy) for k in (0, 1)]
        except (KeyError, ValueError, IndexError): bett = [256.0, 256.0]
        bleibt = [n for n in range(len(PL)) if n not in pw]
        if PL and not bleibt: raise ValueError("Mindestens eine Druckplatte muss bleiben")
        def ort(k, n): sp = math.ceil(math.sqrt(n)) or 1; return (k % sp) * bett[0] * 1.2, -(k // sp) * bett[1] * 1.2
        def schieb(t, s):
            if not pw or s not in wo: return t
            (x, y), (u, v) = ort(wo[s], len(PL)), ort(bleibt.index(wo[s]), len(bleibt)); z = (_attr(t, b"transform") or "1 0 0 0 1 0 0 0 1 0 0 0").split(); z[9] = repr(round(float(z[9]) + u - x, 6)); z[10] = repr(round(float(z[10]) + v - y, 6)); w = b'transform="' + " ".join(z).encode() + b'"'
            return re.sub(rb'(?<![\w:])transform="[^"]*"', w, t) if _attr(t, b"transform") else t.replace(b"<item", b"<item " + w, 1)
        n = iter(zip(IT, stueck)); m = re.sub(rb"<item\b[^>]*?/>|<item\b[^>]*>.*?</item>", lambda _: (lambda t, s: b"" if s in ganz else schieb(t, s))(*next(n)), m, flags=re.S)
        nr = {}; lauf = {}
        for s in stueck:
            if s not in ganz: nr[s] = lauf.get(s[0], 0); lauf[s[0]] = nr[s] + 1
        tot = {i for i in reihe if i not in lauf}
        def block(x):
            i = _attr(x[0].split(b">", 1)[0], b"id")
            if i in teilweg: return re.sub(rb"<component\b[^>]*?/>", lambda c: b"" if _attr(c[0], b"objectid") in teilweg[i] else c[0], x[0])
            return x[0]
        O = re.compile(rb"<object\b[^>]*>.*?</object>", re.S); pfade = lambda t: {p.decode().lstrip("/") for p in re.findall(rb'<component\b[^>]*\bp:path="([^"]+)"', t)}; vorher = pfade(m); m = O.sub(block, m)
        if tot or teilweg:                                                    # nicht mehr gebrauchte Formen, auch die eigenen Dateien der Teile
            while True:
                da = {_attr(t, b"objectid") for t in re.findall(rb"<(?:item|component)\b[^>]*>", m) if b"p:path" not in t}; k = O.sub(lambda x: x[0] if _attr(x[0].split(b">", 1)[0], b"id") in da else b"", m)
                if k == m: break
                m = k
            fort |= vorher - pfade(m)
        neu[haupt] = m
        # Angaben von Bambu Studio
        for i in tot:
            if i in obj: ms.remove(obj[i])
        for i, T in teilweg.items():
            for p in obj[i].findall("part"):
                if p.get("id") in T: obj[i].remove(p)
            q = obj[i].findall("part"); x = _meta(q[0]).get("extruder") if len(q) == 1 else None
            if x is not None and x.get("value") not in (None, "0"): _setze(obj[i], "extruder", x.get("value"))      # bei einteiligen Objekten zählt nur die Angabe am Objekt
        for (o, t), name in (namen or {}).items():
            e = obj.get(str(o)); name = re.sub(r"\s+", " ", str(name)).strip()[:120]
            if e is None or not name: raise ValueError("Der Name fehlt")
            fest = [p for p in e.findall("part") if p.get("subtype", "normal_part") == "normal_part"]
            for p in fest:
                if p.get("id") == str(t): _setze(p, "name", name)
            if len(fest) < 2 or t is None: _setze(e, "name", name)
        for k, p in enumerate(PL):
            if k in pw: ms.remove(p); continue
            for i in p.findall("model_instance"):
                s = inst(i)
                if s not in nr: p.remove(i)
                else: _setze(i, "instance_id", str(nr[s]))
            if pw: _setze(p, "plater_id", str(bleibt.index(k) + 1))
            if k + 1 in (platten or {}): _setze(p, "plater_name", str(platten[k + 1]).strip()[:120])
            if pw or k in betroffen:
                for q, e in _meta(p).items():
                    if q.endswith("_file"): p.remove(e)
        for A in ms.iter("assemble"):
            for i in A.findall("assemble_item"):
                s = (i.get("object_id"), int(i.get("instance_id") or 0))
                if s in nr: i.set("instance_id", str(nr[s]))
                elif s in stueck: A.remove(i)
        neu[MS] = ET.tostring(ms, encoding="utf-8", xml_declaration=True)
        # Vorschaubilder und Druckdaten der geänderten Platten gelten nicht mehr
        for f in N:
            p = re.fullmatch(r"Metadata/(?:plate|plate_no_light|top|pick)_(\d+)(?:_small)?\.(?:png|json|gcode|gcode\.md5)", f)
            if p and (pw or int(p[1]) - 1 in betroffen): fort.add(f)
        fort |= {"Metadata/slice_info.config"} | {f for f in N if f.endswith((".gcode", ".gcode.md5"))} | ({f for f in N if ".thumbnails/" in f} if 0 in betroffen or pw else set())
        if pw:
            for k in ("wipe_tower_x", "wipe_tower_y"):
                if isinstance(cfg.get(k), list) and len(cfg[k]) == len(PL): cfg[k] = [x for j, x in enumerate(cfg[k]) if j not in pw]
            neu[KONF] = json.dumps(cfg, indent=4, ensure_ascii=False).encode(); fort.add("Metadata/filament_sequence.json")
            f = "Metadata/custom_gcode_per_layer.xml"
            if f in N:
                x = ET.fromstring(a.read(f))
                for p in list(x.iter("plate")):
                    j = p.find("plate_info"); k = int(j.get("id")) - 1 if j is not None else -1
                    if k in pw: x.remove(p)
                    elif k in bleibt: j.set("id", str(bleibt.index(k) + 1))
                neu[f] = ET.tostring(x, encoding="utf-8", xml_declaration=True)
        if tot:                                                               # diese Dateien zählen die Objekte der Reihe nach
            um = {i + 1: k + 1 for k, i in enumerate(i for i, o in enumerate(reihe) if o not in tot)}
            for f in ("Metadata/cut_information.xml", "Metadata/layer_config_ranges.xml"):
                if f in N: neu[f] = re.sub(rb'<object id="(\d+)"(?:\s*/>|>.*?</object>)', lambda x: x[0].replace(b'id="' + x[1] + b'"', b'id="%d"' % um[int(x[1])], 1) if int(x[1]) in um else b"", a.read(f), flags=re.S)
            for f in ("Metadata/layer_heights_profile.txt", "Metadata/brim_ear_points.txt"):
                if f in N: neu[f] = b"".join(z if not (x := re.match(rb"object_id=(\d+)", z)) else z.replace(x[0], b"object_id=%d" % um[int(x[1])], 1) if int(x[1]) in um else b"" for z in a.read(f).splitlines(True))
        rest = {n.lower() for n in N if n not in fort}
        for f in N:                                                           # Verweise auf entfernte Dateien
            if f.endswith(".rels") and fort: neu[f] = re.sub(rb"<Relationship\b[^>]*?/>", lambda x: x[0] if (_attr(x[0], b"Target") or "").lstrip("/").lower() in rest or not (_attr(x[0], b"Target") or "").startswith("/") else b"", a.read(f))
        os.makedirs(os.path.dirname(nach), exist_ok=True); t = nach + ".tmp"
        with zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as b:
            for i in a.infolist():
                if i.filename not in fort: b.writestr(i, neu[i.filename] if i.filename in neu else a.read(i), zipfile.ZIP_DEFLATED)
    os.replace(t, nach)
