//! Installer und Deinstallation von 3D Studio Powered by Claude. Installiert nur für den angemeldeten Benutzer, ohne Adminrechte und ohne Internet.
//! Aufbau der Datei: dieses Programm, dann mehrere xz-Blöcke, dann ihre Längen (u64), deren Anzahl (u32) und "3DSTUDIO".
//! Schalter: /S (ohne Fragen), /D=<Ordner> (muss zuletzt stehen), --entfernen
#![windows_subsystem = "windows"]
use std::{
    ffi::{c_void, OsStr}, fs, io::{self, Read, Seek, SeekFrom, Write}, os::windows::{ffi::OsStrExt, process::CommandExt}, path::{Component, Path, PathBuf}, process::{exit, Command},
    ptr::{null, null_mut}, sync::{atomic::{AtomicBool, AtomicU64, Ordering::Relaxed}, Mutex}, thread, time::Duration,
};
const NAME: &str = "3D Studio Powered by Claude";
const EXE: &str = "3D Studio Powered by Claude.exe";
const VERSION: &str = env!("CARGO_PKG_VERSION");
const SCHLUESSEL: &str = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\3DStudioPoweredByClaude";
const LEISE: u32 = 0x0800_0000;

#[repr(C, packed)]
struct Dialog { groesse: u32, eltern: isize, instanz: isize, art: u32, knoepfe: u32, titel: *const u16, symbol: *const u16, kopf: *const u16, text: *const u16, n: u32, eigene: *const Knopf, vorwahl: i32, nr: u32, radio: *const c_void, radiovorwahl: i32, haken: *const u16, mehr: *const u16, auf: *const u16, zu: *const u16, fusssymbol: *const u16, fuss: *const u16, ruf: Option<extern "system" fn(isize, u32, usize, isize, isize) -> i32>, daten: isize, breite: u32 }
#[repr(C, packed)]
struct Knopf { id: i32, text: *const u16 }
#[link(name = "comctl32.dll", kind = "raw-dylib", modifiers = "+verbatim")]
extern "system" { fn TaskDialogIndirect(d: *const Dialog, knopf: *mut i32, radio: *mut i32, haken: *mut i32) -> i32; }
#[link(name = "user32")]
extern "system" { fn MessageBoxW(w: isize, t: *const u16, k: *const u16, a: u32) -> i32; fn SendMessageW(w: isize, m: u32, a: usize, b: isize) -> isize; fn FindWindowW(k: *const u16, t: *const u16) -> isize; fn PostMessageW(w: isize, m: u32, a: usize, b: isize) -> i32; }
#[link(name = "kernel32")]
extern "system" { fn GetModuleHandleW(n: *const u16) -> isize; }
#[link(name = "advapi32.dll", kind = "raw-dylib", modifiers = "+verbatim")]
extern "system" { fn RegSetKeyValueW(k: isize, unter: *const u16, wert: *const u16, art: u32, d: *const c_void, n: u32) -> i32; fn RegDeleteTreeW(k: isize, unter: *const u16) -> i32; }
const HKCU: isize = 0x8000_0001u32 as i32 as isize;
fn weit(t: &str) -> Vec<u16> { OsStr::new(t).encode_wide().chain([0]).collect() }

