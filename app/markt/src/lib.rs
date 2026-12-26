//! MakerWorld-Ansicht von 3D Studio: Chromium als Kindfenster im Fenster der App.
//! Die App schickt Zeilen auf die Eingabe ({"tu":"lage","x","y","b","h"} · weg · url · start · neu · zurueck · vor · ende), hier kommen Meldungen zurück ({"art":"seite"|"stand"|"laedt"|"datei"|"extern"|"fehler", …}).
//! Dieses Programm liest auf den Seiten nichts aus und klickt nichts an. Es hält nur fremde Adressen heraus und legt Downloads in den Download-Ordner.
use cef::{rc::*, *};
use serde_json::{json, Value};
use std::{collections::HashMap, ffi::c_void, io::{BufRead, Write}, path::{Path, PathBuf}, sync::{atomic::{AtomicBool, Ordering}, Mutex, OnceLock}, time::{Duration, Instant}};
use windows_sys::Win32::{Foundation::HWND, UI::{HiDpi::*, Input::KeyboardAndMouse::GetKeyState, WindowsAndMessaging::*}};

struct Start { eltern: isize, url: String, downloads: PathBuf, probe: Option<String> }
static START: OnceLock<Start> = OnceLock::new();
static HAUPT: Mutex<Option<Browser>> = Mutex::new(None);
static OFFEN: Mutex<i32> = Mutex::new(0);
static LINKS: Mutex<Option<HashMap<u32, String>>> = Mutex::new(None);
static LAGE: Mutex<Option<[i32; 4]>> = Mutex::new(None);
static ENDE: AtomicBool = AtomicBool::new(false);

fn melde(v: Value) { let mut o = std::io::stdout().lock(); let _ = writeln!(o, "{v}"); let _ = o.flush(); }
fn t(s: Option<&CefString>) -> String { s.map(|s| s.to_string()).unwrap_or_default() }
fn frei_text(s: &CefStringUserfree) -> String { CefString::from(s).to_string() }

/// Welche Adressen in der Ansicht bleiben: die Seite selbst und ihre Anmeldung. Alles andere öffnet der Standardbrowser.
fn wirt(u: &str) -> &str { let r = u.strip_prefix("https://").unwrap_or(""); let r = &r[..r.find(['/', '?', '#', '\\']).unwrap_or(r.len())]; if r.contains('@') { "" } else { r.split(':').next().unwrap_or("") } }
fn ist_markt(u: &str) -> bool { let w = wirt(u); ["makerworld.com", "makerworld.com.cn", "bambulab.com", "bambulab.cn"].iter().any(|h| w == *h || w.strip_suffix(h).is_some_and(|v| v.ends_with('.'))) }
fn ist_anmeldung(u: &str) -> bool { ["accounts.google.com", "appleid.apple.com", "www.facebook.com", "m.facebook.com"].contains(&wirt(u)) }
fn erlaubt(u: &str, probe: Option<&str>) -> bool { ist_markt(u) || ist_anmeldung(u) || u.starts_with("about:blank") || u.starts_with("about:srcdoc") || u.starts_with("blob:https://") && ist_markt(&u[5..]) || probe.is_some_and(|p| u.starts_with(p)) }
/// Vorhandene Downloads nie überschreiben: „Name (1).3mf“ wie im Browser
fn frei(p: &Path) -> PathBuf {
    if !p.exists() { return p.to_path_buf() }
    let (n, e) = (p.file_stem().unwrap_or_default().to_string_lossy(), p.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default());
    (1..).map(|i| p.with_file_name(format!("{n} ({i}){e}"))).find(|q| !q.exists()).unwrap()
}
/// Vom Server vorgeschlagener Name, nur der letzte Teil und ohne Zeichen, die Windows nicht mag
fn dateiname(n: &str) -> String {
    let n = n.rsplit(['/', '\\']).next().unwrap_or(""); let n: String = n.chars().map(|c| if c.is_control() || "<>:\"|?*".contains(c) { '_' } else { c }).collect(); let n = n.trim_matches([' ', '.']).to_owned(); if n.is_empty() { "Modell".into() } else { n }
}
/// Download-Ordner des Nutzers, auch wenn er ihn verschoben hat
fn downloads(vorgabe: &str) -> PathBuf {
    use windows_sys::Win32::{System::Com::CoTaskMemFree, UI::Shell::{FOLDERID_Downloads, SHGetKnownFolderPath}}; if !vorgabe.is_empty() { return vorgabe.into() }
    unsafe { let mut p = std::ptr::null_mut(); if SHGetKnownFolderPath(&FOLDERID_Downloads, 0, std::ptr::null_mut(), &mut p) == 0 && !p.is_null() { let n = (0..).take_while(|i| *p.add(*i) != 0).count(); let t = String::from_utf16_lossy(std::slice::from_raw_parts(p, n)); CoTaskMemFree(p.cast()); return t.into() } }
    Path::new(&std::env::var("USERPROFILE").unwrap_or_default()).join("Downloads")
}
fn haupt() -> Option<Browser> { HAUPT.lock().unwrap().clone() }
fn fenster(b: &Browser) -> Option<HWND> { b.host().map(|h| h.window_handle().0 as HWND).filter(|h| !h.is_null()) }
fn setze_lage() {
    let Some(h) = haupt().as_ref().and_then(fenster) else { return };
    unsafe { match *LAGE.lock().unwrap() { Some([x, y, b, k]) => { SetWindowPos(h, HWND_TOP, x, y, b.max(1), k.max(1), SWP_SHOWWINDOW | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS); } None => { ShowWindowAsync(h, SW_HIDE); } } }
}

