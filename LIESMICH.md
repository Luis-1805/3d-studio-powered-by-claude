# 3D Studio Powered by Claude: Technik

Start: Startmenü oder Doppelklick auf `3D Studio Powered by Claude.exe`. Eine echte Windows-App ohne Webserver, ohne WebView2 und ohne Edge. Alles läuft nur auf diesem PC.

- **App** (`app/src`, Rust mit egui, 3D direkt über OpenGL): Oberfläche, 3D-Ansicht, Skizzen, Messen, Chat, Druckplatten. Startet `dienst.py` unsichtbar und spricht mit ihm über Ein- und Ausgabe (eine JSON-Zeile je Anfrage), ohne Netzwerk. Stürzt der Dienst ab, startet ihn die App neu. Läuft nur einmal je Projektordner. Fensterlage und Chromium-Profil: `%LOCALAPPDATA%/3D-Studio-PbC`.
- **Dienst** (`dienst.py`, Python): Projekte, Versionen, Export, Claude-Anbindung und der CAD-Kern mit build123d.
- **MakerWorld-Ansicht** (`app/markt`, Rust mit CEF): eigenes Programm `markt/markt.exe`, startet erst beim Öffnen des Reiters und endet mit der App. `markt.exe` ist `bootstrap.exe` aus dem CEF-Paket. Sie lädt `markt.dll` (unser Code) und schaltet die Sandbox von Chromium ein. Chromium 150 wird hier von Hand aktuell gehalten: `CEF` und `SHA1` in `app/bauen.py` ändern und neu bauen. Das sollte regelmäßig geschehen, weil Chromium laufend Sicherheitslücken schließt.
- **Bauen:** `python app/bauen.py` (Rust-Ziel `x86_64-pc-windows-gnu`, keine Microsoft-Werkzeuge nötig). Prüfungen: `cargo test` in `app/`, dazu `python tests/test_kern.py` und `python tests/test_dienst.py`.
- **Installer** (`app/installer/`, Rust): `python app/bauen.py --installer` schreibt `dist/3D-Studio-Powered-by-Claude-Setup.exe`. Eigenes Fenster (`fenster.rs`), bei fehlendem OpenGL einfache Dialoge. Installiert ohne Adminrechte nach `%LOCALAPPDATA%/Programs`, legt Startmenü und Eintrag unter „Installierte Apps“ an, entfernt nur selbst angelegte Dateien. Schalter: `/S` ohne Fenster, `/update` nur Fortschritt, `/start` danach öffnen, `/D=<Ordner>` anderer Ordner (zuletzt).
- **Updates** (`update.py`, `app/src/update.rs`): sucht kurz nach dem Start und alle zwölf Stunden nach dem neuesten Release dieses Repos. Unter Einstellungen → Updates wählst du: automatisch laden und beim Schließen installieren, nur Bescheid sagen (Standard) oder aus. Vor dem Installieren wird die SHA-256-Summe von GitHub geprüft. Ein Release braucht das Tag `v<Version>` und die Setup-Datei unter ihrem üblichen Namen. Test: `python tests/test_update.py`.
- **Vorschauen** (`vorschauen.json` im Projekt, `app/src/vorschau.rs`): Reiter neben „Modell“. Claude legt sie mit `vorschau_zeigen` an, aus Körpern des Projekts, Dateien und einfachen Umgebungskörpern. Sie wachsen mit, wenn sich das Modell ändert.
- **Testzugang:** `"3D Studio Powered by Claude.exe" --testzugang` oder Einstellungen → Testzugang. Dann steuert `python app/steuern.py …` die laufende App (Bilder samt 3D, Klicks, Tasten; Befehle stehen im Kopf der Datei). Der Zugang gilt nur auf diesem PC, ist normalerweise zu und steht sonst im Fenstertitel. In die MakerWorld-Ansicht reicht er nicht. Für Tests ohne echte Projekte: `--daten <Ordner>`.

