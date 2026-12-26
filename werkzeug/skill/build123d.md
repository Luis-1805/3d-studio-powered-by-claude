# build123d 0.15: geprüfte Muster (alle Blöcke laufen, `python test_referenz.py`)

Voraussetzung je Block: `from modell import *`. Stil: Algebra-Modus (`+ - &`), kein `with BuildPart()`.

## Setzen und Drehen
```python
a = Box(20, 10, 5)                       # MITTIG um den Ursprung (auch in z!)
b = box(0, 0, 0, 20, 10, 5)              # Ecke zu Ecke, wie in cad.py
c = Box(20, 10, 5, align=UNTEN)          # x/y mittig, steht auf z = 0
d = Pos(5, 0, 2) * Rot(0, 90, 0) * Cylinder(2, 30)   # liest sich von rechts: erst drehen, dann verschieben
assert abs(b.bounding_box().min.Z) < 1e-6 and abs(a.bounding_box().min.Z + 2.5) < 1e-6
```

## Skizze auf Ebene, dann ziehen
`Plane.XY` zieht nach +z, `Plane.XZ` nach **-y**, `Plane.YZ` nach +x. `both=True` = in beide Richtungen je `amount`.
```python
profil = Polygon((0, 0), (40, 0), (40, 4), (4, 4), (4, 30), (0, 30))      # bleibt an seinen Koordinaten, nicht mittig
winkel = extrude(Plane.XZ * profil, 20)
assert abs(winkel.bounding_box().min.Y + 20) < 1e-6
platte = extrude(RectangleRounded(60, 40, 6) - Pos(15, 0) * Circle(4) - SlotOverall(20, 5, rotation=90), 3)
verjuengt = extrude(Rectangle(30, 30), 20, taper=5)                       # Seiten 5° nach innen
linie = Polyline((0, 0), (30, 0), (30, 20)) + RadiusArc((30, 20), (0, 0), 40)   # gemischte Kontur, geschlossen
flaeche = make_face(linie)
```
Auf einer vorhandenen Fläche: `Plane(teil.faces().sort_by(Axis.Z)[-1])` ist die Ebene dieser Fläche (Ursprung = Flächenmitte).

## Muster
```python
t = box(-30, -20, 0, 30, 20, 4)
t -= [o * Cylinder(2.25, 20) for o in GridLocations(44, 24, 2, 2)]        # Abstände, Anzahlen
t -= [o * Cylinder(1.5, 20) for o in PolarLocations(9, 6)]                # Radius, Anzahl
waben = Sketch() + [o * RegularPolygon(3, 6) for o in HexLocations(3.6, 5, 4)]   # HexLocations-Radius = Wabe + Steg
sieb = t - extrude(waben, 10, both=True)
assert len(bohrungen(t)) == 10 and len(sieb.solids()) == 1
```

## Kanten und Flächen auswählen
```python
t = box(0, 0, 0, 40, 30, 20)
t = rund(t, t.edges().filter_by(Axis.Z), 5)                    # senkrechte Kanten (zuerst!)
t = fase(t, t.edges().group_by(Axis.Z)[0], 0.4)                # Umriss unten (gegen Elefantenfuß)
t = rund(t, t.edges().group_by(Axis.Z)[-1], 1.5)               # Umriss oben
oben, unten = t.faces().sort_by(Axis.Z)[-1], t.faces().sort_by(Axis.Z)[0]
vorne = t.faces().sort_by(Axis.Y)[0]
kreise = t.edges().filter_by(GeomType.CIRCLE)
band = t.edges().filter_by_position(Axis.Z, 5, 15)             # Mittelpunkt der Kante zwischen z = 5 und 15
eine = t.edges().sort_by_distance((40, 0, 10))[0]              # nächste Kante zu einem Punkt
```
Innenkante zwischen zwei gerade verbundenen Körpern runden (versteift Winkel und Rippen):
```python
a, b = box(0, 0, 0, 40, 4, 30), box(0, -30, 0, 40, 4, 4)
t = a + b
neu = [k for k in t.edges().filter_by(Axis.X) if abs(k.center().Y) < 0.01 and abs(k.center().Z - 4) < 0.01]
t = rund(t, neu, 6)
assert len(t.solids()) == 1
```

## Hohlkörper, Dose, Deckel
```python
B, L, H, W, R, SPIEL = 60, 40, 25, 2, 6, 0.2
dose = extrude(RectangleRounded(B, L, R), H)
dose = offset(dose, amount=-W, openings=dose.faces().sort_by(Axis.Z)[-1])      # oben offen, Wand W, Außenmaß bleibt
deckel = extrude(RectangleRounded(B, L, R), 2) + Pos(0, 0, -4) * (
    extrude(RectangleRounded(B - 2 * W - 2 * SPIEL, L - 2 * W - 2 * SPIEL, R - W - SPIEL), 4)
    - extrude(RectangleRounded(B - 4 * W - 2 * SPIEL, L - 4 * W - 2 * SPIEL, R - 2 * W - SPIEL), 4))
sitz = Pos(0, 0, H) * deckel
assert schnitt(mf(dose), mf(sitz)) < 0.01                                     # keine Kollision
assert 0.15 < spalt(dose, Pos(0, 0, 0.5) * sitz) < 0.25                        # angehoben: nur noch das Seitenspiel
```

