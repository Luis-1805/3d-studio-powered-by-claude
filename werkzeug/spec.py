"""Gemeinsame Hilfen für spec.json."""
def objekte(spec):   # alle Objekte, bei mehreren Platten mit Versatz wie in make3mf
    import math
    pl = spec.get("platten") or [{"objekte": spec["objekte"]}]; c = math.ceil(math.sqrt(len(pl))); S = 256 * 1.2
    return [dict(o, pos=[o["pos"][0] + (i % c) * S, o["pos"][1] - (i // c) * S]) for i, p in enumerate(pl) for o in p["objekte"]]
