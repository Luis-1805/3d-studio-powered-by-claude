//! Holt die Pakete aus dem GitHub-Release dieser Version. Ihre Prüfsummen stehen fest im Installer, deshalb ist es egal, woher eine Datei kommt: Was nicht passt, wird verworfen.
//! Reihenfolge: schon geladen, neben dem Installer abgelegt (für PCs ohne Internet), GitHub. Abgebrochene Downloads gehen dort weiter, wo sie aufgehört haben.
//! Für Tests: STUDIO_PAKETE_TEST=<Adresse> steht für GitHub.
use texte::{f, t};
use crate::{weit, EIGEN, VERSION};
use std::{ffi::c_void, fs, io::{self, Read, Seek, SeekFrom, Write}, os::windows::fs::OpenOptionsExt, path::{Path, PathBuf}, ptr::{null, null_mut}, sync::{atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering::Relaxed}, Mutex}, thread, time::{Duration, Instant}};
const REPO: &str = "Luis-1805/3d-studio-powered-by-claude";

pub static IST: AtomicU64 = AtomicU64::new(0); pub static GESAMT: AtomicU64 = AtomicU64::new(0); pub static LAEDT: AtomicBool = AtomicBool::new(false);
/// GitHub lässt uns ohne (oder mit diesem) Schlüssel nicht an die Dateien
pub static ZUGANG: AtomicBool = AtomicBool::new(false);
#[derive(Clone)] pub struct Teil { pub summe: String, pub gepackt: u64 }
impl Teil { pub fn name(&self) -> String { format!("paket-{}.xz", &self.summe[..16]) } }
pub fn eigen() -> PathBuf { PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap_or_default()).join(EIGEN) }
pub fn lager() -> PathBuf { eigen().join("pakete") }

// ---------- Prüfsumme ----------
#[link(name = "bcrypt.dll", kind = "raw-dylib", modifiers = "+verbatim")]
extern "system" { fn BCryptCreateHash(a: usize, h: *mut isize, o: *const c_void, n: u32, s: *const c_void, m: u32, f: u32) -> i32; fn BCryptHashData(h: isize, d: *const u8, n: u32, f: u32) -> i32; fn BCryptFinishHash(h: isize, d: *mut u8, n: u32, f: u32) -> i32; fn BCryptDestroyHash(h: isize) -> i32; }
fn summe(f: &mut fs::File) -> io::Result<String> {
    f.seek(SeekFrom::Start(0))?; let (mut h, mut b, mut r) = (0, vec![0u8; 1 << 20], [0u8; 32]); const SHA256: usize = 0x41; let gut = |n: i32| if n == 0 { Ok(()) } else { Err(io::Error::other(t!("Windows kann die Prüfsumme nicht berechnen"))) };
    unsafe { gut(BCryptCreateHash(SHA256, &mut h, null(), 0, null(), 0, 0))?; let e = (|| { loop { let n = f.read(&mut b)?; if n == 0 { break } gut(BCryptHashData(h, b.as_ptr(), n as u32, 0))? } gut(BCryptFinishHash(h, r.as_mut_ptr(), 32, 0)) })(); BCryptDestroyHash(h); e?; }
    Ok(r.iter().map(|x| format!("{x:02x}")).collect())
}
fn stimmt(p: &Path, t: &Teil) -> bool { fs::metadata(p).is_ok_and(|m| m.len() == t.gepackt) && fs::File::open(p).and_then(|mut f| summe(&mut f)).is_ok_and(|s| s == t.summe) }

