# 3D Studio Powered by Claude

Eine Windows-App in Rust, mit der du 3D-Druck-Teile entwirfst, bearbeitest und verwaltest. Du beschreibst im Chat, was du brauchst, Claude baut das Modell, und du siehst es sofort in 3D.

![Werkstatt mit einer Rohrhalterung, ihren Maßen und dem Claude-Chat](docs/werkstatt.png)

![Vorschau: Rohrhalter an der Wand mit Rohr und Schrauben, die nicht mitgedruckt werden](docs/vorschau.png)

> Inoffizielles Projekt. Es stammt nicht von Anthropic, Bambu Lab oder MakerWorld und wird von ihnen nicht unterstützt.

## Installieren

1. Unter **Releases** die Datei `3D-Studio-…-Setup.exe` herunterladen und öffnen. Sie ist nur wenige MB groß.
2. Windows warnt eventuell vor einem unbekannten Herausgeber, weil die Datei nicht signiert ist. Vergleiche dann die SHA-256-Prüfsumme mit der im Release: `Get-FileHash <Datei>`.
3. „Installieren“ wählen. Der Installer lädt dann alles Weitere (etwa 200 MB) aus diesem Repo. Es braucht keine Adminrechte und etwa 800 MB Platz.

Die Dateien `paket-….xz` im Release holt sich der Installer selbst. Von Hand brauchst du sie nur für einen PC ohne Internet: Leg sie dort neben die Setup-Datei.

Neue Versionen meldet die App selbst. Unter Einstellungen → Updates kannst du sie auch automatisch installieren lassen.

Entfernen geht über Windows-Einstellungen → Apps. Deine Projekte bleiben dabei erhalten.

| Wofür | Was du brauchst |
|---|---|
| App | Windows 10 oder 11 (64 Bit) |
| Chat mit Claude | [Claude Code](https://code.claude.com/docs/en/setup), dort selbst angemeldet |
| Druckzeit und Drucken | [Bambu Studio](https://bambulab.com/download/studio) |

## Was die App kann

- Teile mit Claude oder von Hand bauen, mit benannten Maßen, die du jederzeit ändern kannst
- Bilder, PDFs, Textdateien und Modelle mit Strg+V in den Chat einfügen
- Vorschauen von Claude ansehen: das Teil zusammengebaut und eingebaut, auf Wunsch mit Gerät, Wand oder Kabeln, die nicht mitgedruckt werden
- Messen, schneiden, Überhänge zeigen, Druckbarkeit prüfen
- 3MF für Bambu Studio ausgeben, dazu STL, STEP, OBJ, GLB und Bilder
- Modelle auch ganz ohne Druck bauen und später mit einem Klick eine Druckversion anlegen
- Jede Fassung automatisch sichern und wiederherstellen
- Modelle von MakerWorld: Die Webseite läuft direkt in der App (mit eingebautem Chromium) oder in deinem Browser. Was du dort herunterlädst, wird automatisch ein Projekt
- Vorhandene STL-, 3MF- und STEP-Dateien ordnen und ansehen

Projekte liegen unter `Dokumente\3D Studio`. Skripte, die Claude schreibt, laufen mit deinen Rechten auf deinem PC. Die App fragt vorher, solange du das nicht abschaltest.

## MakerWorld und Claude

- Die App ruft bei MakerWorld nichts selbst ab. Sie zeigt nur die echte Webseite, und jeden Download startest du dort selbst. Danach übernimmt sie die fertige Datei. Es gelten die [Nutzungsbedingungen von MakerWorld](https://makerworld.com/en/user-agreement) und die Lizenz des jeweiligen Modells.
- Claude kann MakerWorld aus der App heraus nicht aufrufen.
- Die App bietet keine Anmeldung bei Claude an. Sie startet das unveränderte Claude Code auf deinem PC, in dem du selbst angemeldet bist. Ist `ANTHROPIC_API_KEY` gesetzt, rechnet Claude Code darüber ab.

## Selbst bauen

Technik und Aufbau stehen in [LIESMICH.md](LIESMICH.md). `python app/bauen.py --installer` baut App und Installer.

## Lizenz

[PolyForm Noncommercial 1.0.0](LICENSE): Nutzen, Ändern und Weitergeben sind für nichtkommerzielle Zwecke erlaubt. Mitgelieferte Software anderer Urheber: [DRITTANBIETER.md](DRITTANBIETER.md).
