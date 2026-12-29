"""Studio-Werkzeuge für Claude (MCP über stdin/stdout). Alle Aufrufe gehen über eine Windows-Pipe an die laufende App.
Im Studio-Chat ist das Projekt fest vorgegeben (--projekt). Ohne --projekt nutzbar aus jeder Claude-Sitzung; startet das Studio bei Bedarf."""
import argparse, glob, json, os, subprocess, sys, time
from multiprocessing.connection import Client
A = argparse.ArgumentParser(); A.add_argument("--daten", default=os.path.join(os.path.expanduser("~"), "Documents", "3D Studio")); A.add_argument("--projekt"); A.add_argument("--code", action="store_true"); A.add_argument("--ablage", action="store_true"); A = A.parse_args(); HIER = os.path.dirname(os.path.abspath(__file__))
sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8", newline="\n")

LEITUNG = os.path.join(A.daten, "_cache", "leitung.json"); VERB = []
def verbinde():
    d = json.load(open(LEITUNG, encoding="utf-8")); return Client(d["pipe"], authkey=d["schluessel"].encode())
def ruf(was, **d):
    for v in range(60):
        try:
            if not VERB: VERB.append(verbinde())
            VERB[0].send_bytes(json.dumps([was, d]).encode()); j = json.loads(VERB[0].recv_bytes()); break
        except (OSError, EOFError, ValueError):
            VERB.clear()
            if A.projekt or v == 59: raise ValueError("3D Studio läuft nicht")
            if v == 0 and (e := next((x for x in glob.glob(os.path.join(HIER, "*.exe")) if "Entfernen" not in x), None)): subprocess.Popen([e, "--daten", A.daten], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000008)
            time.sleep(.5)
    if "gut" not in j: raise ValueError(j.get("fehler", "Unbekannter Fehler"))
    return j["gut"]

S = lambda b, **x: {"type": "string", "description": b, **x}
PRO = {} if A.projekt and not A.ablage else {"projekt": S("Name des Projekts")}
def werkzeug(name, text, felder=None, pflicht=(), projekt=True):
    p = {**(PRO if projekt else {}), **(felder or {})}
    return {"name": name, "description": text, "inputSchema": {"type": "object", "properties": p, "required": [*(PRO if projekt else {}), *pflicht], "additionalProperties": False}}
