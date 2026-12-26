"""Erzeugt web/vorlagen.json (Startvorlagen). Nach Änderungen: python tests/vorlagen_bauen.py && python tests/test_kern.py"""
import json, os
def S(id, typ, name, **p): return {"id": id, "typ": typ, "name": name, "aktiv": True, "p": p}
def P(*z): return [{"name": n, "wert": str(w), "notiz": t} for n, w, t in z]
V = []
V.append({"name": "Dose mit Deckel", "text": "Steckdeckel mit einstellbarem Spiel", "params": P(("B", 80, "Breite außen"), ("T", 60, "Tiefe außen"), ("H", 40, "Höhe"), ("W", 2, "Wandstärke"), ("R", 8, "Eckradius"), ("Spiel", 0.2, "Spiel je Seite")),
 "schritte": [S("a1", "quader", "Dose", b="B", t="T", h="H", r="R", op="neu"), S("a2", "fase", "Unterkante", ziel="a1", wahl="unten", r="0.4"), S("a3", "aushoehlen", "Innenraum", ziel="a1", w="W"),
  S("a4", "quader", "Deckel", b="B", t="T", h="W", r="R", op="neu", x="B + 10"), S("a5", "quader", "Steckrand", b="B - 2*W - 2*Spiel", t="T - 2*W - 2*Spiel", h="4", r="R - W - Spiel", op="plus", ziel="a4", x="B + 10", z="W"),
  S("a6", "quader", "Rand hohl", b="B - 4*W - 2*Spiel", t="T - 4*W - 2*Spiel", h="5", r="R - 2*W - Spiel", op="minus", ziel="a4", x="B + 10", z="W")]})
V.append({"name": "Haltewinkel", "text": "Winkel mit Rippe und Senklöchern", "params": P(("L", 60, "Schenkel unten"), ("H", 60, "Schenkel hinten"), ("B", 40, "Breite"), ("S", 5, "Materialstärke"), ("D", 4.5, "Schraubenloch")),
 "schritte": [S("a1", "skizze", "Winkel", op="neu", art="ziehen", h="B", beidseitig=True, rx="90", ry="90", rz="0", formen=[{"typ": "vieleck", "punkte": [["0", "0", "0"], ["L", "0", "2"], ["L", "S", "2"], ["S", "S", "6"], ["S", "H", "2"], ["0", "H", "2"]]}]),
  S("a2", "skizze", "Rippe", op="plus", ziel="a1", art="ziehen", h="S", beidseitig=True, rx="90", ry="90", rz="0", formen=[{"typ": "vieleck", "punkte": [["S/2", "S/2", "0"], ["L*0.75", "S/2", "0"], ["L*0.75", "S", "0"], ["S", "H*0.75", "0"], ["S/2", "H*0.75", "0"]]}]),
  S("a3", "loch", "Löcher unten", ziel="a1", art="senk", d="D", dk="D*2", tk="3", tiefe="0", y="L*0.6", z="S", nx="2", ax="B - 16", ny="1", ay="10"),
  S("a4", "loch", "Löcher hinten", ziel="a1", art="senk", d="D", dk="D*2", tk="3", tiefe="0", y="S", z="H*0.6", rx="-90", nx="2", ax="B - 16", ny="1", ay="10")]})
V.append({"name": "Namensschild", "text": "Schild mit erhabener Schrift", "params": P(("B", 90, "Breite"), ("H", 30, "Höhe"), ("S", 3, "Stärke"), ("Schrift", 14, "Schriftgröße")),
 "schritte": [S("a1", "quader", "Schild", b="B", t="H", h="S", r="4", op="neu"), S("a2", "fase", "Unterkante", ziel="a1", wahl="unten", r="0.4"), S("a3", "text", "Schrift", text="Werkstatt", g="Schrift", h="1", schrift="Arial", fett=True, op="neu", z="S")]})
V.append({"name": "Rohradapter", "text": "Übergang zwischen zwei Durchmessern", "params": P(("D1", 40, "Innen-Ø unten"), ("D2", 28, "Innen-Ø oben"), ("W", 2.4, "Wandstärke"), ("A", 25, "Länge der Stutzen"), ("K", 20, "Länge des Übergangs")),
 "schritte": [S("a1", "skizze", "Adapter", op="neu", art="drehen", winkel="360", formen=[{"typ": "vieleck", "punkte": [["D1/2", "0", "0"], ["D1/2 + W", "0", "0"], ["D1/2 + W", "A", "4"], ["D2/2 + W", "A + K", "4"], ["D2/2 + W", "2*A + K", "0"], ["D2/2", "2*A + K", "0"], ["D2/2", "A + K", "4"], ["D1/2", "A", "4"]]}])]})
V.append({"name": "Drehknauf", "text": "Griffmulden und Mutternfalle", "params": P(("D", 40, "Durchmesser"), ("H", 16, "Höhe"), ("N", 8, "Griffmulden"), ("Schraube", 5.5, "Durchgangsloch"), ("SW", 8.2, "Schlüsselweite Mutter"), ("M", 5, "Mutterntiefe")),
 "schritte": [S("a1", "zylinder", "Knauf", d="D", h="H", op="neu"), S("a2", "fase", "Kante oben", ziel="a1", wahl="oben", r="1.5"), S("a3", "fase", "Kante unten", ziel="a1", wahl="unten", r="0.4"),
  S("a4", "zylinder", "Griffmulde", d="D/4", h="H + 2", op="minus", ziel="a1", x="D/2 + D/20", z="-1"), S("a5", "kreismuster", "Mulden rundum", quelle="a4", n="N", achse="z", w="360"),
  S("a6", "loch", "Schraube mit Mutter", ziel="a1", art="mutter", d="Schraube", dk="SW", tk="M", tiefe="0", z="H")]})
V.append({"name": "Schraube und Mutter", "text": "Druckbares Gewinde mit Spiel", "params": P(("D", 20, "Gewinde-Ø"), ("St", 2.5, "Steigung"), ("L", 30, "Länge"), ("SW", 30, "Schlüsselweite"), ("Spiel", 0.25, "Spiel je Seite")),
 "schritte": [S("a1", "prisma", "Schraube", n="6", sw="SW", h="8", op="neu"), S("a2", "gewinde", "Gewinde außen", d="D", s="St", l="L", op="plus", ziel="a1", z="8 - 0.5"),
  S("a3", "prisma", "Mutter", n="6", sw="SW", h="12", op="neu", x="SW + 12"), S("a4", "gewinde", "Gewinde innen", d="D", s="St", l="12", innen=True, spiel="Spiel", op="minus", ziel="a3", x="SW + 12")]})
json.dump(V, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "vorlagen.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
