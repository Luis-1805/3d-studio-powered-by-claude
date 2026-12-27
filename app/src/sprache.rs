//! Sprache der Oberfläche: Deutsch oder Englisch, umschaltbar im laufenden Betrieb. Texte stehen auf Deutsch im Quelltext, Englisch in daten/en.json
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
static EN: AtomicBool = AtomicBool::new(false);
#[link(name = "kernel32")] extern "system" { fn GetUserDefaultUILanguage() -> u16; }
pub fn en() -> bool { EN.load(Relaxed) }
pub fn kuerzel() -> &'static str { if en() { "en" } else { "de" } }
/// Trennzeichen zwischen Ganzen und Nachkommastellen
pub fn komma() -> char { if en() { '.' } else { ',' } }
fn datei(ordner: &std::path::Path) -> std::path::PathBuf { ordner.join("sprache.txt") }
/// Beim ersten Mal die Sprache von Windows (Deutsch bei deutschem Windows, sonst Englisch). Wer das Studio schon vor der Umschaltung hatte, behält Deutsch
fn englisch(env: &str, gemerkt: &str, alt: bool, windows: u16) -> bool { match (env, gemerkt.trim()) { ("en", _) => true, ("de", _) => false, (_, "en") => true, (_, "de") => false, _ => !alt && windows & 0x3ff != 7 } }
pub fn lade(ordner: &std::path::Path) {
    let env = std::env::var("STUDIO_SPRACHE").unwrap_or_default(); let gemerkt = std::fs::read_to_string(datei(ordner)).unwrap_or_default(); let an = englisch(&env, &gemerkt, ordner.join("fenster.txt").is_file(), unsafe { GetUserDefaultUILanguage() });
    if env.is_empty() && gemerkt.is_empty() { setze(ordner, an) } else { EN.store(an, Relaxed) }
}
pub fn setze(ordner: &std::path::Path, an: bool) { EN.store(an, Relaxed); let _ = std::fs::create_dir_all(ordner); let _ = std::fs::write(datei(ordner), kuerzel()); }
#[cfg(test)] mod test { #[test] fn erste_wahl() { let e = super::englisch; let (us, de, at) = (0x409, 0x407, 0xc07); assert!(e("", "", false, us) && !e("", "", false, de) && !e("", "", false, at)); assert!(!e("", "", true, us)); assert!(e("", "en\n", true, de) && !e("", "de", false, us)); assert!(e("en", "de", true, de) && !e("de", "en", false, us)); } }
