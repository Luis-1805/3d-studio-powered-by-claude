# 3D Studio Powered by Claude

**Describe a part in chat, get a 3D-printable model.** A native Windows app, written in Rust, for designing, editing and organizing parts for 3D printing together with Claude.

[![Latest release](https://img.shields.io/github/v/release/Luis-1805/3d-studio-powered-by-claude?label=release)](https://github.com/Luis-1805/3d-studio-powered-by-claude/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-blue)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-lightgrey)](LICENSE)

### [⬇ Download for Windows](https://github.com/Luis-1805/3d-studio-powered-by-claude/releases/latest/download/3D-Studio-Powered-by-Claude-Setup.exe)

![Preview of a pipe bracket mounted on a wall, with the pipe and screws shown for reference and the Claude chat on the right](docs/vorschau.png)

> [!NOTE]
> **The app speaks English and German.** You can switch at any time under Settings → Language.
> This is an unofficial project. It is not made, endorsed or supported by Anthropic, Bambu Lab or MakerWorld.

## How it works

1. **Describe** what you need, for example: *"A wall bracket for a 40 mm pipe, held by two screws."* You can add photos, PDFs or existing models.
2. **Look at it** in 3D right away, on its own or in place next to the wall, pipe or device it has to fit.
3. **Adjust** it in chat, or change the named dimensions yourself.
4. **Export** it to Bambu Studio, or save it in another format.

![The same bracket in the workshop view, with its editable dimensions on the left](docs/werkstatt.png)

## Features

**Design**
- Build parts with Claude or by hand, with named dimensions you can change at any time
- Edit parts built by scripts with the same tools; your steps are applied again after every rebuild
- Change the dimensions of a script directly in the app
- Paste images, PDFs, text files and models into the chat with Ctrl+V
- See parts assembled and in place, including surroundings that are not printed
- Create pure 3D models and turn them into a print version later

**Check and print**
- Measure, cut through the model, highlight overhangs and check printability
- Print beds for every printer that Bambu Studio supports
- Export 3MF for Bambu Studio, plus STL, STEP, OBJ, GLB and images

**Stay organized**
- Every version is saved automatically and can be restored
- Sort and view your existing STL, 3MF and STEP files
- Browse MakerWorld inside the app; files you download there become projects automatically

## Requirements

| For | You need |
|---|---|
| The app | Windows 10 or 11 (64-bit), about 800 MB of disk space |
| Chatting with Claude | [Claude Code](https://code.claude.com/docs/en/setup), signed in with your own account |
| Print time estimates and printing | [Bambu Studio](https://bambulab.com/download/studio) |

## Installation

1. [Download the setup file](https://github.com/Luis-1805/3d-studio-powered-by-claude/releases/latest/download/3D-Studio-Powered-by-Claude-Setup.exe) (about 4 MB) and open it.
2. Click **Install**. The installer downloads the rest, about 200 MB, from this repository. You don't need administrator rights.

The app tells you when a new version is available. You can switch to automatic updates under **Settings → Updates**.

To uninstall, use Windows Settings → Apps. Your projects are kept.

<details>
<summary><b>Windows shows a warning</b></summary>

The setup file is not code-signed, so Windows may warn about an unknown publisher. Microsoft Defender flagged the setup file of version 2.3.0, most likely a false positive; that release has been withdrawn.

To check that your download is intact, compare its SHA-256 checksum with the one shown next to the file on the [release page](https://github.com/Luis-1805/3d-studio-powered-by-claude/releases/latest):

```powershell
Get-FileHash .\3D-Studio-Powered-by-Claude-Setup.exe
```

If the checksums differ, or your antivirus blocks the file, don't run it. Please [open an issue](https://github.com/Luis-1805/3d-studio-powered-by-claude/issues) instead.
</details>

<details>
<summary><b>Installing on a PC without internet access</b></summary>

Download the setup file and all `paket-….xz` files from the same [release](https://github.com/Luis-1805/3d-studio-powered-by-claude/releases/latest), put them in one folder and run the setup there. Otherwise you never need the `paket` files; the installer fetches them itself.
</details>

## Good to know

- **Your files stay with you.** Projects are stored in `Documents\3D Studio` on your PC. What you send in the chat, including attachments and the model data Claude needs, goes to Claude through Claude Code.
- **Scripts run with your permissions.** Claude can write Python scripts for a model. The app asks before running them unless you turn that off.
- **Your Claude account stays in Claude Code.** The app has no Claude sign-in of its own. It starts the unmodified Claude Code on your PC. If `ANTHROPIC_API_KEY` is set, Claude Code bills through that key.
- **MakerWorld stays manual.** The app only shows the real website, and you start every download yourself. Claude cannot open MakerWorld from within the app. The [MakerWorld terms](https://makerworld.com/en/user-agreement) and each model's license apply.

## Building from source

```powershell
python app/bauen.py --installer
```

This builds the app and the installer. Architecture, setup and tests are described in [LIESMICH.md](LIESMICH.md) (in German).

## License

[PolyForm Noncommercial 1.0.0](LICENSE): you may use, change and share the software for noncommercial purposes. Third-party software included with the app is listed in [DRITTANBIETER.md](DRITTANBIETER.md) (in German).
