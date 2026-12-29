//! Installer und Deinstallation von 3D Studio Powered by Claude. Installiert nur für den angemeldeten Benutzer, ohne Adminrechte. Python, Chromium und das Studio selbst holt er als Pakete aus dem GitHub-Release (laden.rs).
//! Aufbau der Datei: dieses Programm, dann je Paket SHA-256 (32 Byte) und Größe (u64), dann deren Anzahl (u32) und "3DSTUDW2".
//! Schalter: /S (ohne Fenster), /update (nur Fortschritt, ohne Fragen), /start (danach das Studio öffnen), /laden (nur Pakete holen, für das Studio), /D=<Ordner> (muss zuletzt stehen, Leerzeichen gehen mit und ohne Anführungszeichen), --entfernen
//! Für Tests: STUDIO_PROBE=<Ordner> legt die Verknüpfungen dort ab statt im echten Startmenü und nimmt einen eigenen Registry-Eintrag.
//! Das Fenster steht in fenster.rs. Klappt es nicht (kein OpenGL), übernehmen die einfachen Dialoge hier.
#![windows_subsystem = "windows"]
use sprache::en; use texte::{f, t}; mod druckbild; mod fenster; #[path = "../../src/sprache.rs"] #[allow(dead_code)] mod sprache; mod laden; #[path = "../../src/stil.rs"] #[allow(dead_code)] mod stil; #[path = "../../src/symbole.rs"] #[allow(dead_code)] mod symbole;
/// Den Testzugang hat nur die App
mod testzugang { pub fn merke(_: &eframe::egui::Ui, _: &str, _: eframe::egui::Rect) {} }
use std::{
    ffi::{c_void, OsStr}, fs, io::{self, Read, Seek, SeekFrom, Write}, os::windows::{ffi::OsStrExt, process::CommandExt}, path::{Component, Path, PathBuf}, process::{exit, Command},
    ptr::{null, null_mut}, sync::{atomic::{AtomicBool, AtomicIsize, AtomicU64, Ordering::Relaxed}, Mutex}, thread, time::Duration,
};
use laden::Teil;
const NAME: &str = "3D Studio Powered by Claude";
const EXE: &str = "3D Studio Powered by Claude.exe";
const BEDARF: u64 = 1_100_000_000;                                           // samt den Paketen, solange sie im Zwischenspeicher liegen
const VERSION: &str = env!("CARGO_PKG_VERSION");
const SCHLUESSEL: &str = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\3DStudioPoweredByClaude";
const EIGEN: &str = "3D-Studio-PbC"; const KENN: &str = "3DStudioPoweredByClaude"; const PROJEKTE: &str = r"Dokumente\3D Studio";
const LEISE: u32 = 0x0800_0000;

#[repr(C, packed)]
struct Dialog { groesse: u32, eltern: isize, instanz: isize, art: u32, knoepfe: u32, titel: *const u16, symbol: *const u16, kopf: *const u16, text: *const u16, n: u32, eigene: *const Knopf, vorwahl: i32, nr: u32, radio: *const c_void, radiovorwahl: i32, haken: *const u16, mehr: *const u16, auf: *const u16, zu: *const u16, fusssymbol: *const u16, fuss: *const u16, ruf: Option<extern "system" fn(isize, u32, usize, isize, isize) -> i32>, daten: isize, breite: u32 }
#[repr(C, packed)]
struct Knopf { id: i32, text: *const u16 }
#[link(name = "comctl32.dll", kind = "raw-dylib", modifiers = "+verbatim")]
extern "system" { fn TaskDialogIndirect(d: *const Dialog, knopf: *mut i32, radio: *mut i32, haken: *mut i32) -> i32; }
#[link(name = "user32")]
extern "system" { fn MessageBoxW(w: isize, t: *const u16, k: *const u16, a: u32) -> i32; fn SendMessageW(w: isize, m: u32, a: usize, b: isize) -> isize; }
#[link(name = "kernel32")]
extern "system" { fn GetModuleHandleW(n: *const u16) -> isize; fn CreateMutexW(a: *const c_void, b: i32, n: *const u16) -> isize; fn CreateEventW(a: *const c_void, hand: i32, an: i32, n: *const u16) -> isize; fn GetLastError() -> u32; fn CloseHandle(h: isize) -> i32; fn WaitForSingleObject(h: isize, ms: u32) -> u32; fn GetDiskFreeSpaceExW(p: *const u16, frei: *mut u64, ganz: *mut u64, alle: *mut u64) -> i32; }
#[link(name = "advapi32.dll", kind = "raw-dylib", modifiers = "+verbatim")]
extern "system" { fn RegSetKeyValueW(k: isize, unter: *const u16, wert: *const u16, art: u32, d: *const c_void, n: u32) -> i32; fn RegDeleteTreeW(k: isize, unter: *const u16) -> i32; }
const HKCU: isize = 0x8000_0001u32 as i32 as isize;
/// Projektordner zum Anzeigen
fn projekte() -> String { if sprache::en() { PROJEKTE.replacen("Dokumente", "Documents", 1) } else { PROJEKTE.into() } }
/// Tests bekommen einen eigenen Eintrag unter „Installierte Apps“, damit sie den echten nicht überschreiben
fn eintrag() -> String { format!("{SCHLUESSEL}{}", if std::env::var_os("STUDIO_PROBE").is_some() { "-Probe" } else { "" }) }
fn weit(t: &str) -> Vec<u16> { OsStr::new(t).encode_wide().chain([0]).collect() }