W = [
 werkzeug("projekt_lesen", "Liest Parameter, Schritte, Fehler und gemessene Körper des Projekts."),
 werkzeug("projekt_aendern", "Ändert Parameter und Schritte in einem Zug, rechnet das Modell und sichert bei Erfolg automatisch eine Version. Entstehen dabei Fehler, wird nichts gespeichert.", {
    "notiz": S("Kurze Beschreibung in der Sprache des Nutzers für den Versionsverlauf, z. B. „Wand auf 3 mm verstärkt“"),
    "params": {"type": "array", "description": "Parameter anlegen oder ändern; loeschen: true entfernt", "items": {"type": "object", "properties": {"name": S("Name"), "wert": S("Zahl oder Formel"), "notiz": S("Bedeutung"), "loeschen": {"type": "boolean"}}, "required": ["name"]}},
    "schritte": {"type": "array", "description": "Befehle der Reihe nach", "items": {"type": "object", "properties": {
        "tu": S("Befehl", enum=["hinzufuegen", "aendern", "loeschen", "verschieben"]), "id": S("Schritt-id (bei hinzufuegen: neue, sprechende id)"), "typ": S("Schritt-Typ, nur bei hinzufuegen"), "name": S("Anzeigename"),
        "p": {"type": "object", "description": "Felder; bei aendern nur die geänderten"}, "aktiv": {"type": "boolean"}, "vor": S("bei hinzufuegen/verschieben: vor diesen Schritt setzen; leer = ans Ende")}, "required": ["tu", "id"]}},
    "filamente": {"type": "array", "description": "Vollständige Filamentliste des Projekts, der Reihe nach Nummer 1, 2, …", "items": {"type": "object", "properties": {"profil": S("Name aus filamente_lesen, z. B. „Bambu PLA Matte“"), "farbe": S("#RRGGBB")}, "required": ["profil", "farbe"]}},
    "filament": {"type": "object", "description": "Körper-id → Filamentnummer; ohne Angabe gilt 1"},
    "farben": {"type": "object", "description": "Kurzform: Körper-id → #RRGGBB, gleiche Sorte wie bisher"}}, ["notiz"]),
 werkzeug("ansehen", "Bild des Modells: fünf Ansichten und ein Schnitt.", {"schnittachse": S("Achse quer zum Schnitt", enum=["x", "y", "z"]), "schnitt_bei": {"type": "number", "description": "Lage des Schnitts in mm; ohne Angabe Mitte"}, "koerper": {"type": "array", "items": {"type": "string"}, "description": "nur diese Körper-ids"}}),
 werkzeug("geometrie", "Listet Kanten und Flächen eines Körpers mit Mittelpunkten, um sie in rundung, fase, aushoehlen, ziehen oder auflegen zu wählen.", {"koerper": S("Körper-id; leer = letzter")}),
 werkzeug("pruefen", "Druckprüfung: Wandstärke, Überhang, beste Drucklage, Löcher, Kollisionen und Spiel zwischen Körpern."),
 werkzeug("exportieren", "Erstellt STL und die 3MF für Bambu Studio (für den gewählten Drucker, mit den Filamenten des Projekts) im Exportordner des Projekts und slict zur Probe. Liefert je Platte Name, Druckzeit und Verbrauch je Filament.", {"lage": S("auto = beste Drucklage, gebaut = wie modelliert", enum=["auto", "gebaut"]), "testdruck": {"type": "boolean", "description": "in der Projektakte als Testdruck führen"}, "titel": S("Titel in der Akte"), "zusammen": {"type": "boolean", "description": "Körper als ein mehrfarbiges Teil lassen"}}),
 werkzeug("versionen", "Listet die gesicherten Versionen des Projekts, neueste zuerst."),
 werkzeug("version_laden", "Stellt einen früheren Stand wieder her (als neue Version, nichts geht verloren).", {"version": S("id aus versionen")}, ["version"]),
 werkzeug("bibliothek_suchen", "Sucht in den Modelldateien (STL, 3MF, STEP) des Nutzers nach Namen.", {"text": S("Suchwörter")}, ["text"], projekt=False),
 werkzeug("datei_importieren", "Kopiert eine Modelldatei aus der Bibliothek ins Projekt und fügt sie als Körper ein.", {"pfad": S("Pfad aus bibliothek_suchen")}, ["pfad"]),
]
ARTEN = ["testdruck", "druckdatei", "modell", "referenz", "foto", "dokument", "notiz"]; STATUS = ["idee", "arbeit", "test", "fertig", "archiv"]; L = lambda b: {"type": "array", "items": {"type": "string"}, "description": b}
AKTE = [
 werkzeug("akte_lesen", "Projektakte: Beschreibung, Kategorie, Status, Testdrucke mit Ergebnis, Druckdateien, Fotos, Notizen, zugeordnete Dateien und benannte Versionen."),
 werkzeug("akte_eintragen", "Legt einen Eintrag in der Projektakte an, ändert ihn (mit eintrag) oder trägt ihn aus. Die Datei selbst bleibt immer erhalten.", {"eintrag": S("id eines vorhandenen Eintrags, um ihn zu ändern"), "art": S("Art", enum=ARTEN), "titel": S("Kurzer Titel"), "datei": S("Pfad im Projekt oder aus der Bibliothek"), "version": S("z. B. 1.3; leer = aktuelle"), "ergebnis": S("nur bei Testdrucken und nur nach Aussage des Nutzers", enum=["offen", "gut", "teils", "schlecht", "entfaellt"]), "notiz": S("Erkenntnisse, Einstellungen, Maße"), "datum": S("JJJJ-MM-TT"), "loeschen": {"type": "boolean"}}),
 werkzeug("projekt_info", "Setzt Kategorie, Status und Beschreibung des Projekts.", {"kategorie": S("z. B. „Werkstatt / Skadis“"), "status": S("Status", enum=STATUS), "beschreibung": S("Zweck, wichtige Maße, offener Stand"), "zweck": S("druck = zum Drucken, modell = nur 3D-Modell ohne Druck; nur auf Wunsch des Nutzers ändern", enum=["druck", "modell"])}),
 werkzeug("version_reife", "Setzt die Reife einer Version. frei (freigegeben) nur, wenn der Nutzer das ausdrücklich sagt.", {"version": S("Nummer, z. B. 1.3"), "reife": S("Reife", enum=["entwurf", "test", "frei", "weg"])}, ["version", "reife"]),
 werkzeug("filamente_lesen", "Filamentsorten, die Bambu Studio für den Drucker kennt, und die Rollen des Nutzers. Mit Suche auch die Farben von Bambu Lab.", {"suche": S("z. B. „PLA Matte“")}, projekt=False),
 werkzeug("version_abschliessen", "Gibt dem fertigen Arbeitsschritt eine Versionsnummer und einen verständlichen Namen. Einmal am Ende jeder Änderung.", {"stufe": S("fix = kleine Korrektur, alles passt weiter; klein = Funktion, Form oder Maß geändert; gross = neuer Aufbau oder passt nicht mehr zu früheren Teilen", enum=["fix", "klein", "gross"]), "titel": S("Was ist anders, z. B. „Haken 2 mm breiter, Wand 3 mm“"), "beschreibung": S("Grund, Maße, was noch zu testen ist")}, ["titel", "stufe"])]
