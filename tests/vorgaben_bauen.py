"""Schreibt vorgaben.json (Felder und Vorgaben je Schritt) aus daten/schritte.json, damit Claude und Oberfläche dieselben Bausteine kennen.
Nach Änderungen an schritte.json: python tests/vorgaben_bauen.py"""
import json, os
Z = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); d = json.load(open(os.path.join(Z, "daten", "schritte.json"), encoding="utf-8")); o = {}
for k, t in d["typ"].items():
    f = t["f"]; vor = {**{x["k"]: x["d"] for x in f if "d" in x}, **t.get("vor", {}), **({a: "0" for a in ("x", "y", "z", "rx", "ry", "rz")} if t.get("lage") else {})}
    o[k] = {"name": t["n"], "grund": k in d["grund"], "vorgabe": vor, "felder": [{"k": x["k"], "l": x["l"], **({"o": [a[0] for a in x["o"]]} if x.get("o") else {})} for x in f if x.get("l")]}
if __name__ == "__main__":
    with open(os.path.join(Z, "vorgaben.json"), "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False, indent=1)