/// Solange der Installer läuft, wartet ein neu gestartetes Studio: Es sieht den Mutex, bittet über das Ereignis um einen Start danach und beendet sich.
static SPERRE: AtomicIsize = AtomicIsize::new(0); static MUTEX: AtomicIsize = AtomicIsize::new(0);
/// Falsch, wenn schon ein Installer läuft
fn sperre() -> bool { unsafe { let m = CreateMutexW(null(), 0, weit(&format!("{KENN}-Setup")).as_ptr()); if GetLastError() == 183 { CloseHandle(m); return false } MUTEX.store(m, Relaxed); SPERRE.store(CreateEventW(null(), 0, 0, weit(&format!("{KENN}-Start")).as_ptr()), Relaxed) } true }
/// Ab jetzt darf das Studio wieder starten
fn frei() { let m = MUTEX.swap(0, Relaxed); if m != 0 { unsafe { CloseHandle(m); } } }
fn soll_starten() -> bool { let h = SPERRE.load(Relaxed); h != 0 && unsafe { WaitForSingleObject(h, 0) } == 0 }
/// Freier Platz auf dem Laufwerk des Ziels. Lässt er sich nicht ermitteln, steht er der Installation nicht im Weg
fn platz(z: &Path) -> u64 { let mut o = z; while !o.is_dir() { let Some(p) = o.parent() else { return u64::MAX }; o = p } let mut f = 0u64; if unsafe { GetDiskFreeSpaceExW(weit(&o.to_string_lossy()).as_ptr(), &mut f, null_mut(), null_mut()) } == 0 { u64::MAX } else { f } }
/// Programme, mit denen das Studio zusammenarbeitet: Name, wozu, vorhanden, Webseite
fn helfer() -> Vec<(&'static str, &'static str, bool, &'static str)> {
    let u = |k: &str| PathBuf::from(std::env::var_os(k).unwrap_or_default()); let im_pfad = |n: &str| std::env::var_os("PATH").is_some_and(|p| std::env::split_paths(&p).any(|o| o.join(n).is_file())); let pf = u("ProgramFiles");
    vec![("Claude Code", t!("Damit Claude im Studio mitbauen kann. Dazu brauchst du ein Claude-Konto."), im_pfad("claude.exe") || im_pfad("claude.cmd") || u("USERPROFILE").join(r".local\bin\claude.exe").is_file() || u("APPDATA").join(r"npm\claude.cmd").is_file() || u("APPDATA").join(r"Claude\claude-code").is_dir() || fs::read_dir(u("LOCALAPPDATA").join("Claude-Data")).is_ok_and(|l| l.flatten().any(|o| o.path().join("claude-code").is_dir())), "https://claude.com/claude-code"),
        ("Bambu Studio", t!("Zum Slicen und Drucken."), pf.join(r"Bambu Studio\bambu-studio.exe").is_file(), "https://bambulab.com/de/download/studio")]
}
/// Entfernen läuft aus einer Kopie im Temp-Ordner, damit der Programmordner ganz verschwinden kann
/// Jede Kopie heißt anders, weil die vorige noch offen sein kann. Alte räumt die nächste weg
fn kopie_entfernen(ich: &Path, leise: bool) -> Result<(), String> { let o = std::env::temp_dir(); let vorn = format!("{KENN}-entfernen"); if let Ok(l) = fs::read_dir(&o) { for d in l.flatten().filter(|d| d.file_name().to_string_lossy().starts_with(&vorn)) { let _ = fs::remove_file(d.path()); } } let k = o.join(format!("{vorn}-{}.exe", std::process::id())); fs::copy(ich, &k).map_err(|e| e.to_string())?; Command::new(&k).args(["--entfernen", "--aus"]).arg(ich.parent().unwrap_or(Path::new("."))).args(leise.then_some("/S")).current_dir(std::env::temp_dir()).spawn().map(|_| ()).map_err(|e| e.to_string()) }