- Projekte liegen in `Dokumente/3D Studio/<Name>/`: `projekt.json`, `.git` (Versionen), `chat.json`, `import/`, `export/`. Gelöschte Projekte landen dort in `_papierkorb`.
- Voraussetzungen: Python mit build123d, manifold3d, trimesh, pillow, numpy. Der Installer bringt ein eigenes Python damit mit (`python/`). Die CAD-Werkzeuge liegen in `werkzeug/`. Fehlende Hilfspakete (scipy, matplotlib u. a.) liegen in `_pakete/` und werden nur genutzt, wenn Python sie nicht selbst findet.
- **Claude verbinden:** Der Nutzer meldet sich selbst in Claude Code an (Terminal, `claude`). Das Studio bietet keine Anmeldung an und sieht keine Zugangsdaten. Ein gesetzter `ANTHROPIC_API_KEY` wird genutzt und dann über die API abgerechnet.
- **Claude in Studio-Projekten:** sieht und ändert das Modell nur über die Werkzeuge in `mcp_studio.py`, ohne Zugriff auf Dateien oder Befehle. Eigenen Python-Code muss der Nutzer jedes Mal erlauben.
- **Skript-Projekte** (`"art": "code"` in `projekt.json`): Python-Generatoren in `quelle/`, etwa aus Claude Code übernommen. Claude liest und ändert dort Dateien und startet `.py`-Skripte des Projekts ohne Shell, nach Erlaubnis einmal oder dauerhaft für das Projekt (Häkchen in der Projektakte).
- **Projektakte** (`info.json`): Kategorie, Status, Beschreibung, Testdrucke mit Ergebnis, Druckdateien, Vorlagen, Fotos, Dokumente, Notizen. Anhänge liegen in `anhang/`.
- **Ablage** (`_ablage/ablage.json`): Kategorien und Zuordnung der Modelldateien. Rein im Studio, auf der Festplatte wird nichts verschoben. Claude kann ordnen, aber keine Dateien löschen. Die letzte Sortierung lässt sich zurücknehmen.
- **Claude-Modell und Limit:** Knopf im Eingabefeld (Modell mit Version, Denkaufwand), darunter Sitzungs- und Wochenlimit. Beides liefert das Claude-Programm selbst, ohne eine Nachricht zu verbrauchen.
- **Bilder und Auswahlfragen** im Chat: Werkzeuge `bild_schicken` und `frage_stellen` (`mcp_studio.py`), Bilder in `bilder/chat_*`.
- **MakerWorld** (`app/src/markt.rs`, `app/markt`): Der Reiter zeigt die echte Webseite in Chromium mit eigenem Profil. Das Studio liest dort nichts aus und klickt nichts an. Lädt der Nutzer eine Datei herunter, wird sie ein Projekt, das sich den Link der Seite merkt. In der Ansicht bleiben nur MakerWorld, Bambu Lab und die Anmeldeseiten von Google, Apple und Facebook, alles andere öffnet der Standardbrowser. Test ohne MakerWorld: `--marktseite http://127.0.0.1:<Port>/`.
- **MakerWorld im Browser:** „Im Browser öffnen“ nutzt den Standardbrowser. Danach übernimmt das Studio eine Stunde lang neue Modelldateien aus dem Download-Ordner als Projekt. Es erkennt sie an dem Herkunftsvermerk, den der Browser unter Windows an die Datei hängt (`Zone.Identifier`). Fehlt darin die Adresse, etwa im privaten Modus, zählt die Datei ebenfalls. Das Original bleibt im Download-Ordner. Die Modellseite steht nicht im Vermerk, ihren Link kann der Nutzer im Projekt hinterlegen. Das Studio ruft bei MakerWorld nichts ab, und Claude darf die Seite nicht aufrufen (`GESPERRT` in `claude_chat.py`).
- **Druckplatten:** Das Bett ist immer das deines Druckers. Welcher das ist, wählst du unter Einstellungen → Drucker (alle Modelle und Düsen, die Bambu Studio kennt); danach richten sich auch Export und Filamentliste. Ist eine Datei für einen anderen Drucker eingestellt, steht das links dabei. 3MF-Dateien erscheinen wie in Bambu Studio auf ihren Platten, mit Namen. Klick auf eine Platte (oder Doppelklick in der Ansicht) zeigt sie allein. Studio-Projekte: „Druckzeit und Filament berechnen“, danach „Druckplatten ansehen“.
- **Düse je Projekt:** Projektakte → Düse oder im Exportdialog. Ohne eigene Wahl gilt die Düse aus den Einstellungen. Standard und High Flow werden unterschieden (High Flow gibt es nicht bei 0,2 mm und nicht bei A1, A1 mini, A2L; bei zwei Düsen gilt die Art für beide).
- **Andere Projekte:** Claude kann in jedem Projekt alle anderen lesen, ansehen und Teile daraus übernehmen. Übernommen wird eine Kopie, das andere Projekt bleibt unverändert.
- **Filamente:** Sorte und Farbe je Körper oder Teil, aus den Profilen und Farben von Bambu Studio. Eigene Rollen stehen in den Einstellungen. Änderungen an fertigen 3MF sammeln sich links unter „Noch nicht gespeichert“.
- **Versionen:** Git je Projekt. Claude schließt jede fertige Änderung mit Nummer und Name ab. 2.0 = neuer Aufbau, 1.3 = Änderung, 1.2.1 = Korrektur, 0.x = noch nie freigegeben. Dazu die Reife: Entwurf, Im Test, Freigegeben, Verworfen. Frühere Nummern (V93) heißen jetzt 0.93. Dazwischen gibt es automatische Zwischenstände: eigene Änderungen nach 45 Sekunden Ruhe sowie vor Claude, Export, Umbenennen und beim Beenden. In Skript-Projekten sind nur Skripte und Notizen versioniert, Druckdateien entstehen beim Bauen neu.
- **Löschen:** Einzelne Modelle eines Projekts über „…“, Rechtsklick oder Entf in der Liste links, Körper in Studio-Projekten über „…“ neben dem Namen. Dateien kommen in den Windows-Papierkorb, Projekte in `_papierkorb`. Bei Duplikaten wird der Inhalt direkt vor dem Löschen noch einmal verglichen.
- **3MF bearbeiten:** Teile und Druckplatten über „…“, Rechtsklick oder Entf umbenennen und löschen. Strg+Z nimmt zurück, Strg+S speichert: als eigene Datei „… (bearbeitet).3mf“ oder an Stelle der alten (die kommt in den Papierkorb). Heruntergeladene Originale bleiben immer unverändert.
- **Umbenennen und bearbeiten:** Modelle, Notizen und Bilder eines Projekts über „…“, einzelne Dateien und Kategorien in der Übersicht, Schritte und Körper in der Werkstatt.
- **Modelle, Testdrucke, Versionen:** Links stehen nur die aktuellen Druckdateien und offene oder neueste Testdrucke. Ältere Fassungen liegen bei ihrer Version unter „Versionen“ und lassen sich dort öffnen; über „…“ verschiebst du eine Datei von Hand. Auf der Festplatte wird nichts bewegt.
- **Internet:** Claude kann in Projekten suchen und Webseiten lesen (`anleitung_internet.md`), beim Einordnen der Bibliothek nicht.
- **Messen:** Punkt zu Punkt oder Fläche zu Fläche (Abstand, Winkel, Achsabstand und Durchmesser von Bohrungen).
- Tasten: Strg+Z/Y rückgängig/wiederholen, Strg+D duplizieren, Entf Schritt löschen, G schieben, R drehen, F alles zeigen, 1 bis 4 Ansichten, Umschalt+Klick mehrere wählen, Pfeiltasten im Zahlenfeld ±1 (Umschalt ±0,1, Strg ±10).