VT = {"type": "object", "properties": {"name": S("Was es ist, z. B. „Halter“ oder „Netzteil“"), "farbe": S("#RRGGBB"), "deckkraft": {"type": "number", "description": "1 = fest, 0.3 = durchsichtig; große Umgebung durchsichtig, damit das Teil zu sehen bleibt"}, "fremd": {"type": "boolean", "description": "true = Umgebung, wird nicht gedruckt (Gerät, Kabel, Schrauben, Wand)"},
    "pos": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": ["number", "string"]}, "description": "Verschiebung x, y, z in mm" + ("" if A.code else ", auch Formeln mit den Parametern")}, "drehung": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": ["number", "string"]}, "description": "Drehung um x, y, z in Grad"},
    **({} if A.code else {"koerper": L("Körper-ids des Modells; sie wachsen bei Änderungen mit")}), "datei": {"type": ["string", "array"], "items": {"type": "string"}, "description": "STL-, 3MF- oder STEP-Datei im Projekt oder aus der Bibliothek, auch mehrere"}, "teile": L("nur Teile der Datei, deren Name das enthält"),
    "schritte": {"type": "array", "description": "Einfache Form für die Umgebung, gebaut wie im Studio" + (": typ quader (b, t, h, r), zylinder (d, h), rohr (da, di, h), kugel (d), skizze …, stehen mittig auf z = 0, Lage x, y, z, Drehung rx, ry, rz, op neu/plus/minus mit ziel" if A.code else ", Formeln mit den Parametern des Projekts erlaubt"), "items": {"type": "object", "properties": {"id": S("id"), "typ": S("Schritt-Typ"), "name": S("Name"), "p": {"type": "object"}}, "required": ["id", "typ"]}}}, "required": ["name"]}
VOR = [
 werkzeug("vorschau_zeigen", "Legt eine Vorschau an oder ändert sie und zeigt sie dem Nutzer im Reiter „Vorschauen“: das fertige Teil zusammengebaut, auch mit Gegenstücken und Umgebung, die nicht gedruckt werden. Ohne teile wird eine vorhandene nur gezeigt. Liefert ein Bild und die Lage aller Teile zum Prüfen.", {"name": S("Kurzer Name, z. B. „Eingebaut“"), "vorschau": S("id einer vorhandenen Vorschau, um sie zu ändern"), "text": S("Ein Satz: was zu sehen ist und was nur geschätzt ist"), "blick": S("Blickrichtung beim Öffnen", enum=["schraeg", "vorne", "hinten", "links", "rechts", "oben", "unten"]), "teile": {"type": "array", "items": VT, "description": "vollständige Liste; je Teil genau eines von " + ("datei oder schritte" if A.code else "koerper, datei oder schritte")}}),
 werkzeug("vorschauen_lesen", "Alle Vorschauen des Projekts mit ihrem Aufbau."),
 werkzeug("vorschau_loeschen", "Entfernt eine Vorschau aus der Liste.", {"vorschau": S("id oder Name")}, ["vorschau"])]