wrap_life_span_handler! {
    struct Leben;
    impl LifeSpanHandler {
        fn on_before_popup(&self, browser: Option<&mut Browser>, _frame: Option<&mut Frame>, _popup_id: ::std::os::raw::c_int, target_url: Option<&CefString>, _target_frame_name: Option<&CefString>, _target_disposition: WindowOpenDisposition, user_gesture: ::std::os::raw::c_int, _popup_features: Option<&PopupFeatures>, _window_info: Option<&mut WindowInfo>, _client: Option<&mut Option<Client>>, _settings: Option<&mut BrowserSettings>, _extra_info: Option<&mut Option<DictionaryValue>>, _no_javascript_access: Option<&mut ::std::os::raw::c_int>) -> ::std::os::raw::c_int {
            let u = t(target_url); if ist_anmeldung(&u) { return 0 }                                                   // Anmeldefenster von Google, Apple und Facebook
            if erlaubt(&u, START.get().and_then(|s| s.probe.as_deref())) && !u.starts_with("about:") { if let Some(f) = browser.and_then(|b| b.main_frame()) { f.load_url(target_url) } } else if user_gesture != 0 { melde(json!({"art": "extern", "url": u})) } 1
        }
        fn on_after_created(&self, browser: Option<&mut Browser>) {
            let Some(b) = browser else { return }; *OFFEN.lock().unwrap() += 1; if b.is_popup() == 0 { *HAUPT.lock().unwrap() = Some(b.clone()); setze_lage(); if let Some(h) = b.host() { h.set_focus(1) } }
        }
        fn on_before_close(&self, browser: Option<&mut Browser>) { if browser.is_some_and(|b| b.is_popup() == 0) { *HAUPT.lock().unwrap() = None } *OFFEN.lock().unwrap() -= 1 }
    }
}
wrap_request_handler! {
    struct Wege;
    impl RequestHandler {
        fn on_before_browse(&self, browser: Option<&mut Browser>, frame: Option<&mut Frame>, request: Option<&mut Request>, user_gesture: ::std::os::raw::c_int, _is_redirect: ::std::os::raw::c_int) -> ::std::os::raw::c_int {
            let Some(r) = request else { return 0 }; let u = frei_text(&r.url());
            if u.starts_with("bambustudio") { if user_gesture != 0 { melde(json!({"art": "extern", "url": u})) } return 1 }                                             // Knopf „In Bambu Studio öffnen“: die App fragt nach
            if frame.is_some_and(|f| f.is_main() == 0) || erlaubt(&u, START.get().and_then(|s| s.probe.as_deref())) { return 0 }
            if browser.is_some_and(|b| b.is_popup() == 0) || user_gesture != 0 { melde(json!({"art": "extern", "url": u})) } 1
        }
        fn on_render_process_terminated(&self, browser: Option<&mut Browser>, _status: TerminationStatus, _error_code: ::std::os::raw::c_int, _error_string: Option<&CefString>) { melde(json!({"art": "fehler", "text": "Die Seite ist abgestürzt und wird neu geladen"})); if let Some(b) = browser { b.reload() } }
    }
}
wrap_load_handler! {
    struct Laden;
    impl LoadHandler {
        fn on_loading_state_change(&self, browser: Option<&mut Browser>, is_loading: ::std::os::raw::c_int, can_go_back: ::std::os::raw::c_int, can_go_forward: ::std::os::raw::c_int) { if browser.is_some_and(|b| b.is_popup() == 0) { melde(json!({"art": "stand", "laedt": is_loading != 0, "zurueck": can_go_back != 0, "vor": can_go_forward != 0})) } }
        fn on_load_error(&self, browser: Option<&mut Browser>, frame: Option<&mut Frame>, error_code: Errorcode, error_text: Option<&CefString>, _failed_url: Option<&CefString>) {
            if frame.is_some_and(|f| f.is_main() != 0) && browser.is_some_and(|b| b.is_popup() == 0) && error_code != Errorcode::ABORTED { melde(json!({"art": "fehler", "text": format!("Die Seite lädt nicht ({})", t(error_text))})) }
        }
    }
}
wrap_display_handler! {
    struct Anzeige;
    impl DisplayHandler {
        fn on_address_change(&self, browser: Option<&mut Browser>, frame: Option<&mut Frame>, url: Option<&CefString>) { if frame.is_some_and(|f| f.is_main() != 0) && browser.is_some_and(|b| b.is_popup() == 0) { melde(json!({"art": "seite", "url": t(url)})) } }
    }
}
wrap_download_handler! {
    struct Dateien;
    impl DownloadHandler {
        fn can_download(&self, _browser: Option<&mut Browser>, _url: Option<&CefString>, _request_method: Option<&CefString>) -> ::std::os::raw::c_int { 1 }
        fn on_before_download(&self, _browser: Option<&mut Browser>, download_item: Option<&mut DownloadItem>, suggested_name: Option<&CefString>, callback: Option<&mut BeforeDownloadCallback>) -> ::std::os::raw::c_int {
            let (Some(d), Some(c), Some(s)) = (download_item, callback, START.get()) else { return 1 };
            // Welche Modellseite beim Klick auf „Download“ offen war, merkt sich das Projekt als Link
            let seite = haupt().and_then(|b| b.main_frame()).map(|f| frei_text(&f.url())).unwrap_or_default(); LINKS.lock().unwrap().get_or_insert_default().insert(d.id(), seite);
            let ziel = frei(&s.downloads.join(dateiname(&t(suggested_name)))); melde(json!({"art": "laedt", "name": ziel.file_name().unwrap_or_default().to_string_lossy()})); c.cont(Some(&CefString::from(ziel.to_string_lossy().as_ref())), 0); 1
        }
        fn on_download_updated(&self, _browser: Option<&mut Browser>, download_item: Option<&mut DownloadItem>, _callback: Option<&mut DownloadItemCallback>) {
            let Some(d) = download_item else { return }; let ok = d.is_complete() != 0; if !ok && d.is_canceled() == 0 && d.is_interrupted() == 0 { return }
            if let Some(l) = LINKS.lock().unwrap().get_or_insert_default().remove(&d.id()) { melde(json!({"art": "datei", "pfad": frei_text(&d.full_path()), "link": l, "gut": ok})) }
        }
    }
}
wrap_keyboard_handler! {
    struct Tasten;
    impl KeyboardHandler {
        fn on_pre_key_event(&self, browser: Option<&mut Browser>, event: Option<&KeyEvent>, _os_event: Option<&mut sys::MSG>, _is_keyboard_shortcut: Option<&mut ::std::os::raw::c_int>) -> ::std::os::raw::c_int {
            let (Some(b), Some(e)) = (browser, event) else { return 0 }; if e.type_ != KeyEventType::RAWKEYDOWN { return 0 } let halt = |k: i32| unsafe { GetKeyState(k) < 0 }; let (strg, alt) = (halt(0x11), halt(0x12) && !halt(0x11)); let zoom = |k| { if let Some(h) = b.host() { h.zoom(k) } 1 };
            match e.windows_key_code { 0x74 => { b.reload(); 1 } 0x52 if strg => { b.reload(); 1 } 0x25 if alt => { b.go_back(); 1 } 0x27 if alt => { b.go_forward(); 1 } 0xBB | 0x6B if strg => zoom(ZoomCommand::IN), 0xBD | 0x6D if strg => zoom(ZoomCommand::OUT), 0x30 | 0x60 if strg => zoom(ZoomCommand::RESET), _ => 0 }
        }
    }
}
wrap_client! {
    struct Kunde;
    impl Client {
        fn life_span_handler(&self) -> Option<LifeSpanHandler> { Some(Leben::new()) }
        fn request_handler(&self) -> Option<RequestHandler> { Some(Wege::new()) }
        fn load_handler(&self) -> Option<LoadHandler> { Some(Laden::new()) }
        fn display_handler(&self) -> Option<DisplayHandler> { Some(Anzeige::new()) }
        fn download_handler(&self) -> Option<DownloadHandler> { Some(Dateien::new()) }
        fn keyboard_handler(&self) -> Option<KeyboardHandler> { Some(Tasten::new()) }
    }
}
wrap_browser_process_handler! {
    struct Ablauf;
    impl BrowserProcessHandler {
        fn on_context_initialized(&self) {
            let Some(s) = START.get() else { return }; let [x, y, b, h] = LAGE.lock().unwrap().unwrap_or([0, 0, 800, 600]);
            let mut w = WindowInfo::default().set_as_child(sys::HWND(s.eltern as *mut _), &Rect { x, y, width: b, height: h }); w.runtime_style = RuntimeStyle::ALLOY;
            if browser_host_create_browser(Some(&w), Some(&mut Kunde::new()), Some(&CefString::from(s.url.as_str())), Some(&BrowserSettings::default()), None, None) == 0 { melde(json!({"art": "fehler", "text": "Chromium konnte kein Fenster öffnen"})) }
        }
        fn on_already_running_app_relaunch(&self, _command_line: Option<&mut CommandLine>, _current_directory: Option<&CefString>) -> ::std::os::raw::c_int { 1 }
    }
}
wrap_app! {
    struct Programm;
    impl App {
        fn on_before_command_line_processing(&self, _process_type: Option<&CefString>, command_line: Option<&mut CommandLine>) { if let Some(c) = command_line { for s in ["disable-background-networking", "disable-extensions", "disable-component-update", "no-default-browser-check", "no-first-run"] { c.append_switch(Some(&CefString::from(s))) } } }
        fn browser_process_handler(&self) -> Option<BrowserProcessHandler> { Some(Ablauf::new()) }
    }
}

