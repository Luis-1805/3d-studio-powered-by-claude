//! 3D Studio Powered by Claude als Windows-Programm: eigenes Fenster (WebView2), startet den Python-Kern unsichtbar und hält ihn am Leben.
//! Der Reiter „MakerWorld“ ist die echte Webseite in einer zweiten, unabhängigen Ansicht. Die App führt dort kein Skript aus (außer Seite vor und zurück), liest nichts aus und klickt nichts an.
//! Aufruf: "3D Studio Powered by Claude.exe" [--port 8387] [--daten <Ordner>] [--testzugang [9387]]
#![windows_subsystem = "windows"]
use std::{
    ffi::OsStr, fs, io::{Read, Write}, net::{SocketAddr, TcpStream}, os::windows::{ffi::OsStrExt, process::CommandExt},
    collections::HashMap, path::{Path, PathBuf}, process::Command, sync::atomic::{AtomicBool, Ordering}, thread, time::{Duration, Instant},
};
use tao::{
    dpi::{PhysicalPosition, PhysicalSize}, event::{Event, WindowEvent}, event_loop::{ControlFlow, EventLoopBuilder},
    platform::windows::IconExtWindows, window::{Icon, WindowBuilder},
};
use wry::{NewWindowResponse, Rect, WebContext, WebView, WebViewBuilder, WebViewBuilderExtWindows};

#[link(name = "kernel32")]
extern "system" {
    fn CreateMutexW(a: *const u8, eigen: i32, name: *const u16) -> isize;
    fn CloseHandle(h: isize) -> i32;
    fn GetLastError() -> u32;
}
#[link(name = "user32")]
extern "system" {
    fn FindWindowW(klasse: *const u16, titel: *const u16) -> isize;
    fn ShowWindow(w: isize, wie: i32) -> i32;
    fn IsIconic(w: isize) -> i32;
    fn SetForegroundWindow(w: isize) -> i32;
}
#[link(name = "shell32")]
extern "system" {
    fn ShellExecuteW(w: isize, tat: *const u16, datei: *const u16, arg: *const u16, ort: *const u16, wie: i32) -> isize;
}
const NAME: &str = "3D Studio Powered by Claude";
fn weit(t: &str) -> Vec<u16> { OsStr::new(t).encode_wide().chain([0]).collect() }

enum Nachricht { Markt(String), MarktZu(String), LadeStart(PathBuf), LadeEnde(Option<PathBuf>, bool), Bereit, Fehler(String), Schliessen, Lebt, NochOffen, Testzugang, Nochmal }
static ENDE: AtomicBool = AtomicBool::new(false);
const OHNE_FENSTER: u32 = 0x0800_0000;

