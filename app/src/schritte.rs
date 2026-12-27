//! Bauschritte: Namen, Symbole und Felder stehen in daten/schritte.json
use texte::t;
use serde_json::{json, Value};
use std::sync::LazyLock;
static DATEN: LazyLock<Value> = LazyLock::new(|| serde_json::from_str(include_str!("../../daten/schritte.json")).unwrap());
pub fn typ(t: &str) -> &'static Value { &DATEN["typ"][t] }
pub fn name(t: &str) -> &'static str { typ(t)["n"].as_str().map_or(t!("Unbekannter Schritt"), crate::worte::wort) }
pub fn symbol(t: &str) -> &'static str { typ(t)["i"].as_str().unwrap_or(crate::symbole::QUADER) }
pub fn grund(t: &str) -> bool { DATEN["grund"].as_array().unwrap().iter().any(|g| g == t) }
pub fn hat(t: &str, k: &str) -> bool { crate::liste(typ(t), "f").iter().any(|f| f["k"] == k) }
pub fn normen() -> Vec<&'static str> { DATEN["norm"].as_object().unwrap().keys().map(|k| k.as_str()).collect() }
/// Gilt ein Feld bei diesen Werten?
pub fn gilt(f: &Value, p: &Value) -> bool {
    let w = &f["wenn"]; if w.is_null() { return true } let x = &p[w["k"].as_str().unwrap_or("")]; let drin = |l: &Value| l.as_array().unwrap().iter().any(|y| y == x);
    if w["in"].is_array() { drin(&w["in"]) } else if w["nicht"].is_array() { !drin(&w["nicht"]) } else { (x == true) == (w["ja"] == true) }
}
pub fn vorgabe(t: &str) -> Value {
    let (d, mut p) = (typ(t), serde_json::Map::new()); for f in crate::liste(d, "f") { p.insert(f["k"].as_str().unwrap().into(), f["d"].clone()); } if let Some(v) = d["vor"].as_object() { p.extend(v.clone()) } if d["lage"] == 1 { for k in ["x", "y", "z", "rx", "ry", "rz"] { p.insert(k.into(), json!("0")); } } Value::Object(p)
}
/// Schraubengröße einsetzen
pub fn norm(p: &mut Value) {
    let n = &DATEN["norm"][p["norm"].as_str().unwrap_or("")]; if n.is_null() { return } let t = |k: &str| json!(crate::formel::rund(crate::z(n, k))); p["d"] = t("d");
    match p["art"].as_str() { Some("senk") => p["dk"] = t("sk"), Some("zylinder") => { p["dk"] = t("zk"); p["tk"] = t("zh") } Some("mutter") => { p["dk"] = t("sw"); p["tk"] = t("m") } _ => {} }
}
#[cfg(test)] mod test { use super::*; #[test] fn schritte() { let mut p = vorgabe("loch"); assert_eq!(p["d"], "4.5"); assert_eq!(p["rz"], "0"); let f = crate::liste(typ("loch"), "f").iter().find(|f| f["k"] == "dk").unwrap(); assert!(!gilt(f, &p)); p["art"] = json!("senk"); assert!(gilt(f, &p)); p["norm"] = json!("M5"); norm(&mut p); assert_eq!(p["dk"], "11.2"); assert!(grund("skizze") && !grund("loch")); } }