fn befehl(v: &Value) {
    let z = |k: &str| v[k].as_i64().unwrap_or(0) as i32; let b = haupt();
    match (v["tu"].as_str().unwrap_or(""), b) {
        ("lage", b) => { *LAGE.lock().unwrap() = Some([z("x"), z("y"), z("b"), z("h")]); setze_lage(); if let Some(h) = b.and_then(|b| b.host()) { h.notify_move_or_resize_started(); if v["fokus"] == true { h.set_focus(1) } } }
        ("weg", _) => { *LAGE.lock().unwrap() = None; setze_lage() }
        ("url", Some(b)) => { let u = v["url"].as_str().unwrap_or(""); if erlaubt(u, START.get().and_then(|s| s.probe.as_deref())) { if let Some(f) = b.main_frame() { f.load_url(Some(&CefString::from(u))) } } }
        ("neu", Some(b)) => b.reload(), ("zurueck", Some(b)) => b.go_back(), ("vor", Some(b)) => b.go_forward(), _ => {}
    }
}
/// Ruft bootstrap.exe auf, in jedem Prozess von Chromium. sandbox reicht die Sandbox-Angaben weiter.
#[no_mangle]
pub unsafe extern "C" fn RunWinMain(_h: *mut c_void, _z: *const u16, _n: i32, sandbox: *mut c_void, _v: *mut c_void) -> i32 {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    api_hash(sys::CEF_API_VERSION_LAST, 0); let a = args::Args::new(); let mut app = Programm::new();
    let r = execute_process(Some(a.as_main_args()), Some(&mut app), sandbox.cast()); if r >= 0 { return r }
    let mut zeilen = std::io::stdin().lock().lines(); let mut erste = String::new(); if let Some(Ok(z)) = zeilen.next() { erste = z } let v: Value = serde_json::from_str(&erste).unwrap_or_default(); let txt = |k: &str| v[k].as_str().unwrap_or("").to_owned();
    let (eltern, profil) = (v["hwnd"].as_i64().unwrap_or(0) as isize, txt("profil")); if eltern == 0 || profil.is_empty() { return 2 }
    let z = |k: &str| v[k].as_i64().unwrap_or(0) as i32; *LAGE.lock().unwrap() = Some([z("x"), z("y"), z("b"), z("h")]);
    let probe = Some(txt("probe")).filter(|p| p.starts_with("http://127.0.0.1:")); let _ = START.set(Start { eltern, url: txt("url"), downloads: downloads(&txt("downloads")), probe });
    let e = Settings { multi_threaded_message_loop: 1, command_line_args_disabled: 1, root_cache_path: CefString::from(profil.as_str()), cache_path: CefString::from(format!("{profil}\\Seite").as_str()), persist_session_cookies: 1, locale: CefString::from("de"), accept_language_list: CefString::from("de-DE,de,en-US,en"), log_file: CefString::from(format!("{profil}\\chromium.log").as_str()), log_severity: LogSeverity::ERROR, background_color: 0xFFFFFFFF, ..Default::default() };
    if initialize(Some(a.as_main_args()), Some(&e), Some(&mut app), sandbox.cast()) == 0 { melde(json!({"art": "fehler", "text": "Chromium ist nicht gestartet"})); return 3 }
    for z in zeilen { let Ok(z) = z else { break }; let Ok(v) = serde_json::from_str::<Value>(&z) else { continue }; if v["tu"] == "ende" { break } befehl(&v) }
    // Eingabe zu (App beendet oder abgestürzt): Seite schließen, Anmeldung sichern, gehen
    ENDE.store(true, Ordering::Relaxed); if let Some(h) = haupt().and_then(|b| b.host()) { h.close_browser(1) } let ab = Instant::now(); while *OFFEN.lock().unwrap() > 0 && ab.elapsed() < Duration::from_secs(4) { std::thread::sleep(Duration::from_millis(30)) }
    shutdown(); 0
}

#[cfg(test)]
mod test {
    use super::*;
    #[test] fn adressen() {
        for u in ["https://makerworld.com/de/models/1", "https://www.makerworld.com", "https://bambulab.com/x", "https://eu.bambulab.com/", "https://accounts.google.com/o/oauth2"] { assert!(erlaubt(u, None), "{u}") }
        for u in ["http://makerworld.com/", "https://makerworld.com.boese.de/", "https://boesemakerworld.com/", "https://makerworld.com@boese.de/", "https://boese.de/?https://makerworld.com/", "https://boese.de\\.makerworld.com/", "file:///C:/x", "javascript:1", "http://127.0.0.1:8401/", "blob:https://boese.de/1", "chrome://settings", "data:text/html,x"] { assert!(!erlaubt(u, None), "{u}") }
        assert!(erlaubt("http://127.0.0.1:8401/x", Some("http://127.0.0.1:8401/")));
    }
    #[test] fn namen() { for (a, b) in [("Teil.3mf", "Teil.3mf"), ("..\\..\\Autostart\\x.exe", "x.exe"), ("a/b:c?.stl", "b_c_.stl"), ("..", "Modell"), ("x.stl. ", "x.stl")] { assert_eq!(dateiname(a), b) } }
}
