//! Übersetzung von Texten aus Tabellen und Datendateien (daten/en.json). Feste Texte im Quelltext übersetzen t! und f! schon beim Bauen
use std::{collections::HashMap, sync::LazyLock};
static WORTE: LazyLock<HashMap<String, String>> = LazyLock::new(|| serde_json::from_str(include_str!("../../daten/en.json")).unwrap());
/// Text aus einer Tabelle oder Datendatei in der gewählten Sprache. Unbekanntes bleibt, wie es ist
pub fn wort(t: &str) -> &str { if crate::sprache::en() { WORTE.get(t).map_or(t, String::as_str) } else { t } }
/// Meldungen des Rechenteils mit eingesetzten Werten: „{} wurde geändert“. {} füllt sich der Reihe nach, {1} mit dem zweiten Wert
static SAETZE: LazyLock<Vec<(String, String)>> = LazyLock::new(|| serde_json::from_str(include_str!("../../daten/en_saetze.json")).unwrap());
/// Passt der Text zum Muster? Liefert die Stellen, an denen Werte stehen
fn passt<'a>(m: &str, t: &'a str) -> Option<Vec<&'a str>> {
    let mut l = m.split("{}"); let mut t = t.strip_prefix(l.next()?)?; let mut o = vec![]; let l: Vec<&str> = l.collect();
    for (i, x) in l.iter().enumerate() { let e = if i + 1 == l.len() { if x.is_empty() { t.len() } else { t.ends_with(x).then(|| t.len() - x.len())? } } else { t.find(x)? }; o.push(&t[..e]); t = &t[e + x.len()..]; } t.is_empty().then_some(o)
}
/// Meldung oder Bezeichnung aus dem Rechenteil in der gewählten Sprache. Unbekanntes bleibt, wie es ist
pub fn satz(t: &str) -> String { if crate::sprache::en() { englisch(t, 0) } else { t.into() } }
fn englisch(t: &str, tiefe: u8) -> String {
    if let Some(e) = WORTE.get(t) { return e.clone() } if let Some(e) = t.strip_suffix('.').and_then(|t| WORTE.get(t)) { return format!("{e}.") }
    if tiefe < 3 { for (m, e) in SAETZE.iter() { if let Some(w) = passt(m, t) { let w: Vec<String> = w.iter().map(|x| englisch(x, tiefe + 1)).collect(); let mut o = String::new(); let mut n = 0; let mut r = e.as_str();
        while let Some(a) = r.find('{') { let b = a + r[a..].find('}').unwrap(); o.push_str(&r[..a]); let i = r[a + 1..b].parse().unwrap_or(n); o.push_str(&w[i]); n += 1; r = &r[b + 1..]; } o.push_str(r); return o } } }
    t.into()
}
/// Antwort des Rechenteils: Meldungen und Bezeichnungen darin übersetzen, alles andere (Namen, Texte des Nutzers) bleibt
pub fn antwort(v: &mut serde_json::Value, immer: bool) {
    use serde_json::Value::*;
    match v { String(t) if immer => *t = englisch(t, 0), Array(l) if !l.first().is_some_and(|x| x.is_number()) => for x in l { antwort(x, immer) },
        Object(o) => for (k, x) in o { let an = immer || matches!(k.as_str(), "fehler" | "paramfehler" | "warnung" | "warnungen" | "hinweis" | "hinweise" | "grund") || x.is_object() && matches!(k.as_str(), "arten" | "status" | "ergebnisse" | "stufen" | "reifen"); antwort(x, an) }, _ => {} }
}
#[cfg(test)] mod test { use super::*;
    #[test] fn saetze() {
        for (d, e) in [("Datei fehlt: a.stl", "File missing: a.stl"), ("Bei [1, 2] liegen keine Kanten, die nächste Mitte ist [3, 4]", "There are no Edges at [1, 2], the nearest center is [3, 4]"), ("Umbenannt in „Haken“", "Renamed to “Haken”"), ("Das gibt es so nicht", "Das gibt es so nicht"), ("Die Datei gibt es nicht mehr.", "The file no longer exists.")] { assert_eq!(englisch(d, 0), e) }
        for (m, e) in SAETZE.iter() { let n = m.matches("{}").count(); assert_eq!(e.matches('{').count(), n, "{m}"); }
    }
}