FREMD = [
 werkzeug("projekte_liste", "Alle anderen Projekte des Nutzers im Studio mit Art, Kategorie, Status und Beschreibung.", {"suche": S("Suchwörter; leer = alle")}, projekt=False),
 werkzeug("anderes_projekt_lesen", "Liest ein anderes Projekt, ohne es zu ändern. Ohne datei: Akte und Aufbau (Studio-Projekt: Parameter, Schritte, Körper; Skript-Projekt: Text- und Modelldateien). Mit datei: Inhalt eines Skripts oder Textes.", {"projekt": S("Name aus projekte_liste"), "datei": S("Pfad in jenem Projekt"), "ab": {"type": "integer", "description": "bei langen Dateien ab diesem Zeichen"}}, ["projekt"], projekt=False),
 werkzeug("anderes_projekt_ansehen", "Bild aus einem anderen Projekt: fünf Ansichten und ein Schnitt.", {"projekt": S("Name aus projekte_liste"), "datei": S("bei Skript-Projekten: Modelldatei"), "teile": {"type": "array", "items": {"type": "string"}, "description": "nur diese Körper-ids oder Teilenamen"}, "schnittachse": S("Achse", enum=["x", "y", "z"]), "schnitt_bei": {"type": "number"}}, ["projekt"], projekt=False),
 werkzeug("aus_projekt_uebernehmen", "Holt Teile aus einem anderen Projekt in dieses, als feste Form ohne Parameter: " + ("als Datei unter uebernommen/ (STEP oder STL)." if A.code else "als neue Körper.") + " Soll das Teil parametrisch bleiben, stattdessen das andere Projekt lesen und die nötigen Schritte oder Funktionen hier nachbauen.", {"projekt": S("Name aus projekte_liste"), "datei": S("bei Skript-Projekten: Modelldatei"), "teile": {"type": "array", "items": {"type": "string"}, "description": "Körper-ids oder Teilenamen; leer = alle"}}, ["projekt"], projekt=False)]
SORT = [
 werkzeug("ablage_lesen", "Alle Kategorien, Projekte und Modelldateien mit ihrer Zuordnung.", {"suche": S("Suchwörter"), "nur_offen": {"type": "boolean", "description": "nur Dateien ohne Kategorie"}}, projekt=False),
 werkzeug("ablage_ordnen", "Ordnet Dateien und Projekte Kategorien, Projekten, Arten und Status zu. Verschiebt nichts auf der Festplatte. Viele auf einmal möglich. Leerer Text entfernt eine Angabe.", {"zuordnungen": {"type": "array", "items": {"type": "object", "properties": {"dateien": L("Datei-ids"), "projekte": L("Projektnamen, deren Kategorie oder Status gesetzt wird"), "kategorie": S("Kategorie"), "projekt": S("Dateien diesem Projekt zuordnen"), "art": S("Art der Dateien", enum=[*ARTEN, ""]), "status": S("Status der Projekte", enum=STATUS), "notiz": S("Notiz zu den Dateien")}}}}, ["zuordnungen"], projekt=False),
 werkzeug("kategorien_setzen", "Legt die Kategorienliste fest (vollständige Liste) oder benennt Kategorien um.", {"liste": L("alle Kategorien"), "umbenennen": {"type": "object", "description": "alt → neu"}}, projekt=False)]
