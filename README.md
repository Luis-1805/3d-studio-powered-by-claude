# 3D Studio Powered by Claude

Eine Windows-App, mit der du 3D-Druck-Teile entwirfst, bearbeitest und verwaltest. Du beschreibst im Chat, was du brauchst, Claude baut das Modell, und du siehst es sofort in 3D.

![Werkstatt mit einer Dose, ihren Maßen und dem Claude-Chat](docs/werkstatt.png)

> Inoffizielles Projekt. Es stammt nicht von Anthropic, Bambu Lab oder MakerWorld und wird von ihnen nicht unterstützt.

## Installieren

1. Setup-Datei unter **Releases** herunterladen und öffnen.
2. Windows warnt eventuell vor einem unbekannten Herausgeber, weil die Datei nicht signiert ist. Vergleiche dann die SHA-256-Prüfsumme mit der im Release: `Get-FileHash <Datei>`.
3. „Installieren“ wählen. Es braucht keine Adminrechte und etwa 500 MB Platz.

Entfernen geht über Windows-Einstellungen → Apps. Deine Projekte bleiben dabei erhalten.

| Wofür | Was du brauchst |
|---|---|
| App | Windows 10 oder 11 (64 Bit), Internet beim ersten Start |
| Chat mit Claude | [Claude Code](https://code.claude.com/docs/en/setup), dort selbst angemeldet |
| Versionen | [Git](https://git-scm.com) |
| Druckzeit und Drucken | [Bambu Studio](https://bambulab.com/download/studio) |

## Was die App kann

- Teile mit Claude oder von Hand bauen, mit benannten Maßen, die du jederzeit ändern kannst
- Messen, schneiden, Überhänge zeigen, Druckbarkeit prüfen
- 3MF für Bambu Studio, STL und STEP ausgeben
- Jede Fassung automatisch sichern und wiederherstellen
- Modelle von MakerWorld: Die Webseite läuft direkt in der App oder in deinem Browser. Was du dort herunterlädst, wird automatisch ein Projekt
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
