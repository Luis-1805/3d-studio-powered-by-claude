"""Maße in Python-Skripten: benannte Zahlen am Anfang eines Generators (B, T, H = 40, 30, 20  # Außenmaße) finden und einzeln ändern.
Alles andere im Skript bleibt Zeichen für Zeichen, wie es ist."""
import ast, io, re, tokenize
NAME = re.compile(r"[A-ZÄÖÜ][A-ZÄÖÜ0-9_]*")

def _zahl(k):
    """Reine Zahl, auch negativ, sonst None."""
    m = -1 if isinstance(k, ast.UnaryOp) and isinstance(k.op, ast.USub) else 1; k = k.operand if m < 0 else k
    return m * k.value if isinstance(k, ast.Constant) and type(k.value) in (int, float) else None
def _stellen(roh):
    """[(Name, Wert, Knoten)] aller Zuweisungen auf oberster Ebene, deren Name nur einmal vergeben wird."""
    out, n = [], {}
    for z in ast.parse(roh).body:
        if isinstance(z, ast.AugAssign) and isinstance(z.target, ast.Name): n[z.target.id] = 2
        paare = []
        if isinstance(z, ast.AnnAssign) and z.value is not None: paare = [(z.target, z.value)]
        elif isinstance(z, ast.Assign):
            for t in z.targets: paare += zip(t.elts, z.value.elts) if isinstance(t, ast.Tuple) and isinstance(z.value, ast.Tuple) and len(t.elts) == len(z.value.elts) else [(t, z.value)]
            if len(z.targets) > 1: paare = [(t, None) for t, _ in paare]                    # A = B = 3: nicht einzeln änderbar
        for t, w in paare:
            for x in ast.walk(t):
                if isinstance(x, ast.Name): n[x.id] = n.get(x.id, 0) + 1
            if isinstance(t, ast.Name) and NAME.fullmatch(t.id) and w is not None and (v := _zahl(w)) is not None: out.append((t.id, v, w))
    return [x for x in out if n[x[0]] == 1]
def _notizen(roh):
    try: return {t.start[0]: t.string.lstrip("# ").strip() for t in tokenize.tokenize(io.BytesIO(roh).readline) if t.type == tokenize.COMMENT}
    except (tokenize.TokenError, SyntaxError): return {}
def lies(roh):
    """[{name, wert, notiz}] in der Reihenfolge des Skripts. Stehen mehrere Maße in einer Zeile, wird der Kommentar am Komma aufgeteilt, wenn es aufgeht."""
    try: S = _stellen(roh)
    except (SyntaxError, ValueError): return []
    N = _notizen(roh); zeilen = {}
    for x in S: zeilen.setdefault(x[2].end_lineno, []).append(x)
    out = []
    for z, L in zeilen.items():
        t = N.get(z, ""); T = [x.strip() for x in t.split(",")]; T = T if len(T) == len(L) else [t] * len(L)
        out += [{"name": n, "wert": f"{v:.10g}", "notiz": k[:160]} for (n, v, _), k in zip(L, T)]
    return out
def setze(roh, name, wert):
    """Skript (Bytes) mit dem neuen Wert. Prüft danach, dass sich sonst nichts geändert hat."""
    S = _stellen(roh); k = next((k for n, _, k in S if n == name), None)
    if k is None: raise ValueError(f"Das Maß „{name}“ gibt es im Skript nicht mehr")
    wert = float(wert)
    if not abs(wert) < 1e6: raise ValueError("Diese Zahl geht nicht")
    t = f"{wert:.10g}".encode(); L = roh.splitlines(True); z = k.lineno - 1; bom = 3 if z == 0 and roh.startswith(b"\xef\xbb\xbf") else 0
    if k.end_lineno != k.lineno: raise ValueError("Dieses Maß lässt sich hier nicht ändern")
    L[z] = L[z][:k.col_offset + bom] + t + L[z][k.end_col_offset + bom:]; neu = b"".join(L); soll = [(n, float(f"{wert:.10g}") if n == name else v) for n, v, _ in S]
    if [(n, v) for n, v, _ in _stellen(neu)] != soll: raise ValueError("Dieses Maß lässt sich hier nicht ändern")
    return neu