STUDIO = W
if A.code: W = [
 werkzeug("skript_starten", "Startet ein Python-Skript aus dem Projekt (ohne Shell) oder ausgabe.py aus dem Werkzeugkasten und liefert Ausgabe und neue Dateien.", {"skript": S("Pfad im Projekt, z. B. bauen.py, oder ausgabe.py"), "argumente": L("Argumente"), "ordner": S("Arbeitsordner im Projekt, Standard: oberster")}, ["skript"]),
 werkzeug("ansehen", "Bild einer STL-/3MF-Datei des Projekts: fünf Ansichten und ein Schnitt.", {"datei": S("Pfad im Projekt"), "teile": L("nur Teile, deren Name das enthält"), "schnittachse": S("Achse", enum=["x", "y", "z"]), "schnitt_bei": {"type": "number"}}, ["datei"]),
 werkzeug("pruefen", "Druckprüfung einer STL-/3MF-Datei: Wandstärke, Überhang, Abstände.", {"datei": S("Pfad im Projekt"), "teile": L("nur Teile, deren Name das enthält")}, ["datei"]),
 werkzeug("slicen", "Slict eine 3MF mit Bambu Studio. Liefert je Platte Name, Druckzeit, Verbrauch je Filament und Warnungen.", {"datei": S("Pfad im Projekt"), "platten": {"type": "integer", "description": "die ersten n Platten, Standard 1"}, "nur": {"type": "array", "items": {"type": "integer"}, "description": "nur diese Plattennummern"}}, ["datei"]),
 werkzeug("filamente_setzen", "Schreibt andere Filamente oder eine andere Zuordnung in eine Kopie der 3MF („… (Filamente).3mf“). Form und Vorlage bleiben gleich. Für dauerhafte Änderungen eines Generators besser dessen spec.json anpassen.", {"datei": S("Pfad im Projekt"), "filamente": {"type": "array", "description": "nur geänderte oder neue", "items": {"type": "object", "properties": {"nr": {"type": "integer"}, "profil": S("Name aus filamente_lesen"), "farbe": S("#RRGGBB")}, "required": ["nr"]}}, "teile": {"type": "object", "description": "Teil des Namens → Filamentnummer"}}, ["datei"]),
 werkzeug("zeigen", "Zeigt dem Nutzer eine Modelldatei des Projekts in der 3D-Ansicht.", {"datei": S("Pfad im Projekt")}, ["datei"]),
 werkzeug("leitfaden", "Geprüfte build123d-Muster und die Übersicht des Werkzeugkastens (modell.py, pruef.py, cad.py, ausgabe.py)."), *[w for w in W if w["name"] in ("versionen", "version_laden", "bibliothek_suchen")]]
if A.code:                                                                 # Bauschritte des Nutzers auf Teilen, die ein Skript gebaut hat
    B = {"bearbeitung": S("id aus bearbeitungen_lesen")}; aend = next(w for w in STUDIO if w["name"] == "projekt_aendern")["inputSchema"]["properties"]
    W += [werkzeug("bearbeitungen_lesen", "Bearbeitungen des Nutzers: Bauschritte, die er im Studio auf fertige Teile der Skripte gesetzt hat. Ohne bearbeitung die Liste, mit bearbeitung deren Parameter, Schritte, Fehler und Körper.", B),
     werkzeug("bearbeitung_anlegen", "Öffnet zu einer Modelldatei des Projekts die Bearbeitung des Nutzers oder legt sie an. Nur, wenn der Nutzer mit den Werkzeugen des Studios weiterarbeiten will; sonst das Skript ändern.", {"datei": S("Pfad im Projekt")}, ["datei"]),
     werkzeug("bearbeitung_aendern", "Ändert Parameter und Schritte einer Bearbeitung und rechnet sie. Entstehen dabei Fehler, wird nichts gespeichert. Aufbau der Schritte: anleitung.", {**B, **{k: aend[k] for k in ("notiz", "params", "schritte")}}, ["bearbeitung", "notiz"]),
     werkzeug("bearbeitung_ansehen", "Bild einer Bearbeitung: fünf Ansichten und ein Schnitt. Mit pruefen: true dazu Wandstärke, Überhang und Abstände.", {**B, "pruefen": {"type": "boolean"}, "schnittachse": S("Achse", enum=["x", "y", "z"]), "schnitt_bei": {"type": "number"}}, ["bearbeitung"]),
     werkzeug("bearbeitung_geometrie", "Kanten und Flächen eines Körpers der Bearbeitung mit Mittelpunkten, um sie in Schritten zu wählen.", {**B, "koerper": S("Körper-id; leer = letzter")}, ["bearbeitung"]),
     werkzeug("bearbeitung_exportieren", "Erstellt STL und 3MF aus einer Bearbeitung und slict zur Probe.", {**B, "titel": S("Name in der Projektakte"), "testdruck": {"type": "boolean"}}, ["bearbeitung"]),
     werkzeug("bearbeitung_loeschen", "Entfernt eine Bearbeitung, nachdem ihre Schritte ins Skript übernommen und geprüft sind oder der Nutzer es verlangt.", B, ["bearbeitung"]),
     werkzeug("anleitung", "Bauanleitung: alle Schritt-Typen und Felder für bearbeitung_aendern. Vor der ersten Änderung lesen.")]