/// Dialog mit eigenen Knöpfen (id, Text). Gibt den gedrückten Knopf und den Haken zurück.
fn frage(kopf: &str, text: &str, knoepfe: &[(i32, &str)], haken: Option<&str>, fuss: &str) -> (i32, bool) {
    let (titel, kopf, text, fuss) = (weit(NAME), weit(kopf), weit(text), weit(fuss)); let h = haken.map(weit);
    let t: Vec<Vec<u16>> = knoepfe.iter().map(|k| weit(k.1)).collect();
    let k: Vec<Knopf> = knoepfe.iter().zip(&t).map(|(k, t)| Knopf { id: k.0, text: t.as_ptr() }).collect();
    let d = Dialog { groesse: size_of::<Dialog>() as u32, eltern: 0, instanz: unsafe { GetModuleHandleW(null()) }, art: 0x8 | 0x0100_0000 | if haken.is_some() { 0x100 } else { 0 }, knoepfe: 0, titel: titel.as_ptr(), symbol: 1 as *const u16, kopf: kopf.as_ptr(), text: text.as_ptr(), n: k.len() as u32, eigene: k.as_ptr(), vorwahl: knoepfe[0].0, nr: 0, radio: null(), radiovorwahl: 0, haken: h.as_ref().map_or(null(), |h| h.as_ptr()), mehr: null(), auf: null(), zu: null(), fusssymbol: null(), fuss: if fuss.len() > 1 { fuss.as_ptr() } else { null() }, ruf: None, daten: 0, breite: 260 };
    let (mut b, mut c) = (0, 0); let r = unsafe { TaskDialogIndirect(&d, &mut b, null_mut(), &mut c) };
    if r != 0 { unsafe { MessageBoxW(0, weit(&f!("Das Fenster ließ sich nicht öffnen (Fehler {r:#x}). Installation ohne Fenster: Datei mit /S starten.")).as_ptr(), titel.as_ptr(), 0x10); } exit(1) } (b, c != 0)
}
static FERTIG: AtomicBool = AtomicBool::new(false);
static STAND: AtomicU64 = AtomicU64::new(0);
static GESAMT: AtomicU64 = AtomicU64::new(1);
/// Ab hier wird der Programmordner verändert, vorher lässt sich gefahrlos abbrechen
static BAUT: AtomicBool = AtomicBool::new(false);
extern "system" fn takt(w: isize, was: u32, _: usize, _: isize, _: isize) -> i32 {
    match was {
        0 => unsafe { SendMessageW(w, 0x400 + 111, 2, 0); },                                   // Knopf aus, solange gearbeitet wird
        4 => { unsafe { SendMessageW(w, 0x400 + 106, (anteil() * 100.0) as usize, 0); } if FERTIG.load(Relaxed) { unsafe { SendMessageW(w, 0x400 + 111, 2, 1); SendMessageW(w, 0x400 + 102, 2, 0); } } }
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
        let (titel, kopf, text, kn) = (weit(NAME), weit(kopf), weit(t!("Das Studio wird aus dem Internet geladen und ausgepackt. Das dauert ein paar Minuten.")), weit(t!("Abbrechen"))); let k = [Knopf { id: 2, text: kn.as_ptr() }];
        let d = Dialog { groesse: size_of::<Dialog>() as u32, eltern: 0, instanz: unsafe { GetModuleHandleW(null()) }, art: 0x200 | 0x800 | 0x0100_0000, knoepfe: 0, titel: titel.as_ptr(), symbol: 1 as *const u16, kopf: kopf.as_ptr(), text: text.as_ptr(), n: 1, eigene: k.as_ptr(), vorwahl: 2, nr: 0, radio: null(), radiovorwahl: 0, haken: null(), mehr: null(), auf: null(), zu: null(), fusssymbol: null(), fuss: null(), ruf: Some(takt), daten: 0, breite: 260 };
        unsafe { TaskDialogIndirect(&d, null_mut(), null_mut(), null_mut()); }
        a.join().unwrap_or(Err(t!("Unerwarteter Fehler").into()))
    })
}
fn powershell(skript: &str, umgebung: &[(&str, &str)]) -> Result<(), String> {
    let r = Command::new("powershell.exe").args(["-NoProfile", "-NonInteractive", "-Command", skript]).envs(umgebung.iter().copied()).creation_flags(LEISE).output().map_err(|e| e.to_string())?;
    if r.status.success() { Ok(()) } else { Err(String::from_utf8_lossy(&r.stderr).trim().to_string()) }
}
/// Schließt eine laufende App und ihren Rechenkern. Betrifft nur Programme aus diesem Ordner.
/// Schließt nur, was aus dem Zielordner läuft: erst freundlich, damit das Studio noch sichern kann, nach 25 Sekunden mit Nachdruck
fn beende(ziel: &Path) {
    let _ = powershell("$z = $env:STUDIO_ZIEL.TrimEnd('\\') + '\\'; $l = @(Get-Process | Where-Object { $_.Id -ne [int]$env:STUDIO_ICH -and $_.Path -and $_.Path.StartsWith($z, 'OrdinalIgnoreCase') }); $l | ForEach-Object { $null = $_.CloseMainWindow() }; $t = Get-Date; foreach ($p in $l) { $r = 25000 - ((Get-Date) - $t).TotalMilliseconds; if (-not $p.WaitForExit([int][Math]::Max(0, $r))) { $p | Stop-Process -Force; $p.WaitForExit(5000) | Out-Null } }; exit 0", &[("STUDIO_ZIEL", &ziel.to_string_lossy()), ("STUDIO_ICH", &std::process::id().to_string())]);
}
fn sicher(z: &Path, rel: &str) -> Result<PathBuf, String> {
    let p = Path::new(rel); if rel.is_empty() || p.components().any(|c| !matches!(c, Component::Normal(_))) { return Err(f!("Ungültiger Pfad {rel}")) } Ok(z.join(p))
}
fn liste(ziel: &Path) -> Vec<String> { fs::read_to_string(ziel.join("dateien.txt")).unwrap_or_default().lines().map(String::from).collect() }
/// Löscht nur Dateien, die der Installer angelegt hat, dazu Pythons Zwischenspeicher, und danach leere Ordner.
fn raeume(ziel: &Path, weg: &[String]) {
    let mut ordner = std::collections::BTreeSet::new();
    for r in weg { if let Ok(p) = sicher(ziel, r) { let _ = fs::remove_file(&p); let mut o = p.parent(); while let Some(x) = o { if !x.starts_with(ziel) || x == ziel { break } ordner.insert(x.to_path_buf()); o = x.parent(); } } }
    for o in ordner.iter().rev() { let _ = fs::remove_dir_all(o.join("__pycache__")); let _ = fs::remove_dir(o); }
}
struct Paket { exe: u64, teile: Vec<Teil> }
fn paket(pfad: &Path) -> io::Result<Paket> {
    let mut f = fs::File::open(pfad)?; let ende = f.seek(SeekFrom::End(0))?; let falsch = || io::Error::other(t!("Die Installationsdatei ist unvollständig. Bitte noch einmal herunterladen."));
    let mut b = [0u8; 12]; f.seek(SeekFrom::End(-12))?; f.read_exact(&mut b)?; if &b[4..] != b"3DSTUDW2" { return Err(falsch()) }
    let n = u32::from_le_bytes(b[..4].try_into().unwrap()) as u64; if n == 0 || n > 999 { return Err(falsch()) }
    let exe = ende.checked_sub(12 + 40 * n).ok_or_else(falsch)?; f.seek(SeekFrom::Start(exe))?; let mut l = vec![0u8; 40 * n as usize]; f.read_exact(&mut l)?;
    Ok(Paket { exe, teile: l.chunks(40).map(|c| Teil { summe: c[..32].iter().map(|x| format!("{x:02x}")).collect(), gepackt: u64::from_le_bytes(c[32..].try_into().unwrap()) }).collect() })
}
/// Was aus welchem Paket stammt, steht in pakete.txt: erste Zeile die Version, dann je Paket "#Prüfsumme" und "Größe<Tab>Pfad"
type Inhalt = Vec<(String, u64)>;
fn merke_pakete(ziel: &Path, version: &str, l: &[(String, Inhalt)]) -> Result<(), String> { let mut t = version.to_owned(); for (s, i) in l { t += &format!("\n#{s}"); for (n, g) in i { t += &format!("\n{g}\t{n}"); } } fs::write(ziel.join("pakete.txt"), t).map_err(|e| e.to_string()) }
/// Pakete, die schon genau so installiert sind. Ein Update lädt nur den Rest. Dieselbe Version noch einmal zu installieren heißt reparieren, dann zählt nichts als vorhanden
fn vorhanden(ziel: &Path, teile: &[Teil]) -> Vec<(String, Inhalt)> {
    let t = fs::read_to_string(ziel.join("pakete.txt")).unwrap_or_default(); let mut z = t.lines(); if z.next().is_none_or(|v| v == VERSION) { return vec![] } let mut l: Vec<(String, Inhalt)> = vec![];
    for z in z { if let Some(s) = z.strip_prefix('#') { l.push((s.into(), vec![])) } else if let (Some((g, n)), Some(p)) = (z.split_once('\t'), l.last_mut()) { p.1.push((n.into(), g.parse().unwrap_or(u64::MAX))) } }
    l.retain(|(s, i)| !i.is_empty() && teile.iter().any(|t| t.summe == *s) && i.iter().all(|(n, g)| sicher(ziel, n).is_ok_and(|p| fs::metadata(p).is_ok_and(|m| m.len() == *g)))); l
}
fn fehlende(ziel: &Path, teile: &[Teil]) -> (Vec<(String, Inhalt)>, Vec<Teil>) { let da = vorhanden(ziel, teile); let weg = teile.iter().filter(|t| !da.iter().any(|d| d.0 == t.summe)).cloned().collect(); (da, weg) }
/// /laden: Das Studio holt die Pakete schon, während es noch läuft. Fortschritt in Prozent, eine Zahl je Zeile, am Ende "fertig", "zugang" oder "fehler <Text>"
fn vorab(ich: &Path, ziel: &Path) -> i32 {
    let sag = |t: &str| { let mut o = io::stdout(); if writeln!(o, "{t}").and_then(|_| o.flush()).is_err() { exit(3) } };          // Studio geschlossen: aufhören, es geht später an derselben Stelle weiter
    let fertig = AtomicBool::new(false); let r = thread::scope(|s| { s.spawn(|| while !fertig.load(Relaxed) { sag(&(laden::IST.load(Relaxed) * 100 / laden::GESAMT.load(Relaxed).max(1)).min(100).to_string()); thread::sleep(Duration::from_millis(400)) }); let r = paket(ich).map_err(|e| e.to_string()).and_then(|p| laden::lade(&fehlende(ziel, &p.teile).1, ich.parent().unwrap_or(Path::new(".")))); fertig.store(true, Relaxed); r });
    match r { Ok(_) => { sag("fertig"); 0 } Err(_) if laden::ZUGANG.load(Relaxed) => { sag("zugang"); 1 } Err(e) => { sag(&f!("fehler {}", e.replace('\n', " "))); 1 } }
}
/// Fortschritt von 0 bis 1. Laden dauert länger als Auspacken und bekommt deshalb den größeren Teil
fn anteil() -> f32 { let q = |a: &AtomicU64, b: &AtomicU64| (a.load(Relaxed) as f32 / b.load(Relaxed).max(1) as f32).clamp(0.0, 1.0); if laden::GESAMT.load(Relaxed) == 0 { return q(&STAND, &GESAMT) } 0.8 * q(&laden::IST, &laden::GESAMT) + 0.2 * q(&STAND, &GESAMT) }
struct Zaehler<R>(R);
impl<R: Read> Read for Zaehler<R> { fn read(&mut self, b: &mut [u8]) -> io::Result<usize> { let n = self.0.read(b)?; STAND.fetch_add(n as u64, Relaxed); Ok(n) } }
/// Ein Block: beliebig oft [Länge des Pfads u32, Pfad, Größe u64, Inhalt], Ende bei Länge 0.
/// Beiseitegeschobene Dateien, die beim Überschreiben noch in Gebrauch waren
static ALT: Mutex<Vec<String>> = Mutex::new(Vec::new());
/// Legt eine Datei neu an. Läuft sie gerade (das Studio wurde mitten im Update gestartet), lässt Windows sie nicht überschreiben, wohl aber umbenennen
fn neue_datei(z: &Path, rel: &str) -> Result<fs::File, String> {
    fs::File::create(z).or_else(|e| { for i in 0..9 { let n = format!("{rel}.alt{i}"); let a = z.with_file_name(format!("{}.alt{i}", z.file_name().unwrap_or_default().to_string_lossy())); let _ = fs::remove_file(&a); if fs::rename(z, &a).is_ok() { ALT.lock().unwrap().push(n); return fs::File::create(z) } } Err(e) }).map_err(|e| format!("{}: {e}", z.display()))
}
fn packe_aus(quelle: &Path, ziel: &Path) -> Result<Inhalt, String> {
    let s = |e: io::Error| e.to_string(); let mut namen = vec![];
    let mut r = lzma_rust2::XzReader::new(io::BufReader::with_capacity(1 << 18, Zaehler(fs::File::open(quelle).map_err(s)?)), false);
    loop {
        let mut b = [0u8; 4]; r.read_exact(&mut b).map_err(s)?; let n = u32::from_le_bytes(b) as usize; if n == 0 { io::copy(&mut r, &mut io::sink()).map_err(s)?; return Ok(namen) } if n > 2000 { return Err(t!("Beschädigtes Paket").into()) }
        let mut p = vec![0u8; n]; r.read_exact(&mut p).map_err(s)?; let rel = String::from_utf8(p).map_err(|e| e.to_string())?; let mut g = [0u8; 8]; r.read_exact(&mut g).map_err(s)?; let g = u64::from_le_bytes(g);
        let z = sicher(ziel, &rel)?; fs::create_dir_all(z.parent().unwrap()).map_err(s)?;
        let mut a = neue_datei(&z, &rel)?;
        if io::copy(&mut (&mut r).take(g), &mut a).map_err(|e| format!("{}: {e}", z.display()))? != g { return Err(t!("Das Paket ist unvollständig").into()) }
        namen.push((rel, g));
    }
}
/// Erst alles laden und prüfen, dann das Studio schließen und auspacken. Scheitert der Download, bleibt das alte Studio, wie es ist
fn installiere(ich: &Path, ziel: &Path, tisch: bool) -> Result<(), String> {
    STAND.store(0, Relaxed); GESAMT.store(1, Relaxed); let p = paket(ich).map_err(|e| e.to_string())?; let (mut da, weg) = fehlende(ziel, &p.teile); let quellen = laden::lade(&weg, ich.parent().unwrap_or(Path::new(".")))?; GESAMT.store(weg.iter().map(|t| t.gepackt).sum::<u64>().max(1), Relaxed);
    BAUT.store(true, Relaxed); beende(ziel); let alt = liste(ziel); fs::create_dir_all(ziel).map_err(|e| e.to_string())?;
    if ziel.join("pakete.txt").is_file() { merke_pakete(ziel, "unfertig", &da)? }                                   // bricht das Auspacken ab, gilt nur noch das Unveränderte als vorhanden
    let neue = thread::scope(|s| { let l: Vec<_> = quellen.iter().map(|q| s.spawn(|| packe_aus(q, ziel))).collect(); l.into_iter().map(|h| h.join().unwrap_or(Err(t!("Unerwarteter Fehler").into()))).collect::<Result<Vec<_>, _>>() })?;
    da.extend(weg.iter().map(|t| t.summe.clone()).zip(neue)); merke_pakete(ziel, VERSION, &da)?;
    let mut neu: Vec<String> = da.iter().flat_map(|d| d.1.iter().map(|x| x.0.clone())).collect(); neu.extend(["Entfernen.exe", "dateien.txt", "pakete.txt"].map(String::from)); neu.sort();
    // Entfernen.exe ist dieses Programm ohne die Paketliste
    let mut f = fs::File::open(ich).map_err(|e| e.to_string())?; let mut b = vec![0u8; p.exe as usize]; f.read_exact(&mut b).map_err(|e| e.to_string())?; neue_datei(&ziel.join("Entfernen.exe"), "Entfernen.exe")?.write_all(&b).map_err(|e| e.to_string())?;
    let da: std::collections::HashSet<&String> = neu.iter().collect(); raeume(ziel, &alt.iter().filter(|a| !da.contains(a)).cloned().collect::<Vec<_>>());
    neu.extend(std::mem::take(&mut *ALT.lock().unwrap()).into_iter().filter(|a| fs::remove_file(ziel.join(a)).is_err()));       // was noch läuft, räumt das nächste Update weg
    fs::write(ziel.join("dateien.txt"), neu.join("\n")).map_err(|e| e.to_string())?;
    if let Some(p) = std::env::var_os("LOCALAPPDATA") { let e = Path::new(&p).join(EIGEN); for o in ["webview", "webview-test"] { let _ = fs::remove_dir_all(e.join(o)); } }       // Reste der Fassung 1.0
    let z = ziel.to_string_lossy().to_string();
    powershell("$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $o=@($w.SpecialFolders.Item('Programs')); if($env:STUDIO_PROBE){$o=@($env:STUDIO_PROBE)}; if($env:STUDIO_TISCH -eq '1'){$o+=$w.SpecialFolders.Item('Desktop')}; foreach($p in $o){$l=$w.CreateShortcut((Join-Path $p ($env:STUDIO_NAME+'.lnk'))); $l.TargetPath=Join-Path $env:STUDIO_ZIEL $env:STUDIO_EXE; $l.WorkingDirectory=$env:STUDIO_ZIEL; $l.Description='3D-Modelle mit Claude entwerfen'; $l.Save()}", &[("STUDIO_ZIEL", &z), ("STUDIO_NAME", NAME), ("STUDIO_EXE", EXE), ("STUDIO_TISCH", if tisch { "1" } else { "0" })]).map_err(|e| f!("Verknüpfung: {e}"))?;
    let kb: u64 = neu.iter().filter_map(|n| fs::metadata(ziel.join(n)).ok()).map(|m| m.len()).sum::<u64>() / 1024;
    let text = |n: &str, t: String| { let d = weit(&t); unsafe { RegSetKeyValueW(HKCU, weit(&eintrag()).as_ptr(), weit(n).as_ptr(), 1, d.as_ptr().cast(), d.len() as u32 * 2) } };
    let zahl = |n: &str, v: u32| unsafe { RegSetKeyValueW(HKCU, weit(&eintrag()).as_ptr(), weit(n).as_ptr(), 4, (&v as *const u32).cast(), 4) };
    text("DisplayName", NAME.into()); text("DisplayVersion", VERSION.into()); text("DisplayIcon", format!("{z}\\{EXE}")); text("InstallLocation", z.clone()); text("UninstallString", format!("\"{z}\\Entfernen.exe\" --entfernen")); text("QuietUninstallString", format!("\"{z}\\Entfernen.exe\" --entfernen /S")); zahl("EstimatedSize", kb as u32); zahl("NoModify", 1); zahl("NoRepair", 1);
    let _ = fs::remove_dir_all(laden::lager());
    Ok(())
}
fn entferne(ziel: &Path) -> Result<(), String> {
    let l = liste(ziel); if l.is_empty() { return Err(t!("In diesem Ordner ist nichts installiert.").into()) }
    beende(ziel);
    let _ = powershell("$w=New-Object -ComObject WScript.Shell; $o=@($w.SpecialFolders.Item('Programs'),$w.SpecialFolders.Item('Desktop')); if($env:STUDIO_PROBE){$o=@($env:STUDIO_PROBE)}; foreach($p in $o){$f=Join-Path $p ($env:STUDIO_NAME+'.lnk'); if((Test-Path $f) -and $w.CreateShortcut($f).TargetPath.StartsWith($env:STUDIO_ZIEL,'OrdinalIgnoreCase')){Remove-Item $f}}", &[("STUDIO_NAME", NAME), ("STUDIO_ZIEL", &ziel.to_string_lossy())]);
    raeume(ziel, &l); let _ = fs::remove_dir_all(ziel.join("__pycache__")); let _ = fs::remove_dir(ziel);
    if let Some(p) = std::env::var_os("LOCALAPPDATA") { let e = Path::new(&p).join(EIGEN); for o in ["chromium", "chromium-test", "webview", "webview-test", "update", "pakete"] { let _ = fs::remove_dir_all(e.join(o)); } for d in ["fenster.txt", "fenster-test.txt", "sprache.txt", "absturz.txt", "github_zugang.bin"] { let _ = fs::remove_file(e.join(d)); } let _ = fs::remove_dir(e); }
    unsafe { RegDeleteTreeW(HKCU, weit(&eintrag()).as_ptr()); } Ok(())
}
fn main() {
    sprache::lade(&laden::eigen());
    let a: Vec<String> = std::env::args().skip(1).collect(); let hat = |k: &str| a.iter().any(|x| x.eq_ignore_ascii_case(k)); let leise = hat("/S"); let ich = std::env::current_exe().unwrap_or_default();
    let ab = |r: Result<(), String>, was: &str| if let Err(e) = r { if leise { let _ = writeln!(io::stderr(), "{e}"); } else { frage(was, &e, &[(2, t!("Schließen"))], None, ""); } exit(1) };
    if hat("--entfernen") {
        if let Some(i) = a.iter().position(|x| x == "--aus") {
            let ziel = PathBuf::from(a.get(i + 1).cloned().unwrap_or_default()); thread::sleep(Duration::from_millis(500));
            if leise { return ab(entferne(&ziel), t!("Entfernen hat nicht geklappt")) } if fenster::zeig(fenster::Plan { art: fenster::Art::Entfernen, ich, ziel: ziel.clone(), da: true, starten: false }).is_ok() { return }
            ab(entferne(&ziel), t!("Entfernen hat nicht geklappt")); frage(t!("Das Programm ist entfernt."), &f!("Deine Projekte liegen weiterhin unter {}.", projekte()), &[(2, t!("Schließen"))], None, ""); return;
        }
        let ziel = ich.parent().unwrap_or(Path::new(".")).to_path_buf(); if !leise { if fenster::zeig(fenster::Plan { art: fenster::Art::Fragen, ich: ich.clone(), ziel: ziel.clone(), da: true, starten: false }).is_ok() || frage(&f!("{NAME} entfernen?"), t!("Deine Projekte und Modelle bleiben erhalten."), &[(100, t!("Entfernen")), (2, t!("Abbrechen"))], None, "").0 != 100 { return } }
        return ab(kopie_entfernen(&ich, leise), t!("Entfernen hat nicht geklappt"));
    }
    let ziel = a.iter().position(|x| x.starts_with("/D=")).map(|i| PathBuf::from(a[i..].join(" ")[3..].trim())).unwrap_or_else(|| PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap_or_default()).join("Programs").join(NAME));
    if !ziel.is_absolute() { ab(Err(t!("Der Zielordner fehlt.").into()), t!("Installation nicht möglich")) }
    if hat("/laden") { exit(vorab(&ich, &ziel)) }
    if !sperre() { return ab(Err(t!("Es läuft schon eine Installation. Bitte warte, bis sie fertig ist.").into()), t!("Einen Moment noch")) } let da = ziel.join("dateien.txt").is_file(); let mut tisch = false; let (update, starten) = (hat("/update"), hat("/start")); let los = || { frei(); let _ = Command::new(ziel.join(EXE)).current_dir(&ziel).spawn(); };
    if !leise && fenster::zeig(fenster::Plan { art: if update { fenster::Art::Update } else { fenster::Art::Neu }, ich: ich.clone(), ziel: ziel.clone(), da, starten }).is_ok() { return }
    if !leise && !update {
        let (k, h) = frage(&if da { f!("{NAME} aktualisieren?") } else { f!("{NAME} installieren?") }, &f!("{}Version {VERSION}. Der Rest wird aus dem Internet geladen, installiert sind es etwa 800 MB, ohne Adminrechte. Ordner:\n{}", if da { t!("Ein offenes Studio wird dafür geschlossen. Deine Projekte bleiben erhalten.\n\n") } else { "" }, ziel.display()), &[(100, if da { t!("Aktualisieren") } else { t!("Installieren") }), (2, t!("Abbrechen"))], Some(t!("Auch ein Symbol auf den Desktop legen")), t!("Kein Produkt von Anthropic oder Bambu Lab."));
        if k != 100 { return } tisch = h;
    }
    ab(mit_balken(leise, if da { t!("Dein Studio wird erneuert …") } else { t!("Dein Studio wird eingerichtet …") }, || installiere(&ich, &ziel, tisch)), t!("Das hat leider nicht geklappt"));
    if starten || (leise || update) && soll_starten() { los() } else if !leise && !update && frage(t!("Fertig, viel Spaß beim Bauen!"), t!("Du findest das Studio im Startmenü. Für den Chat brauchst du Claude Code mit einem Claude-Konto und zum Drucken Bambu Studio."), &[(100, t!("Studio starten")), (2, t!("Schließen"))], None, "").0 == 100 { los() }
}