// ---------- HTTPS über Windows ----------
#[link(name = "winhttp.dll", kind = "raw-dylib", modifiers = "+verbatim")]
extern "system" {
    fn WinHttpOpen(a: *const u16, art: u32, p: *const u16, b: *const u16, f: u32) -> isize; fn WinHttpConnect(s: isize, h: *const u16, port: u16, r: u32) -> isize; fn WinHttpOpenRequest(c: isize, v: *const u16, o: *const u16, ver: *const u16, r: *const u16, t: *const *const u16, f: u32) -> isize;
    fn WinHttpSetTimeouts(h: isize, a: i32, b: i32, c: i32, d: i32) -> i32; fn WinHttpSetOption(h: isize, o: u32, d: *const c_void, n: u32) -> i32; fn WinHttpSendRequest(r: isize, k: *const u16, n: u32, o: *const c_void, m: u32, g: u32, x: usize) -> i32; fn WinHttpReceiveResponse(r: isize, x: *mut c_void) -> i32;
    fn WinHttpQueryHeaders(r: isize, i: u32, n: *const u16, d: *mut c_void, l: *mut u32, x: *mut u32) -> i32; fn WinHttpReadData(r: isize, d: *mut u8, n: u32, g: *mut u32) -> i32; fn WinHttpCloseHandle(h: isize) -> i32;
}
struct Griff(isize);
impl Drop for Griff { fn drop(&mut self) { if self.0 != 0 { unsafe { WinHttpCloseHandle(self.0); } } } }
/// Die Felder werden in dieser Reihenfolge geschlossen: Anfrage, Verbindung, Sitzung
pub struct Antwort { r: Griff, _c: Griff, _s: Griff, pub code: u32 }
fn fehler() -> io::Error { io::Error::last_os_error() }
fn probe() -> Option<String> { std::env::var("STUDIO_PAKETE_TEST").ok().filter(|t| !t.is_empty()) }
fn anfrage(url: &str, koepfe: &str) -> io::Result<Antwort> {
    let (tls, rest) = if let Some(r) = url.strip_prefix("https://") { (true, r) } else if let Some(r) = url.strip_prefix("http://").filter(|_| probe().is_some()) { (false, r) } else { return Err(io::Error::other(t!("Unsichere Weiterleitung beim Download"))) };
    let (wirt, pfad) = rest.split_at(rest.find('/').unwrap_or(rest.len())); let (wirt, port) = match wirt.split_once(':') { Some((w, p)) => (w, p.parse().map_err(io::Error::other)?), None => (wirt, if tls { 443 } else { 80 }) };
    unsafe {
        let s = Griff(WinHttpOpen(weit("3D-Studio").as_ptr(), 4, null(), null(), 0)); if s.0 == 0 { return Err(fehler()) } WinHttpSetTimeouts(s.0, 15000, 15000, 30000, 30000);
        let c = Griff(WinHttpConnect(s.0, weit(wirt).as_ptr(), port, 0)); if c.0 == 0 { return Err(fehler()) }
        let r = Griff(WinHttpOpenRequest(c.0, weit("GET").as_ptr(), weit(if pfad.is_empty() { "/" } else { pfad }).as_ptr(), null(), null(), null(), if tls { 0x0080_0000 } else { 0 })); if r.0 == 0 { return Err(fehler()) }
        let ohne = 2u32; if WinHttpSetOption(r.0, 63, (&ohne as *const u32).cast(), 4) == 0 { return Err(fehler()) }          // Weiterleitungen gehen wir selbst nach, siehe hole()
        let k = weit(koepfe); if WinHttpSendRequest(r.0, k.as_ptr(), k.len() as u32 - 1, null(), 0, 0, 0) == 0 || WinHttpReceiveResponse(r.0, null_mut()) == 0 { return Err(fehler()) }
        let (mut code, mut n) = (0u32, 4u32); if WinHttpQueryHeaders(r.0, 19 | 0x2000_0000, null(), (&mut code as *mut u32).cast(), &mut n, null_mut()) == 0 { return Err(fehler()) } Ok(Antwort { r, _c: c, _s: s, code })
    }
}
impl Antwort { fn ziel(&self) -> Option<String> { let mut b = vec![0u16; 8192]; let mut n = 16384u32; if unsafe { WinHttpQueryHeaders(self.r.0, 33, null(), b.as_mut_ptr().cast(), &mut n, null_mut()) } == 0 { return None } b.truncate(n as usize / 2); Some(String::from_utf16_lossy(&b)) } }
impl Read for Antwort { fn read(&mut self, b: &mut [u8]) -> io::Result<usize> { let mut n = 0; if unsafe { WinHttpReadData(self.r.0, b.as_mut_ptr(), b.len().min(1 << 20) as u32, &mut n) } == 0 { Err(fehler()) } else { Ok(n as usize) } } }
/// GitHub leitet Downloads auf einen Speicher um. Dorthin darf der Schlüssel nicht mit, deshalb geht `geheim` nur an die erste Adresse
fn hole(url: &str, koepfe: &str, geheim: &str) -> io::Result<Antwort> {
    let mut u = url.to_owned(); for i in 0..6 { let a = anfrage(&u, &if i == 0 { format!("{koepfe}{geheim}") } else { koepfe.to_owned() })?; if !matches!(a.code, 301 | 302 | 303 | 307 | 308) { return Ok(a) } u = a.ziel().ok_or_else(|| io::Error::other(t!("GitHub antwortet unerwartet")))? } Err(io::Error::other(t!("Zu viele Weiterleitungen")))
}

