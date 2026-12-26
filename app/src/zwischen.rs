//! Dateien aus der Windows-Zwischenablage. egui meldet beim Einfügen nur Text und Bilder. Kopierte Dateien gehen dort verloren, deshalb schaut das Studio bei Strg+V selbst nach
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};

static EINFUEGEN: AtomicBool = AtomicBool::new(false);
/// Wurde seit dem letzten Bild Strg+V oder Umschalt+Einfg gedrückt?
pub fn gedrueckt() -> bool { EINFUEGEN.swap(false, Relaxed) }
#[repr(C)] struct Msg { fenster: isize, art: u32, w: usize, l: isize }
/// Sieht jede Fenstermeldung, bevor winit sie bekommt
pub fn mithoeren(m: *const std::ffi::c_void) -> bool {
    #[link(name = "user32")] extern "system" { fn GetKeyState(k: i32) -> i16; }
    let m = unsafe { &*(m as *const Msg) }; let unten = |k| unsafe { GetKeyState(k) } < 0;
    if m.art == 0x100 && (m.w == 0x56 && unten(0x11) && !unten(0x12) || m.w == 0x2D && unten(0x10)) { EINFUEGEN.store(true, Relaxed) } false
}
pub fn dateien() -> Vec<String> { arboard::Clipboard::new().and_then(|mut c| c.get().file_list()).unwrap_or_default().into_iter().map(|p| p.to_string_lossy().into_owned()).collect() }