## Drehteil, Loft, Sweep
```python
knauf = revolve(Plane.XZ * Polygon((0, 0), (15, 0), (12, 8), (6, 12), (0, 12)), Axis.Z)      # Profil bei x >= 0
trichter = loft([Circle(20), Pos(0, 0, 30) * Circle(6)])
uebergang = loft([RectangleRounded(40, 30, 5), Pos(0, 0, 25) * Circle(10)])                  # eckig auf rund
pfad = FilletPolyline((0, 0, 0), (0, 0, 40), (30, 0, 40), radius=10)
rohr = sweep(Circle(5) - Circle(3.5), path=pfad)                                             # Profil liegt am Pfadanfang, quer dazu
haken = sweep(Rectangle(8, 5), path=pfad)
feder = sweep(Plane(origin=(12, 0, 0), z_dir=(0, 1, 0)) * Circle(1), path=Helix(5, 20, 12), is_frenet=True)
assert all(k.is_valid and k.volume > 0 for k in (knauf, trichter, uebergang, rohr, haken, feder))
```

## Schrift
```python
platte = box(-30, -10, 0, 30, 10, 3)
graviert = platte - Pos(0, 0, 2.4) * extrude(Text("Größe 4", 9, font="Arial", font_style=FontStyle.BOLD), 1)
erhaben = platte + Pos(0, 0, 3) * extrude(Text("M4", 9, font_style=FontStyle.BOLD), 0.6)
seite = platte - Plane.XZ.offset(9.6) * extrude(Text("X", 2), 1)              # auf der Vorderseite (y = -10), 0,4 tief
assert graviert.volume < platte.volume < erhaben.volume and seite.volume < platte.volume
```

## Spiegeln, Teilen, Import
```python
h = box(0, 0, 0, 30, 20, 5) + zyl(4, 15, 0, 25, 10)
ganz = h + mirror(h, about=Plane.YZ)
links = split(ganz, bisect_by=Plane.YZ, keep=Keep.BOTTOM)                      # TOP = in Richtung der Normalen
export_step(ganz, "teil.step"); fremd = import_step("teil.step")               # STEP bleibt voll bearbeitbar
geaendert = fremd - zyl(3, 30, -1, 0, 10)
assert abs(ganz.volume - 2 * h.volume) < 1 and geaendert.volume < fremd.volume
```
Eine STL ist ein Netz: nicht mit build123d verändern, sondern als Manifold laden (trimesh) und mit `cad.py` schneiden.

## Gewinde (Netz, nicht in der STEP)
```python
SP = 0.25
bolzen = gewinde(20, 2.5, 12) + mf(Pos(0, 0, -5) * extrude(RegularPolygon(14, 6), 5))
mutter = mf(extrude(RegularPolygon(16, 6), 10)) - gewinde(20 + 2 * SP, 2.5, 15, tiefe=0.75, fasen=False).translate([0, 0, -2.5])
assert schnitt(bolzen, mutter) < 0.01 and ueberhang(mutter) < 5
```
Unter ~M8 nicht drucken, sondern Einpressmutter, Mutternfalle oder selbstschneidende Schraube vorsehen.

## Normteile (mm, Nennmaß ohne Spiel)
| | Durchgang | Mutter SW | Mutterhöhe | Zylinderkopf Ø / Höhe | Senkkopf Ø (90°) |
|---|---|---|---|---|---|
| M3 | 3.4 | 5.5 | 2.4 | 5.5 / 3 | 6.7 |
| M4 | 4.5 | 7 | 3.2 | 7 / 4 | 9 |
| M5 | 5.5 | 8 | 4.7 | 8.5 / 5 | 11.2 |
| M6 | 6.6 | 10 | 5.2 | 10 / 6 | 13.4 |

Mutternfalle: `RegularPolygon((SW + 0.2) / 2, 6, major_radius=False)` (Radius = halbe Schlüsselweite). Schrauben- und Muttermaße am echten Teil nachmessen lassen.

## Wenn es klemmt
- **Verrundung scheitert:** Reihenfolge ändern (große Radien zuerst, senkrechte Kanten vor Umrissen), Kanten einzeln, Radius < halbe Wand. In 2D runden (`RectangleRounded`, `FilletPolyline`) ist immer sicherer als in 3D.
- **2 Körper statt 1:** Teile berühren sich nur. 0,01–1 mm überlappen lassen.
- **Schnitt lässt Haut stehen:** Schneidkörper über die Fläche hinausragen lassen.
- **Hohlkörper scheitert:** erst hohl machen, dann kleine Verrundungen und Löcher.
- `ValueError … Netz nicht geschlossen`: letzter Schritt ist schuld, `teil.is_valid` nach jedem Schritt prüfen.