// ---------- Zugang zum Repo ----------
enum Quelle { Netz(String, String) }
fn quelle(name: &str) -> Result<Quelle, String> { Ok(Quelle::Netz(format!("{}/{REPO}/releases/download/v{VERSION}/{name}", probe().unwrap_or("https://github.com".into())), String::new())) }

// ---------- Laden ----------
fn verbindung(e: io::Error) -> String { match e.raw_os_error() { Some(n) if (12001..12200).contains(&n) => f!("Es gibt keine Verbindung zu GitHub (Fehler {n}). Bist du mit dem Internet verbunden?"), _ => e.to_string() } }
/// Ein Paket ins Lager holen. `Err((Text, noch einmal versuchen?))`
fn eines(t: &Teil, f: &mut fs::File, gezaehlt: &mut u64) -> Result<(), (String, bool)> {
    let platte = |e: io::Error| (f!("Das Paket ließ sich nicht speichern: {e}"), false); let netz = |e: io::Error| (verbindung(e), true);
    let mut da = f.seek(SeekFrom::End(0)).map_err(platte)?; let mut r: Box<dyn Read> = match quelle(&t.name()).map_err(|e| (e, !ZUGANG.load(Relaxed)))? {
        Quelle::Netz(url, geheim) => {
            let mut a = hole(&url, &format!("Accept: application/octet-stream\r\n{}", if da > 0 && da < t.gepackt { format!("Range: bytes={da}-\r\n") } else { String::new() }), &geheim).map_err(netz)?;
            match a.code { 206 if da > 0 => {} 200 => da = 0, 416 => { f.set_len(0).map_err(platte)?; return Err((t!("Der Download beginnt von vorn").into(), true)) } 404 => return Err((f!("Version {VERSION} gibt es auf GitHub nicht mehr. Bitte lade den neuesten Installer herunter."), false)), c => { let _ = a.read(&mut [0; 64]); return Err((f!("GitHub antwortet mit Fehler {c}. Bitte versuch es später noch einmal."), true)) } } Box::new(a)
        }
    };
    f.set_len(da).map_err(platte)?; f.seek(SeekFrom::Start(da)).map_err(platte)?; let mut stelle = |n: u64| { IST.fetch_add(n.wrapping_sub(*gezaehlt), Relaxed); *gezaehlt = n }; stelle(da); let mut b = vec![0u8; 1 << 18];
    loop { let n = r.read(&mut b).map_err(netz)?; if n == 0 { break } da += n as u64; if da > t.gepackt { f.set_len(0).map_err(platte)?; stelle(0); return Err((t!("Der Download ist größer als angekündigt").into(), true)) } f.write_all(&b[..n]).map_err(platte)?; stelle(da) }
    if da < t.gepackt { return Err((t!("Die Verbindung ist abgebrochen. Bitte versuch es noch einmal, es geht an derselben Stelle weiter.").into(), true)) } Ok(())
}
fn paket(t: &Teil, neben: &Path) -> Result<PathBuf, String> {
    let z = lager().join(t.name()); let voll = || { IST.fetch_add(t.gepackt, Relaxed); }; if stimmt(&z, t) { voll(); return Ok(z) } let n = neben.join(t.name()); if stimmt(&n, t) { voll(); return Ok(n) }
    let teil = lager().join(format!("{}.teil", t.name())); let seit = Instant::now(); let mut gezaehlt = 0u64;
    // Lädt gerade ein anderer Installer (oder das Studio) dasselbe Paket, wird darauf gewartet
    let mut f = loop { match fs::OpenOptions::new().read(true).write(true).create(true).share_mode(4).open(&teil) { Ok(f) => break f, Err(e) if e.raw_os_error() == Some(32) && seit.elapsed() < Duration::from_secs(3600) => thread::sleep(Duration::from_millis(500)), Err(e) => return Err(f!("Das Paket ließ sich nicht speichern: {e}")) } if stimmt(&z, t) { voll(); return Ok(z) } };
    if stimmt(&z, t) { voll(); return Ok(z) }
    let mut letzter = String::new(); let mut da = 0; let mut i = 0; while i < 4 {
        match eines(t, &mut f, &mut gezaehlt) {
            Ok(()) => { f.flush().map_err(|e| e.to_string())?; if summe(&mut f).is_ok_and(|s| s == t.summe) { let _ = fs::remove_file(&z); fs::rename(&teil, &z).map_err(|e| e.to_string())?; return Ok(z) } let _ = f.set_len(0); IST.fetch_sub(gezaehlt, Relaxed); gezaehlt = 0; letzter = t!("Der Download ist beschädigt und wurde verworfen. Bitte versuch es noch einmal.").into() }
            Err((e, noch)) => { letzter = e; if !noch { break } }
        }
        if gezaehlt > da + (1 << 20) { i = 0 } da = gezaehlt; i += 1; if i < 4 { thread::sleep(Duration::from_secs(if probe().is_some() { 0 } else { 1 << i })) }        // solange es vorangeht, zählt ein Abbruch nicht als Fehlversuch
    }
    Err(letzter)
}
/// Alle Pakete besorgen, vier gleichzeitig, das größte zuerst
pub fn lade(teile: &[Teil], neben: &Path) -> Result<Vec<PathBuf>, String> {
    ZUGANG.store(false, Relaxed); IST.store(0, Relaxed); GESAMT.store(teile.iter().map(|t| t.gepackt).sum(), Relaxed); if teile.is_empty() { return Ok(vec![]) } LAEDT.store(true, Relaxed);
    fs::create_dir_all(lager()).map_err(|e| f!("Der Zwischenspeicher ließ sich nicht anlegen: {e}"))?;
    // Reste anderer Versionen
    if let Ok(l) = fs::read_dir(lager()) { for d in l.flatten() { let n = d.file_name().to_string_lossy().into_owned(); if n.starts_with("paket-") && !teile.iter().any(|t| n.starts_with(&t.name())) { let _ = fs::remove_file(d.path()); } } }
    let mut reihe: Vec<usize> = (0..teile.len()).collect(); reihe.sort_by_key(|i| std::cmp::Reverse(teile[*i].gepackt)); let dran = AtomicUsize::new(0); let aus = Mutex::new(vec![PathBuf::new(); teile.len()]); let schief: Mutex<Option<String>> = Mutex::new(None);
    thread::scope(|s| for _ in 0..4 { s.spawn(|| loop { let Some(i) = reihe.get(dran.fetch_add(1, Relaxed)) else { return }; if schief.lock().unwrap().is_some() { return } match paket(&teile[*i], neben) { Ok(p) => aus.lock().unwrap()[*i] = p, Err(e) => { schief.lock().unwrap().get_or_insert(e); } } }); });
    LAEDT.store(false, Relaxed); if let Some(e) = schief.into_inner().unwrap() { return Err(e) }
    Ok(aus.into_inner().unwrap())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn pruefsumme() { let p = std::env::temp_dir().join(format!("3ds-summe-{}", std::process::id())); fs::write(&p, "abc").unwrap(); assert_eq!(summe(&mut fs::File::open(&p).unwrap()).unwrap(), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"); fs::remove_file(p).unwrap() }
    /// Echtes GitHub mit Weiterleitung und Teilbereich. Nur von Hand: cargo test -- --ignored
    #[test] #[ignore] fn echtes_github() { let mut a = hole("https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-busybox-64-bit.zip", "Range: bytes=0-999\r\n", "").unwrap(); assert_eq!(a.code, 206); let mut b = vec![]; a.read_to_end(&mut b).unwrap(); assert_eq!(b.len(), 1000); assert_eq!(&b[..2], b"PK") }
}