/// Dialog mit eigenen Knöpfen (id, Text). Gibt den gedrückten Knopf und den Haken zurück.
fn frage(kopf: &str, text: &str, knoepfe: &[(i32, &str)], haken: Option<&str>, fuss: &str) -> (i32, bool) {
    let (titel, kopf, text, fuss) = (weit(NAME), weit(kopf), weit(text), weit(fuss)); let h = haken.map(weit);
    let t: Vec<Vec<u16>> = knoepfe.iter().map(|k| weit(k.1)).collect();
    let k: Vec<Knopf> = knoepfe.iter().zip(&t).map(|(k, t)| Knopf { id: k.0, text: t.as_ptr() }).collect();
    let d = Dialog { groesse: size_of::<Dialog>() as u32, eltern: 0, instanz: unsafe { GetModuleHandleW(null()) }, art: 0x8 | 0x0100_0000 | if haken.is_some() { 0x100 } else { 0 }, knoepfe: 0, titel: titel.as_ptr(), symbol: 1 as *const u16, kopf: kopf.as_ptr(), text: text.as_ptr(), n: k.len() as u32, eigene: k.as_ptr(), vorwahl: knoepfe[0].0, nr: 0, radio: null(), radiovorwahl: 0, haken: h.as_ref().map_or(null(), |h| h.as_ptr()), mehr: null(), auf: null(), zu: null(), fusssymbol: null(), fuss: if fuss.len() > 1 { fuss.as_ptr() } else { null() }, ruf: None, daten: 0, breite: 260 };
    let (mut b, mut c) = (0, 0); let r = unsafe { TaskDialogIndirect(&d, &mut b, null_mut(), &mut c) };
    if r != 0 { unsafe { MessageBoxW(0, weit(&format!("Das Fenster ließ sich nicht öffnen (Fehler {r:#x}). Installation ohne Fenster: Datei mit /S starten.")).as_ptr(), titel.as_ptr(), 0x10); } exit(1) } (b, c != 0)
}
static FERTIG: AtomicBool = AtomicBool::new(false);
static STAND: AtomicU64 = AtomicU64::new(0);
static GESAMT: AtomicU64 = AtomicU64::new(1);
extern "system" fn takt(w: isize, was: u32, _: usize, _: isize, _: isize) -> i32 {
    match was {
        0 => unsafe { SendMessageW(w, 0x400 + 111, 2, 0); },                                   // Knopf aus, solange gearbeitet wird
        4 => { unsafe { SendMessageW(w, 0x400 + 106, (STAND.load(Relaxed) * 100 / GESAMT.load(Relaxed).max(1)).min(100) as usize, 0); } if FERTIG.load(Relaxed) { unsafe { SendMessageW(w, 0x400 + 111, 2, 1); SendMessageW(w, 0x400 + 102, 2, 0); } } }
        2 if !FERTIG.load(Relaxed) => return 1,
        _ => {}
    }
    0
}
/// Führt die Arbeit aus und zeigt solange einen Fortschrittsbalken.
fn mit_balken(leise: bool, kopf: &str, f: impl FnOnce() -> Result<(), String> + Send) -> Result<(), String> {
    if leise { return f() }
    thread::scope(|s| {
        let a = s.spawn(move || { let r = f(); FERTIG.store(true, Relaxed); r });
        let (titel, kopf, text, kn) = (weit(NAME), weit(kopf), weit("Das dauert meist weniger als eine Minute."), weit("Abbrechen")); let k = [Knopf { id: 2, text: kn.as_ptr() }];
        let d = Dialog { groesse: size_of::<Dialog>() as u32, eltern: 0, instanz: unsafe { GetModuleHandleW(null()) }, art: 0x200 | 0x800 | 0x0100_0000, knoepfe: 0, titel: titel.as_ptr(), symbol: 1 as *const u16, kopf: kopf.as_ptr(), text: text.as_ptr(), n: 1, eigene: k.as_ptr(), vorwahl: 2, nr: 0, radio: null(), radiovorwahl: 0, haken: null(), mehr: null(), auf: null(), zu: null(), fusssymbol: null(), fuss: null(), ruf: Some(takt), daten: 0, breite: 260 };
        unsafe { TaskDialogIndirect(&d, null_mut(), null_mut(), null_mut()); }
        a.join().unwrap_or(Err("Unerwarteter Fehler".into()))
    })
}
fn powershell(skript: &str, umgebung: &[(&str, &str)]) -> Result<(), String> {
    let r = Command::new("powershell.exe").args(["-NoProfile", "-NonInteractive", "-Command", skript]).envs(umgebung.iter().copied()).creation_flags(LEISE).output().map_err(|e| e.to_string())?;
    if r.status.success() { Ok(()) } else { Err(String::from_utf8_lossy(&r.stderr).trim().to_string()) }
}
/// Schließt eine laufende App und ihren Rechenkern. Betrifft nur Programme aus diesem Ordner.
fn beende(ziel: &Path) {
    for t in [NAME.to_string(), format!("{NAME} (Testzugang offen)")] { let w = unsafe { FindWindowW(null(), weit(&t).as_ptr()) }; if w != 0 { unsafe { PostMessageW(w, 0x10, 0, 0); } thread::sleep(Duration::from_secs(2)); } }
    let _ = powershell("$z = $env:STUDIO_ZIEL.TrimEnd('\\') + '\\'; Get-Process | Where-Object { $_.Id -ne [int]$env:STUDIO_ICH -and $_.Path -and $_.Path.StartsWith($z, 'OrdinalIgnoreCase') } | ForEach-Object { $_ | Stop-Process -Force; $_.WaitForExit(5000) | Out-Null }; exit 0", &[("STUDIO_ZIEL", &ziel.to_string_lossy()), ("STUDIO_ICH", &std::process::id().to_string())]);
}
fn sicher(z: &Path, rel: &str) -> Result<PathBuf, String> {
    let p = Path::new(rel); if rel.is_empty() || p.components().any(|c| !matches!(c, Component::Normal(_))) { return Err(format!("Ungültiger Pfad {rel}")) } Ok(z.join(p))
}
fn liste(ziel: &Path) -> Vec<String> { fs::read_to_string(ziel.join("dateien.txt")).unwrap_or_default().lines().map(String::from).collect() }
/// Löscht nur Dateien, die der Installer angelegt hat, dazu Pythons Zwischenspeicher, und danach leere Ordner.
fn raeume(ziel: &Path, weg: &[String]) {
    let mut ordner = std::collections::BTreeSet::new();
    for r in weg { if let Ok(p) = sicher(ziel, r) { let _ = fs::remove_file(&p); let mut o = p.parent(); while let Some(x) = o { if !x.starts_with(ziel) || x == ziel { break } ordner.insert(x.to_path_buf()); o = x.parent(); } } }
    for o in ordner.iter().rev() { let _ = fs::remove_dir_all(o.join("__pycache__")); let _ = fs::remove_dir(o); }
}
struct Paket { exe: u64, bloecke: Vec<(u64, u64)> }
fn paket(pfad: &Path) -> io::Result<Paket> {
    let mut f = fs::File::open(pfad)?; let ende = f.seek(SeekFrom::End(0))?; let falsch = || io::Error::other("Die Installationsdatei ist unvollständig. Bitte noch einmal herunterladen.");
    let mut b = [0u8; 12]; f.seek(SeekFrom::End(-12))?; f.read_exact(&mut b)?; if &b[4..] != b"3DSTUDIO" { return Err(falsch()) }
    let n = u32::from_le_bytes(b[..4].try_into().unwrap()) as u64; if n > 999 { return Err(falsch()) }
    let kopf = ende.checked_sub(12 + 8 * n).ok_or_else(falsch)?; f.seek(SeekFrom::Start(kopf))?; let mut l = vec![0u8; 8 * n as usize]; f.read_exact(&mut l)?;
    let l: Vec<u64> = l.chunks(8).map(|c| u64::from_le_bytes(c.try_into().unwrap())).collect(); let mut p = kopf.checked_sub(l.iter().sum()).ok_or_else(falsch)?; let exe = p;
    Ok(Paket { exe, bloecke: l.into_iter().map(|n| { let r = (p, n); p += n; r }).collect() })
}
struct Zaehler<R>(R);
impl<R: Read> Read for Zaehler<R> { fn read(&mut self, b: &mut [u8]) -> io::Result<usize> { let n = self.0.read(b)?; STAND.fetch_add(n as u64, Relaxed); Ok(n) } }
/// Ein Block: beliebig oft [Länge des Pfads u32, Pfad, Größe u64, Inhalt], Ende bei Länge 0.
fn packe_aus(quelle: &Path, (ort, laenge): (u64, u64), ziel: &Path, namen: &Mutex<Vec<String>>) -> Result<(), String> {
    let s = |e: io::Error| e.to_string(); let mut f = fs::File::open(quelle).map_err(s)?; f.seek(SeekFrom::Start(ort)).map_err(s)?;
    let mut r = lzma_rust2::XzReader::new(io::BufReader::with_capacity(1 << 18, Zaehler(f.take(laenge))), false);
    loop {
        let mut b = [0u8; 4]; r.read_exact(&mut b).map_err(s)?; let n = u32::from_le_bytes(b) as usize; if n == 0 { io::copy(&mut r, &mut io::sink()).map_err(s)?; return Ok(()) } if n > 2000 { return Err("Beschädigtes Paket".into()) }
        let mut p = vec![0u8; n]; r.read_exact(&mut p).map_err(s)?; let rel = String::from_utf8(p).map_err(|e| e.to_string())?; let mut g = [0u8; 8]; r.read_exact(&mut g).map_err(s)?; let g = u64::from_le_bytes(g);
        let z = sicher(ziel, &rel)?; fs::create_dir_all(z.parent().unwrap()).map_err(s)?;
        let mut a = fs::File::create(&z).map_err(|e| format!("{}: {e}", z.display()))?;
        if io::copy(&mut (&mut r).take(g), &mut a).map_err(|e| format!("{}: {e}", z.display()))? != g { return Err("Das Paket ist unvollständig".into()) }
        namen.lock().unwrap().push(rel);
    }
}
fn installiere(ich: &Path, ziel: &Path, tisch: bool) -> Result<(), String> {
    let p = paket(ich).map_err(|e| e.to_string())?; GESAMT.store(p.bloecke.iter().map(|b| b.1).sum(), Relaxed);
    beende(ziel); let alt = liste(ziel); fs::create_dir_all(ziel).map_err(|e| e.to_string())?;
    let namen = Mutex::new(Vec::new());
    thread::scope(|s| { let l: Vec<_> = p.bloecke.iter().map(|b| s.spawn(|| packe_aus(ich, *b, ziel, &namen))).collect(); l.into_iter().map(|h| h.join().unwrap_or(Err("Unerwarteter Fehler".into()))).collect::<Result<Vec<_>, _>>() })?;
    let mut neu = namen.into_inner().unwrap(); neu.push("Entfernen.exe".into()); neu.push("dateien.txt".into()); neu.sort();
    // Entfernen.exe ist dieses Programm ohne das Paket
    let mut f = fs::File::open(ich).map_err(|e| e.to_string())?; let mut b = vec![0u8; p.exe as usize]; f.read_exact(&mut b).map_err(|e| e.to_string())?; fs::write(ziel.join("Entfernen.exe"), b).map_err(|e| e.to_string())?;
    let da: std::collections::HashSet<&String> = neu.iter().collect(); raeume(ziel, &alt.iter().filter(|a| !da.contains(a)).cloned().collect::<Vec<_>>());
    fs::write(ziel.join("dateien.txt"), neu.join("\n")).map_err(|e| e.to_string())?;
    let z = ziel.to_string_lossy().to_string();
    powershell("$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $o=@($w.SpecialFolders.Item('Programs')); if($env:STUDIO_TISCH -eq '1'){$o+=$w.SpecialFolders.Item('Desktop')}; foreach($p in $o){$l=$w.CreateShortcut((Join-Path $p ($env:STUDIO_NAME+'.lnk'))); $l.TargetPath=Join-Path $env:STUDIO_ZIEL $env:STUDIO_EXE; $l.WorkingDirectory=$env:STUDIO_ZIEL; $l.Description='3D-Modelle mit Claude entwerfen'; $l.Save()}", &[("STUDIO_ZIEL", &z), ("STUDIO_NAME", NAME), ("STUDIO_EXE", EXE), ("STUDIO_TISCH", if tisch { "1" } else { "0" })]).map_err(|e| format!("Verknüpfung: {e}"))?;
    let kb: u64 = neu.iter().filter_map(|n| fs::metadata(ziel.join(n)).ok()).map(|m| m.len()).sum::<u64>() / 1024;
    let text = |n: &str, t: String| { let d = weit(&t); unsafe { RegSetKeyValueW(HKCU, weit(SCHLUESSEL).as_ptr(), weit(n).as_ptr(), 1, d.as_ptr().cast(), d.len() as u32 * 2) } };
    let zahl = |n: &str, v: u32| unsafe { RegSetKeyValueW(HKCU, weit(SCHLUESSEL).as_ptr(), weit(n).as_ptr(), 4, (&v as *const u32).cast(), 4) };
    text("DisplayName", NAME.into()); text("DisplayVersion", VERSION.into()); text("DisplayIcon", format!("{z}\\{EXE}")); text("InstallLocation", z.clone()); text("UninstallString", format!("\"{z}\\Entfernen.exe\" --entfernen")); text("QuietUninstallString", format!("\"{z}\\Entfernen.exe\" --entfernen /S")); zahl("EstimatedSize", kb as u32); zahl("NoModify", 1); zahl("NoRepair", 1);
    Ok(())
}
fn entferne(ziel: &Path) -> Result<(), String> {
    let l = liste(ziel); if l.is_empty() { return Err("In diesem Ordner ist nichts installiert.".into()) }
    beende(ziel);
    let _ = powershell("$w=New-Object -ComObject WScript.Shell; foreach($p in 'Programs','Desktop'){$f=Join-Path $w.SpecialFolders.Item($p) ($env:STUDIO_NAME+'.lnk'); if((Test-Path $f) -and $w.CreateShortcut($f).TargetPath.StartsWith($env:STUDIO_ZIEL,'OrdinalIgnoreCase')){Remove-Item $f}}", &[("STUDIO_NAME", NAME), ("STUDIO_ZIEL", &ziel.to_string_lossy())]);
    raeume(ziel, &l); let _ = fs::remove_dir_all(ziel.join("__pycache__")); let _ = fs::remove_dir(ziel);
    if let Some(p) = std::env::var_os("LOCALAPPDATA") { let e = Path::new(&p).join("3D-Studio-PbC"); for o in ["webview", "webview-test", "makerworld", "makerworld-test"] { let _ = fs::remove_dir_all(e.join(o)); } let _ = fs::remove_file(e.join("fenster.txt")); let _ = fs::remove_dir(e); }
    unsafe { RegDeleteTreeW(HKCU, weit(SCHLUESSEL).as_ptr()); } Ok(())
}
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect(); let hat = |k: &str| a.iter().any(|x| x.eq_ignore_ascii_case(k)); let leise = hat("/S"); let ich = std::env::current_exe().unwrap_or_default();
    let ab = |r: Result<(), String>, was: &str| if let Err(e) = r { if leise { let _ = writeln!(io::stderr(), "{e}"); } else { frage(was, &e, &[(2, "Schließen")], None, ""); } exit(1) };
    if hat("--entfernen") {
        // Läuft aus einer Kopie im Temp-Ordner, damit der Programmordner ganz verschwinden kann
        if let Some(i) = a.iter().position(|x| x == "--aus") {
            let ziel = PathBuf::from(a.get(i + 1).cloned().unwrap_or_default()); thread::sleep(Duration::from_millis(500));
            ab(entferne(&ziel), "Entfernen hat nicht geklappt"); if !leise { frage("Das Programm ist entfernt.", "Deine Projekte liegen weiterhin unter Dokumente\\3D Studio.", &[(2, "Schließen")], None, ""); } return;
        }
        if !leise && frage(&format!("{NAME} entfernen?"), "Deine Projekte und Modelle bleiben erhalten.", &[(100, "Entfernen"), (2, "Abbrechen")], None, "").0 != 100 { return }
        let k = std::env::temp_dir().join("3d-studio-entfernen.exe"); ab(fs::copy(&ich, &k).map(|_| ()).map_err(|e| e.to_string()), "Entfernen hat nicht geklappt");
        let mut c = Command::new(&k); c.args(["--entfernen", "--aus"]).arg(ich.parent().unwrap_or(Path::new("."))).current_dir(std::env::temp_dir()); if leise { c.arg("/S"); } ab(c.spawn().map(|_| ()).map_err(|e| e.to_string()), "Entfernen hat nicht geklappt"); return;
    }
    let ziel = a.iter().find_map(|x| x.strip_prefix("/D=")).map(PathBuf::from).unwrap_or_else(|| PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap_or_default()).join("Programs").join(NAME));
    if !ziel.is_absolute() { ab(Err("Der Zielordner fehlt.".into()), "Installation nicht möglich") }
    let da = ziel.join("dateien.txt").is_file(); let mut tisch = false;
    if !leise {
        let (k, h) = frage(&format!("{NAME} {}", if da { "aktualisieren?" } else { "installieren?" }), &format!("{}Version {VERSION}, etwa 500 MB, ohne Adminrechte. Ordner:\n{}", if da { "Eine offene App wird dafür geschlossen, eine laufende Antwort von Claude abgebrochen. Projekte bleiben erhalten.\n\n" } else { "" }, ziel.display()), &[(100, if da { "Aktualisieren" } else { "Installieren" }), (2, "Abbrechen")], Some("Auch auf dem Desktop verknüpfen"), "Inoffizielles Projekt, nicht von Anthropic oder Bambu Lab.");
        if k != 100 { return } tisch = h;
    }
    ab(mit_balken(leise, if da { "Wird aktualisiert …" } else { "Wird installiert …" }, || installiere(&ich, &ziel, tisch)), "Die Installation hat nicht geklappt");
    if !leise && frage("Fertig.", "Du findest die App im Startmenü. Für den Chat brauchst du Claude Code mit einem Claude-Konto, für Versionen Git und zum Drucken Bambu Studio.", &[(100, "Jetzt starten"), (2, "Schließen")], None, "").0 == 100 { let _ = Command::new(ziel.join(EXE)).current_dir(&ziel).spawn(); }
}
