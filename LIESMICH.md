# 3D Studio Powered by Claude: Technik

Start: Startmenü oder Doppelklick auf `3D Studio Powered by Claude.exe` (oder `3D Studio starten.cmd`). Das Studio läuft nur auf diesem PC, der Rechenkern beendet sich eine Minute nach dem Schließen des Fensters. Im Browser geht es weiterhin, solange der Kern läuft: http://127.0.0.1:8387/

- **App** (`app/`, Rust mit tao und wry, Anzeige über das in Windows enthaltene WebView2): eigenes Fenster, startet `server.py --begleiter` unsichtbar und bei einem Absturz neu, merkt sich Lage und Größe, öffnet fremde Links im Standardbrowser, läuft nur einmal je Port. `3D Studio Powered by Claude.exe` und `WebView2Loader.dll` müssen neben `server.py` liegen. Neu bauen nur nach Änderungen an `app/src/main.rs`: `python app/bauen.py`. Fensterlage und Anmeldedaten des Fensters: `%LOCALAPPDATA%/3D-Studio-PbC`.
- **Installer** (`app/installer/`, Rust): `python app/bauen.py --installer` schreibt `dist/3D-Studio-Powered-by-Claude-Setup.exe`. Installiert ohne Adminrechte nach `%LOCALAPPDATA%/Programs`, legt Startmenü und Eintrag unter „Installierte Apps“ an, entfernt nur selbst angelegte Dateien. Ohne Fragen: `/S`, anderer Ordner: `/D=<Ordner>`.
- **Testzugang:** `"3D Studio Powered by Claude.exe" --testzugang` oder Einstellungen → Testzugang. Dann steuert `python app/steuern.py …` die laufende App (Bilder samt 3D, Klicks, Tasten, JavaScript, Fehlermeldungen; Befehle stehen im Kopf der Datei). Der Zugang gilt nur auf diesem PC, ist normalerweise zu und steht sonst im Fenstertitel. Für Tests ohne echte Projekte: `--port 8399 --daten <Ordner>`.

- Projekte liegen in `Dokumente/3D Studio/<Name>/`: `projekt.json`, `.git` (Versionen), `chat.json`, `import/`, `export/`. Gelöschte Projekte landen dort in `_papierkorb`.
- Voraussetzungen: Python mit build123d, manifold3d, trimesh, pillow, numpy. Der Installer bringt ein eigenes Python damit mit (`python/`). Die CAD-Werkzeuge liegen in `werkzeug/`. three.js kommt beim ersten Start aus dem Internet (jsDelivr, Version 0.170.0). Fehlende Hilfspakete (scipy, matplotlib u. a.) liegen in `_pakete/` und werden nur genutzt, wenn Python sie nicht selbst findet.
- **Claude verbinden:** Der Nutzer meldet sich selbst in Claude Code an (Terminal, `claude`). Das Studio bietet keine Anmeldung an und sieht keine Zugangsdaten. Ein gesetzter `ANTHROPIC_API_KEY` wird genutzt und dann über die API abgerechnet.
- **Claude in Studio-Projekten:** sieht und ändert das Modell nur über die Werkzeuge in `mcp_studio.py`, ohne Zugriff auf Dateien oder Befehle. Eigenen Python-Code muss der Nutzer jedes Mal erlauben.
- **Skript-Projekte** (`"art": "code"` in `projekt.json`): Python-Generatoren in `quelle/`, etwa aus Claude Code übernommen. Claude liest und ändert dort Dateien und startet `.py`-Skripte des Projekts ohne Shell, nach Erlaubnis einmal oder dauerhaft für das Projekt (Häkchen in der Projektakte).
- **Projektakte** (`info.json`): Kategorie, Status, Beschreibung, Testdrucke mit Ergebnis, Druckdateien, Vorlagen, Fotos, Dokumente, Notizen. Anhänge liegen in `anhang/`.
- **Ablage** (`_ablage/ablage.json`): Kategorien und Zuordnung der Modelldateien. Rein im Studio, auf der Festplatte wird nichts verschoben. Claude kann ordnen, aber keine Dateien löschen. Die letzte Sortierung lässt sich zurücknehmen.
- **Claude-Modell und Limit:** Knopf im Eingabefeld (Modell mit Version, Denkaufwand), darunter Sitzungs- und Wochenlimit. Beides liefert das Claude-Programm selbst, ohne eine Nachricht zu verbrauchen.
- **Bilder und Auswahlfragen** im Chat: Werkzeuge `bild_schicken` und `frage_stellen` (`mcp_studio.py`), Bilder in `bilder/chat_*`.
- **MakerWorld** (`web/markt.js`, `app/src/main.rs`, `markt_wache` in `server.py`): Der Reiter zeigt in der App die echte Webseite, in einer zweiten WebView2-Ansicht mit eigenem Profil. Das Studio liest dort nichts aus und klickt nichts an. Lädt der Nutzer eine Datei herunter, wird sie ein Projekt, das sich den Link der Seite merkt. Der Testzugang reicht nicht in diese Ansicht. Test ohne MakerWorld: `--marktseite http://127.0.0.1:<Port>/`.
- **MakerWorld im Browser:** „Im Browser öffnen“ (oder das Studio ohne App) nutzt den Standardbrowser. Danach übernimmt das Studio eine Stunde lang neue Modelldateien aus dem Download-Ordner als Projekt. Es erkennt sie an dem Herkunftsvermerk, den der Browser unter Windows an die Datei hängt (`Zone.Identifier`). Fehlt darin die Adresse, etwa im privaten Modus, zählt die Datei ebenfalls. Das Original bleibt im Download-Ordner. Die Modellseite steht nicht im Vermerk, ihren Link kann der Nutzer im Projekt hinterlegen. Das Studio ruft bei MakerWorld nichts ab, und Claude darf die Seite nicht aufrufen (`GESPERRT` in `claude_chat.py`).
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
| `server.py` | Webserver, Bibliothek, Projekte, Export |
| `kern.py` | Rechnet Schritte in Körper um (eigener Prozess), nutzt `modell.py` und `pruef.py` |
| `claude_chat.py`, `anleitung.md` | Startet das Claude-Programm je Nachricht, Bauanleitung für Claude |
| `mcp_studio.py` | Studio-Werkzeuge für Claude (MCP) |
| `versionen.py` | Versionen mit Git |
| `akte.py` | Projektakte, benannte Versionen, Kategorien und Zuordnung |
| `anleitung_code.md`, `anleitung_ablage.md`, `anleitung_ordnung.md` | Anleitungen für Skript-Projekte, Bibliothek und Ordnung |
| `vorgaben.json` | Felder je Schritt, erzeugt mit `node tests/vorgaben_bauen.mjs` nach Änderungen an `web/schritte.js` |
| `bearbeite3mf.py` | Löscht und benennt Teile und Platten in Bambu-3MF-Dateien |
| `web/markt.js` | Reiter „MakerWorld“ |
| `web/grossbild.js` | Bilder groß ansehen |
| `web/messen.js` | Messen von Fläche zu Fläche |
| `netzdatei.py` | Liest STL und 3MF samt Druckplatten, Filamenten und aufgemalten Farben |
| `druckdaten.py` | Druckzeit und Verbrauch je Platte (Bambu Studio im Hintergrund, Ergebnis in `_cache/druck`), Filamentprofile |
| `web/druck.js` | Druckplatten, Filamente und Verbrauch in der Oberfläche |
| `mach3mf.py` | Ruft `make3mf.py` auf und korrigiert mehrfarbige 3MF |
| `web/` | Oberfläche |
| `tests/` | `python tests/test_kern.py`, `python tests/test_server.py` |