W = SORT + AKTE[:3] + [w for w in W if w["name"] == "bibliothek_suchen"] if A.ablage else W + VOR + AKTE + (FREMD if A.projekt else [])
if A.ablage: W.append(werkzeug("projekt_anlegen", "Legt ein leeres Projekt an, dem Dateien zugeordnet werden können.", {"name": S("Name"), "kategorie": S("Kategorie"), "beschreibung": S("Beschreibung")}, ["name"], projekt=False))
elif not A.projekt: W += SORT; W += [werkzeug("projekte", "Listet alle Studio-Projekte.", projekt=False), werkzeug("projekt_anlegen", "Legt ein leeres Projekt an.", {"name": S("Name"), "zweck": S("druck = zum Drucken, modell = nur 3D-Modell ohne Druck", enum=["druck", "modell"])}, ["name"], projekt=False),
                        werkzeug("anleitung", "Bauanleitung: alle Schritt-Typen, Felder und Regeln. Vor der ersten Änderung lesen.", projekt=False)]

OPT = {"type": "object", "properties": {"titel": S("Kurze Antwort, 1 bis 5 Wörter"), "text": S("Was das bedeutet, mit Maß oder Folge"), **({} if A.ablage else {"bild": S("Bilddatei des Projekts" + (" oder Modelldatei, von der eine Ansicht entsteht" if A.code else ""))})}, "required": ["titel"]}
if A.projekt:                                                             # nur im Chat des Studios sichtbar
    W.append(werkzeug("frage_stellen", "Stellt dem Nutzer im Chat 1 bis 4 Fragen mit Antworten zum Anklicken. Eine eigene Antwort ist immer möglich, dafür keine Option anlegen. Danach die Antwort sofort beenden: Die Auswahl kommt als nächste Nachricht.", {"fragen": {"type": "array", "minItems": 1, "maxItems": 4, "items": {"type": "object", "properties": {"frage": S("Die Frage"), "mehrfach": {"type": "boolean", "description": "mehrere Antworten möglich"}, "optionen": {"type": "array", "minItems": 2, "maxItems": 6, "items": OPT, "description": "Empfehlung zuerst"}}, "required": ["frage", "optionen"]}}}, ["fragen"]))
    if not A.ablage: W.append(werkzeug("bild_schicken", "Schickt dem Nutzer ein Bild in den Chat: eine Bilddatei des Projekts (PNG, JPG, WebP, z. B. aus einem Skript) oder " + ("die Ansicht einer Modelldatei." if A.code else "ohne datei die Ansicht des jetzigen Modells."), {"datei": S("Pfad im Projekt"), "titel": S("Bildunterschrift: was zu sehen ist"), "schnittachse": S("bei Modellen: Achse quer zum Schnitt", enum=["x", "y", "z"]), "schnitt_bei": {"type": "number"}, **({"teile": L("nur Teile, deren Name das enthält")} if A.code else {"koerper": L("nur diese Körper-ids")})}, ["titel", *(["datei"] if A.code else [])]))