| Datei | Aufgabe |
|---|---|
| `app/src/` | Oberfläche und 3D-Ansicht: `werkstatt.rs` (Schritte, Maße), `ansicht.rs` und `zeichner.rs` (3D), `skizze.rs`, `messen.rs`, `druck.rs`, `chat.rs`, `akte.rs`, `bibliothek.rs`, `markt.rs`, `vorschau.rs`, `update.rs` |
| `dienst.py` | Bibliothek, Projekte, Export |
| `kern.py` | Rechnet Schritte in Körper um (eigener Prozess), nutzt `modell.py` und `pruef.py` |
| `claude_chat.py`, `anleitung.md` | Startet das Claude-Programm je Nachricht, Bauanleitung für Claude |
| `mcp_studio.py` | Studio-Werkzeuge für Claude (MCP) |
| `versionen.py` | Versionen mit Git |
| `akte.py` | Projektakte, benannte Versionen, Kategorien und Zuordnung |
| `anleitung_code.md`, `anleitung_ablage.md`, `anleitung_ordnung.md` | Anleitungen für Skript-Projekte, Bibliothek und Ordnung |
| `daten/schritte.json`, `daten/vorlagen.json` | Felder je Schritt und Startvorlagen |
| `vorgaben.json` | Felder je Schritt für Claude, erzeugt mit `python tests/vorgaben_bauen.py` nach Änderungen an `daten/schritte.json` |
| `bearbeite3mf.py` | Löscht und benennt Teile und Platten in Bambu-3MF-Dateien |
| `netzdatei.py` | Liest STL und 3MF samt Druckplatten, Filamenten und aufgemalten Farben |
| `druckdaten.py` | Druckzeit und Verbrauch je Platte (Bambu Studio im Hintergrund, Ergebnis in `_cache/druck`), Filamentprofile |
| `update.py` | Sucht, lädt und prüft neue Versionen |
| `mach3mf.py` | Ruft `make3mf.py` auf und korrigiert mehrfarbige 3MF |
| `tests/` | `python tests/test_kern.py`, `python tests/test_dienst.py`, `python tests/test_vorschau.py`, `python tests/test_update.py` |