/// Antwortet auf dem Port wirklich das Studio?
fn laeuft(port: u16) -> bool {
    let ort = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut s) = TcpStream::connect_timeout(&ort, Duration::from_millis(400)) else { return false };
    let _ = s.set_read_timeout(Some(Duration::from_secs(3)));
    if write!(s, "GET / HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n").is_err() { return false }
    let mut b = Vec::new();
    let _ = s.take(4000).read_to_end(&mut b);
    String::from_utf8_lossy(&b).contains("<title>3D Studio Powered by Claude")
}
fn python() -> Option<PathBuf> {
    // Der Installer bringt ein eigenes Python mit
    if let Some(p) = std::env::current_exe().ok().and_then(|e| Some(e.parent()?.join("python").join("pythonw.exe"))).filter(|p| p.is_file()) { return Some(p) }
    let mut l: Vec<PathBuf> = std::env::var_os("PATH").map(|p| std::env::split_paths(&p).collect()).unwrap_or_default();
    l.retain(|p| !p.to_string_lossy().contains("WindowsApps")); // dort liegt nur der Verweis auf den Store
    if let Some(p) = std::env::var_os("LOCALAPPDATA") {
        let mut v: Vec<PathBuf> = fs::read_dir(Path::new(&p).join("Programs").join("Python")).into_iter().flatten().flatten().map(|e| e.path()).collect();
        v.sort(); v.reverse(); l.extend(v);
    }
    l.into_iter().map(|p| p.join("pythonw.exe")).find(|p| p.is_file())
}
struct Kern { port: u16, daten: Option<String>, ordner: PathBuf }
impl Kern {
    fn starte(&self) -> Result<(), String> {
        if !self.ordner.join("server.py").is_file() { return Err("Neben der App fehlt die Datei server.py. Die App muss in ihrem Programmordner liegen.".into()) }
        let p = python().ok_or("Python wurde auf diesem PC nicht gefunden. Das Studio braucht es zum Rechnen der Modelle.")?;
        let eigen = p.starts_with(&self.ordner);
        let mut c = Command::new(p);
        if eigen { c.env("PYTHONNOUSERSITE", "1").env_remove("PYTHONHOME").env_remove("PYTHONPATH"); }
        c.args(["server.py", "--begleiter", "--port", &self.port.to_string()]).current_dir(&self.ordner).creation_flags(OHNE_FENSTER);
        if let Some(d) = &self.daten { c.args(["--daten", d]); }
        c.spawn().map(|_| ()).map_err(|e| format!("Der Kern ließ sich nicht starten: {e}"))
    }
    /// Startet den Kern, falls er nicht schon läuft, und wartet auf ihn.
    fn bereit(&self) -> Result<(), String> {
        if laeuft(self.port) { return Ok(()) }
        self.starte()?;
        let t = Instant::now();
        while t.elapsed() < Duration::from_secs(60) { if laeuft(self.port) { return Ok(()) } thread::sleep(Duration::from_millis(150)); }
        Err("Der Kern antwortet nicht. Einzelheiten stehen in der Datei _cache\\protokoll.txt im Projektordner.".into())
    }
}
fn im_browser(url: &str) {
    if url.starts_with("https://") || url.starts_with("http://") { unsafe { ShellExecuteW(0, weit("open").as_ptr(), weit(url).as_ptr(), std::ptr::null(), std::ptr::null(), 1); } }
}
const MARKT: &str = "https://makerworld.com/";
/// Welche Adressen in der MakerWorld-Ansicht bleiben: die Seite selbst und ihre Anmeldung. Alles andere öffnet der Standardbrowser.
fn wirt(u: &str) -> &str { let r = u.strip_prefix("https://").unwrap_or(""); let r = &r[..r.find(['/', '?', '#']).unwrap_or(r.len())]; if r.contains('@') { "" } else { r.split(':').next().unwrap_or("") } }
fn ist_markt(u: &str) -> bool { let w = wirt(u); ["makerworld.com", "makerworld.com.cn", "bambulab.com", "bambulab.cn"].iter().any(|h| w == *h || w.strip_suffix(h).is_some_and(|v| v.ends_with('.'))) }
/// Vorhandene Downloads nie überschreiben: „Name (1).3mf“ wie im Browser
fn frei(p: &Path) -> PathBuf {
    if !p.exists() { return p.to_path_buf() }
    let (n, e) = (p.file_stem().unwrap_or_default().to_string_lossy(), p.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default());
    (1..).map(|i| p.with_file_name(format!("{n} ({i}){e}"))).find(|q| !q.exists()).unwrap()
}
fn ist_anmeldung(u: &str) -> bool { ["accounts.google.com", "appleid.apple.com", "www.facebook.com", "m.facebook.com"].contains(&wirt(u)) }
fn seite(text: &str, fehler: bool) -> String {
    let t = text.replace('&', "&amp;").replace('<', "&lt;");
    let k = if fehler { "<button onclick=\"ipc.postMessage('nochmal')\">Nochmal versuchen</button>" } else { "<i></i>" };
    format!("<!DOCTYPE html><meta charset=utf-8><style>:root{{color-scheme:light dark}}body{{margin:0;height:100vh;display:grid;place-content:center;justify-items:center;gap:18px;font:15px 'Segoe UI';background:light-dark(#f5f4ed,#262624);color:light-dark(#3a3833,#e8e6dc)}}h1{{font:500 30px Georgia;margin:0}}p{{margin:0;max-width:460px;text-align:center}}i{{width:150px;height:3px;border-radius:2px;background:linear-gradient(90deg,transparent,#1f6f74,transparent);background-size:200%;animation:l 1.2s linear infinite}}@keyframes l{{from{{background-position:200%}}to{{background-position:0}}}}button{{font:inherit;padding:8px 16px;border-radius:8px;border:0;background:#1f6f74;color:#fff}}</style><h1>3D Studio</h1><small>Powered by Claude</small><p>{t}</p>{k}")
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let wert = |k: &str| a.iter().position(|x| x == k).and_then(|i| a.get(i + 1)).filter(|x| !x.starts_with("--")).cloned();
    let port: u16 = wert("--port").and_then(|p| p.parse().ok()).unwrap_or(8387);
    // Nur auf ausdrücklichen Wunsch: Fernsteuerung für Tests, erreichbar allein von diesem PC (app/steuern.py)
    let test: Option<u16> = a.iter().any(|x| x == "--testzugang").then(|| wert("--testzugang").and_then(|p| p.parse().ok()).unwrap_or(9387));
    let titel = match (test, port) { (Some(_), _) => format!("{NAME} (Testzugang offen)"), (_, 8387) => NAME.into(), _ => format!("{NAME} ({port})") };
    // Nur ein Fenster je Port: ein zweiter Start holt das offene nach vorn
    let name = weit(&format!("3D-Studio-PbC-{port}"));
    let mut sperre = 0;
    for _ in 0..if a.iter().any(|x| x == "--neustart") { 40 } else { 1 } {
        sperre = unsafe { CreateMutexW(std::ptr::null(), 1, name.as_ptr()) };
        if unsafe { GetLastError() } != 183 { break }
        unsafe { CloseHandle(sperre); } sperre = 0; thread::sleep(Duration::from_millis(150));
    }
    if sperre == 0 {
        for t in [titel.clone(), NAME.into(), format!("{NAME} (Testzugang offen)")] {
            let w = unsafe { FindWindowW(std::ptr::null(), weit(&t).as_ptr()) };
            if w != 0 { unsafe { if IsIconic(w) != 0 { ShowWindow(w, 9); } SetForegroundWindow(w); } break }
        }
        return;
    }
    let exe = std::env::current_exe().unwrap_or_default();
    let ordner = exe.parent().unwrap_or(Path::new(".")).to_path_buf();
    let eigen = PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap_or_default()).join("3D-Studio-PbC");
    let _ = fs::create_dir_all(&eigen);
    let merk = eigen.join("fenster.txt");

    let schleife = EventLoopBuilder::<Nachricht>::with_user_event().build();
    let mut b = WindowBuilder::new().with_title(&titel).with_min_inner_size(tao::dpi::LogicalSize::new(760.0, 520.0)).with_inner_size(tao::dpi::LogicalSize::new(1500.0, 950.0)).with_window_icon(Icon::from_resource(1, None).ok());
    // Lage vom letzten Mal, sofern der Bildschirm noch da ist
    let z: Vec<i32> = fs::read_to_string(&merk).unwrap_or_default().split_whitespace().filter_map(|x| x.parse().ok()).collect();
    if let [x, y, br, h, voll] = z[..] {
        let da = schleife.available_monitors().any(|m| { let (p, g) = (m.position(), m.size()); x + br / 2 >= p.x && x + br / 2 < p.x + g.width as i32 && y + 20 >= p.y && y + 20 < p.y + g.height as i32 });
        if da && br > 300 && h > 200 { b = b.with_position(PhysicalPosition::new(x, y)).with_inner_size(PhysicalSize::new(br as u32, h as u32)).with_maximized(voll == 1); }
    }
    let fenster = b.build(&schleife).expect("Fenster");
    let mut lage = (fenster.outer_position().unwrap_or_default(), fenster.inner_size());

    let url = format!("http://127.0.0.1:{port}/");
    let mut kontext = WebContext::new(Some(eigen.join(if test.is_some() { "webview-test" } else { "webview" })));
    let mut arg = "--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection".to_string();
    if let Some(p) = test { arg += &format!(" --remote-debugging-port={p}"); }
    let (post, heim) = (schleife.create_proxy(), url.clone());
    let web = WebViewBuilder::new_with_web_context(&mut kontext)
        .with_html(seite("Wird gestartet …", false)).with_additional_browser_args(arg).with_devtools(test.is_some()).with_hotkeys_zoom(true)
        .with_initialization_script(format!("window.studioApp={{test:{},markt:true}}", test.unwrap_or(0)))
        .with_ipc_handler(move |r| { let _ = post.send_event(match r.body().as_str() { "schliessen" => Nachricht::Schliessen, "lebt" => Nachricht::Lebt, "offen" => Nachricht::NochOffen, "testzugang" => Nachricht::Testzugang, "nochmal" => Nachricht::Nochmal, t => match t.strip_prefix("markt ") { Some(t) => Nachricht::Markt(t.into()), None => return } }); })
        .with_navigation_handler(move |u| { let ok = u.starts_with(&heim) || u.starts_with("about:") || u.starts_with("data:"); if !ok { im_browser(&u) } ok })
        .with_new_window_req_handler(|u, _| { im_browser(&u); NewWindowResponse::Deny })
        .build(&fenster);
    let web = match web { Ok(w) => w, Err(_) => { im_browser("https://developer.microsoft.com/microsoft-edge/webview2/"); return } };

    // MakerWorld: eigenes Profil und eigener Browserprozess, damit der Testzugang dort nicht hinkommt. --marktseite nur für Tests mit einer Seite auf diesem PC
    let probe = wert("--marktseite").filter(|u| u.starts_with("http://127.0.0.1:"));
    let mut mk_kontext = WebContext::new(Some(eigen.join(if test.is_some() { "makerworld-test" } else { "makerworld" })));
    let mk_post = schleife.create_proxy();
    let (mut markt, mut mk_ziel): (Option<WebView>, String) = (None, probe.clone().unwrap_or(MARKT.into()));
    let mk_start = mk_ziel.clone();
    let mut mk_links: HashMap<PathBuf, String> = HashMap::new();

    // Kern starten, dann alle 4 Sekunden nachsehen und ihn bei einem Absturz neu starten
    let kern = std::sync::Arc::new(Kern { port, daten: wert("--daten"), ordner });
    let los = { let post = schleife.create_proxy(); move |k: std::sync::Arc<Kern>| { let post = post.clone(); thread::spawn(move || { let _ = post.send_event(match k.bereit() { Ok(()) => Nachricht::Bereit, Err(e) => Nachricht::Fehler(e) }); }); } };
    los(kern.clone());
    let (mut wache, mut warte): (bool, Option<Instant>) = (false, None);
    schleife.run(move |e, _, c| {
        *c = match warte { Some(t) => ControlFlow::WaitUntil(t), None => ControlFlow::Wait };
        let mut zu = false;
        match e {
            Event::UserEvent(n) => match n {
                Nachricht::Bereit => {
                    let _ = web.load_url(&url);
                    if !wache { wache = true; let k = kern.clone(); thread::spawn(move || loop { thread::sleep(Duration::from_secs(4)); if ENDE.load(Ordering::Relaxed) { return } if !laeuft(k.port) { thread::sleep(Duration::from_secs(2)); if !ENDE.load(Ordering::Relaxed) && !laeuft(k.port) { let _ = k.bereit(); } } }); }
                }
                Nachricht::Markt(t) => {
                    let (was, rest) = t.split_once(' ').unwrap_or((&t, ""));
                    match (was, &markt) {
                        ("zeig", _) => {
                            let z: Vec<i32> = rest.split(' ').filter_map(|x| x.parse().ok()).collect();
                            if let [x, y, br, h] = z[..] {
                                let r = Rect { position: wry::dpi::PhysicalPosition::new(x, y).into(), size: wry::dpi::PhysicalSize::new(br.max(1) as u32, h.max(1) as u32).into() };
                                if let Some(m) = &markt { let _ = m.set_bounds(r); let _ = m.set_visible(true); let _ = m.focus(); }
                                else {
                                    let (p1, p2, p3, p4) = (mk_post.clone(), mk_post.clone(), mk_post.clone(), probe.clone());
                                    markt = WebViewBuilder::new_with_web_context(&mut mk_kontext).with_bounds(r).with_url(&mk_ziel).with_hotkeys_zoom(true)
                                        .with_additional_browser_args("--disable-features=msWebOOUI,msPdfOOUI")
                                        .with_navigation_handler(move |u| {
                                            // bambustudio: ist der Knopf „In Bambu Studio öffnen“ der Seite, danach fragt Windows selbst nach
                                            let ok = ist_markt(&u) || ist_anmeldung(&u) || u.starts_with("about:") || u.starts_with("blob:") || u.starts_with("bambustudio") || p4.as_ref().is_some_and(|p| u.starts_with(p.as_str()));
                                            if !ok { im_browser(&u) } ok
                                        })
                                        .with_new_window_req_handler(move |u, _| { if ist_anmeldung(&u) { return NewWindowResponse::Allow } if ist_markt(&u) { let _ = p1.send_event(Nachricht::MarktZu(u)); } else { im_browser(&u) } NewWindowResponse::Deny })
                                        .with_download_started_handler(move |_, p| { *p = frei(p); let _ = p2.send_event(Nachricht::LadeStart(p.clone())); true })
                                        .with_download_completed_handler(move |_, p, ok| { let _ = p3.send_event(Nachricht::LadeEnde(p, ok)); })
                                        .build_as_child(&fenster).ok();
                                }
                            }
                        }
                        ("weg", Some(m)) => { let _ = m.set_visible(false); let _ = web.focus(); }
                        ("url", _) if ist_markt(rest) => if let Some(m) = &markt { let _ = m.load_url(rest); } else { mk_ziel = rest.into() },
                        ("start", Some(m)) => { let _ = m.load_url(&mk_start); }
                        ("neu", Some(m)) => { let _ = m.reload(); }
                        ("zurueck", Some(m)) => { let _ = m.evaluate_script("history.back()"); }
                        ("vor", Some(m)) => { let _ = m.evaluate_script("history.forward()"); }
                        ("browser", Some(m)) => im_browser(&m.url().unwrap_or_default()),
                        _ => {}
                    }
                }
                Nachricht::MarktZu(u) => if let Some(m) = &markt { let _ = m.load_url(&u); },
                // Welche Modellseite beim Klick auf „Download“ offen war, merkt sich das Projekt als Link
                Nachricht::LadeStart(p) => { mk_links.insert(p, markt.as_ref().and_then(|m| m.url().ok()).unwrap_or_default()); }
                Nachricht::LadeEnde(p, ok) => if let Some(p) = p { let l = mk_links.remove(&p).unwrap_or_default(); let _ = web.evaluate_script(&format!("window.marktDatei?.({:?},{l:?},{ok})", p.to_string_lossy())); },
                Nachricht::Fehler(t) => { let _ = web.load_html(&seite(&t, true)); }
                Nachricht::Nochmal => { let _ = web.load_html(&seite("Wird gestartet …", false)); los(kern.clone()); }
                Nachricht::Lebt | Nachricht::NochOffen => warte = None,       // die Oberfläche kümmert sich, z. B. mit einer Rückfrage
                Nachricht::Schliessen => zu = true,
                Nachricht::Testzugang => {
                    ENDE.store(true, Ordering::Relaxed);
                    let mut n: Vec<String> = Vec::new(); let mut i = 0;
                    while i < a.len() { if a[i] == "--testzugang" { if a.get(i + 1).is_some_and(|x| !x.starts_with("--")) { i += 1 } } else if a[i] != "--neustart" { n.push(a[i].clone()) } i += 1 }
                    if test.is_none() { n.push("--testzugang".into()) }
                    n.push("--neustart".into());
                    let _ = Command::new(&exe).args(n).spawn(); zu = true;
                }
            },
            Event::WindowEvent { event, .. } => match event {
                WindowEvent::CloseRequested => {
                    // Erst die Oberfläche fragen (ungespeicherte Änderungen). Antwortet sie nicht, nach 3 Sekunden trotzdem schließen
                    if warte.is_none() { let _ = web.evaluate_script("window.appSchliessen?(ipc.postMessage('lebt'),appSchliessen()):ipc.postMessage('schliessen')"); warte = Some(Instant::now() + Duration::from_secs(3)); }
                }
                WindowEvent::Moved(p) => if !fenster.is_maximized() && !fenster.is_minimized() { lage.0 = p },
                WindowEvent::Resized(g) => if !fenster.is_maximized() && !fenster.is_minimized() { lage.1 = g },
                _ => {}
            },
            _ => {}
        }
        if let Some(t) = warte { if Instant::now() >= t { zu = true } else { *c = ControlFlow::WaitUntil(t) } }
        if zu {
            ENDE.store(true, Ordering::Relaxed);
            let _ = fs::write(&merk, format!("{} {} {} {} {}", lage.0.x, lage.0.y, lage.1.width, lage.1.height, fenster.is_maximized() as i32));
            *c = ControlFlow::Exit;
        }
    });
}