def tu(n, a):
    i = A.projekt or a.pop("projekt", None); t = lambda x: [{"type": "text", "text": x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)}]
    if n == "frage_stellen": ruf("ki_frage", id=i, fragen=a["fragen"]); return t("Die Fragen stehen im Chat. Beende jetzt deine Antwort, die Auswahl kommt als nächste Nachricht.")
    if n == "bild_schicken": ruf("ki_bild", id=i, achse=a.pop("schnittachse", "y"), bei=a.pop("schnitt_bei", None), **a); return t("Das Bild steht im Chat")
    if n == "vorschau_zeigen": r = ruf("ki_vorschau", id=i, **a); b = r.pop("png"); return [*t(r), {"type": "image", "data": b, "mimeType": "image/png"}]
    if n == "vorschauen_lesen": return t(ruf("ki_vorschauen", id=i))
    if n == "vorschau_loeschen": ruf("ki_vorschau_weg", id=i, **a); return t("Entfernt")
    if n == "projekte_liste": return t(ruf("ki_projekte", id=i, **a))
    if n == "anderes_projekt_ansehen": return [{"type": "image", "data": ruf("ki_fremd_ansehen", id=i, achse=a.pop("schnittachse", "y"), bei=a.pop("schnitt_bei", None), **a)["png"], "mimeType": "image/png"}]
    if n == "anderes_projekt_lesen": return t(ruf("ki_fremd_lesen", id=i, **a))
    if n == "aus_projekt_uebernehmen": return t(ruf("ki_uebernehmen", id=i, **a))
    if n == "akte_lesen": return t(ruf("ki_akte", id=i))
    if n == "akte_eintragen": return t(ruf("eintrag", id=i, **a))
    if n == "projekt_info": ruf("info", id=i, **a); return t("Gespeichert")
    if n == "version_abschliessen": return t(ruf("ki_abschluss", id=i, **a))
    if n == "ablage_lesen": r = ruf("ki_ablage", **a); return t(json.dumps({k: r[k] for k in ("kategorien", "projekte")}, ensure_ascii=False) + "\n" + "\n".join(r["dateien"]))
    if n == "ablage_ordnen": return t(ruf("ki_ordnen", **a))
    if n == "kategorien_setzen": ruf("kategorien", **a); return t("Gespeichert")
    if n == "skript_starten": return t(ruf("ki_skript", id=i, **a))
    if n == "slicen": return t(ruf("ki_slicen", id=i, **a))
    if n == "filamente_setzen": return t(ruf("ki_filamente_setzen", id=i, **a))
    if n == "filamente_lesen": return t(ruf("ki_filamente", id=i, **a))
    if n == "version_reife": return t(ruf("ki_reife", id=i, **a))
    if n == "zeigen": ruf("ki_zeigen", id=i, **a); return t("Wird angezeigt")
    if n == "leitfaden": sys.path.insert(0, HIER); from orte import WERKZEUG as W3; return t("\n\n".join(open(os.path.join(W3, *p), encoding="utf-8").read() for p in (("skill", "build123d.md"),)) + "\n\n# Köpfe der Werkzeuge\n" + "\n".join(f"## {f}\n" + open(os.path.join(W3, f), encoding="utf-8").read()[:1800] for f in ("modell.py", "pruef.py", "cad.py", "make3mf.py", "ausgabe.py")))
    if n == "ansehen" and A.code: return [{"type": "image", "data": ruf("ki_datei_ansehen", id=i, datei=a["datei"], teile=a.get("teile"), achse=a.get("schnittachse", "y"), bei=a.get("schnitt_bei"))["png"], "mimeType": "image/png"}]
    if n == "pruefen" and A.code: return t(ruf("ki_datei_pruefen", id=i, **a))
    if n.startswith("bearbeitung"):
        b = a.pop("bearbeitung", None); bild = lambda d: {"type": "image", "data": d["png"], "mimeType": "image/png"}
        if n == "bearbeitungen_lesen": return t(ruf("ki_lesen", id=i, auf=b) if b else ruf("ki_bearbeitungen", id=i))
        if n == "bearbeitung_anlegen": return t(ruf("ki_bearbeiten", id=i, datei=a["datei"]))
        if not b: raise ValueError("bearbeitung fehlt")
        if n == "bearbeitung_aendern": return t(ruf("ki_aendern", id=i, auf=b, **{k: a[k] for k in ("notiz", "params", "schritte") if k in a}))
        if n == "bearbeitung_ansehen": return [bild(ruf("ki_ansehen", id=i, auf=b, achse=a.get("schnittachse", "y"), bei=a.get("schnitt_bei"))), *(t(ruf("ki_pruefen", id=i, auf=b)) if a.get("pruefen") else [])]
        if n == "bearbeitung_geometrie": r = ruf("ki_geometrie", id=i, auf=b, koerper=a.get("koerper")); return t("\n".join(r["zeilen"]))
        if n == "bearbeitung_exportieren": return t(ruf("ki_export", id=i, auf=b, testdruck=a.get("testdruck"), titel=a.get("titel")))
        if n == "bearbeitung_loeschen": ruf("aufsatz_weg", id=i, auf=b, wer="Claude"); return t("Gelöscht. In den Versionen bleibt sie erhalten")
    if n == "projekt_lesen": return t(ruf("ki_lesen", id=i))
    if n == "projekt_aendern": return t(ruf("ki_aendern", id=i, **{k: a[k] for k in ("notiz", "params", "schritte", "farben", "filamente", "filament") if k in a}))
    if n == "ansehen": return [{"type": "image", "data": ruf("ki_ansehen", id=i, achse=a.get("schnittachse", "y"), bei=a.get("schnitt_bei"), koerper=a.get("koerper"))["png"], "mimeType": "image/png"}]
    if n == "geometrie": r = ruf("ki_geometrie", id=i, koerper=a.get("koerper")); return t("\n".join(r["zeilen"]) + (f"\n… {r['mehr']} weitere nicht gezeigt" if r["mehr"] else ""))
    if n == "pruefen": return t(ruf("ki_pruefen", id=i))
    if n == "exportieren": return t(ruf("ki_export", id=i, lage=a.get("lage", "auto"), testdruck=a.get("testdruck"), titel=a.get("titel"), zusammen=bool(a.get("zusammen"))))
    if n == "versionen": return t("\n".join(f"{v['id'][:10]}  {time.strftime('%d.%m.%Y %H:%M', time.localtime(v['zeit']))}  {v['wer']}: " + (f"[{v['marke']['nr']}] {v['marke']['titel']}" if "marke" in v else v['text']) for v in ruf("version", id=i, art="liste")["versionen"][:60]) or "Noch keine Versionen")
    if n == "version_laden": return t(ruf("version", id=i, art="laden", version=a["version"]) if A.code else ruf("ki_version", id=i, version=a["version"]))
    if n == "bibliothek_suchen":
        w = a["text"].lower().split(); d = [x for x in ruf("bibliothek")["dateien"] if not x.get("kopie") and all(q in (x["name"] + " " + x["ordner"]).lower() for q in w)]; return t([{"pfad": x["pfad"], "kB": x["gr"] // 1000} for x in d[:25]])
    if n == "datei_importieren": return t(ruf("ki_import", id=i, pfad=a["pfad"]))
    if n == "projekte": return t([p["id"] for p in ruf("bibliothek")["projekte"]])
    if n == "projekt_anlegen": return t("Angelegt: " + ruf("neu", **a)["id"])
    if n == "anleitung": sys.path.insert(0, HIER); import claude_chat; s = ruf("drucker")["satz"]; claude_chat.DRUCKER[0] = lambda *a: s; return t(claude_chat.anleitung())
    raise ValueError("Unbekanntes Werkzeug")

for zeile in sys.stdin:
    try: m = json.loads(zeile)
    except ValueError: continue
    if "id" not in m or "method" not in m: continue
    r = {"jsonrpc": "2.0", "id": m["id"]}; q = m.get("params") or {}
    if m["method"] == "initialize": r["result"] = {"protocolVersion": q.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "3d-studio", "version": "1.0"}}
    elif m["method"] == "ping": r["result"] = {}
    elif m["method"] == "tools/list": r["result"] = {"tools": W}
    elif m["method"] == "tools/call":
        try: r["result"] = {"content": tu(q["name"], dict(q.get("arguments") or {}))}
        except Exception as e: r["result"] = {"content": [{"type": "text", "text": str(e) or type(e).__name__}], "isError": True}
    else: r["error"] = {"code": -32601, "message": "Unbekannte Methode"}
    sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n"); sys.stdout.flush()
