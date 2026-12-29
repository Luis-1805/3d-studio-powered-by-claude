//! Werkstatt: Projekt laden, rechnen, sichern; Schritte, Parameter, Körper und Werte
use texte::{f, t};
use crate::{worte::wort, ansicht::{koerper_aus, Treffer, Was}, de, formel::*, greifer::Greifer, liste, messen::winkel, netz::{v3, Koerper, Netz}, s, schritte::{self as st, grund}, stil::{self, farben, knopf, nur}, symbole as sy, testzugang, z, Modus, Studio};
use eframe::egui::*;
use glam::{vec3, Vec3};
use serde_json::{json, Value};
use std::{collections::{HashMap, HashSet}, sync::Arc, time::{Duration, Instant}};

pub type Tat = Box<dyn FnOnce(&mut Studio)>;
#[derive(Clone, Copy, PartialEq, Default, Debug)] pub enum Reiter { #[default] Claude, Akte, Teil }
#[derive(Default)] pub struct Werk {
    pub rev: Value, pub name: String, pub undo: Vec<Value>, pub redo: Vec<Value>, pub aktiv: Option<String>, pub koerper: Option<String>, pub erg: Value, pub aus: HashSet<String>, pub netze: HashMap<String, Arc<Netz>>,
    pub laeuft: Option<Instant>, pub nochmal: bool, pub passt: bool, pub dreckig: bool, pub sichern_um: Option<Instant>, pub sichert: bool, pub bild_alt: bool, pub status: String, pub merk: Option<(Instant, Id)>, pub reiter: Reiter, pub code_text: Option<(String, String)>, pub param_neu: Option<usize>, pub param_name: Option<(usize, String)>, pub schritt_name: Option<(String, String)>,
    pub mw: Value, /** Zweck, Druckversion und Vorlage */ pub paar: Value, pub akte: Value, pub code: Value, pub lauf: u64,
    pub vor: crate::vorschau::Vor, pub datei: crate::druck::DateiStand, pub entwurf: Value, pub zurueck: Option<String>, pub entwurf_alt: Value,
    /** Offene Bearbeitung eines Skript-Projekts */ pub auf: String, /** und die, zu der die Druckplattenansicht zurückführt */ pub auf_alt: String, pub masse: Value, pub mass_merk: Option<(String, String)>, pub baut: bool,
}
#[derive(Clone, Copy, PartialEq)] pub enum TeilTat { Umbenennen, Nur, Alle, Loeschen }
pub fn text(v: &Value) -> String { v.as_str().map(str::to_owned).unwrap_or_else(|| if v.is_null() { String::new() } else { v.to_string() }) }
pub fn neue_id() -> String { static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_millis() as u64; format!("s{:x}{:x}", t, N.fetch_add(1, std::sync::atomic::Ordering::Relaxed)) }
fn eben(w: Option<&Treffer>) -> bool { w.is_some_and(|w| w.was == Was::Flaeche && (w.info.is_null() || w.info["art"] == "PLANE")) }
fn rahmen6(k: &Koerper) -> [f64; 6] { [0, 1, 2, 3, 4, 5].map(|i| k.info["rahmen"][i].as_f64().unwrap_or(0.0)) }
fn rel(c: &Value, k: &Koerper) -> Value { let r = rahmen6(k); json!([0, 1, 2].map(|i| (((c[i].as_f64().unwrap_or(0.0) - r[i]) / (r[i + 3] - r[i]).max(1e-6)) * 1e5).round() / 1e5)) }
fn als_kante(i: &Value, k: &Koerper) -> Value { json!({"rel": rel(&i["m"], k), "l": i["l"]}) }
fn als_flaeche(i: &Value, k: &Koerper) -> Value { json!({"rel": rel(&i["c"], k), "n": i["n"]}) }
pub fn zahl_de(x: f64) -> String { de(x, 2) }

impl Studio {
    pub fn tu(&mut self, f: impl FnOnce(&mut Studio) + 'static) { self.taten.push(Box::new(f)) }
    pub fn hat_doc(&self) -> bool { !self.doc.is_null() }
    pub fn ist_code(&self) -> bool { !self.w.code.is_null() }
    pub fn gewaehlt(&self) -> Option<&Koerper> { let id = self.a.wahl.first().map(|w| &w.koerper).or(self.w.koerper.as_ref()); id.and_then(|i| self.a.koerper.iter().find(|k| &k.id == i)).or(self.a.koerper.last()) }
    pub fn teil_da(&self) -> Option<&Koerper> { let id = self.a.wahl.first().map(|w| &w.koerper).or(self.w.koerper.as_ref())?; self.a.koerper.iter().find(|k| &k.id == id) }
    fn schritt(&self, i: &str) -> Option<&Value> { liste(&self.doc, "schritte").iter().find(|x| s(x, "id") == i) }
    pub fn werte(&self) -> &Value { &self.w.erg["werte"] }
    // ---------- Öffnen, rechnen, sichern ----------
    pub fn oeffne(&mut self, id: &str) { let id = id.to_owned(); self.sichere_dann(move |st| st.api("laden", json!({"id": id}), move |st, r| st.offen_geladen(&id, r))) }
    fn offen_geladen(&mut self, id: &str, mut r: Value) {
        self.wahl = None; let lauf = self.w.lauf + 1; self.druck = r["zweck"] != "modell"; self.w = Werk { lauf, paar: json!({"zweck": r["zweck"], "vorlage": r["vorlage"], "druckversion": r["druckversion"]}), rev: r["rev"].take(), mw: r["mw"].take(), status: t!("Gespeichert").into(), passt: true, ..Default::default() }; self.id = Some(id.into()); self.datei = Value::Null; self.laedt = None; self.a.miss(None); self.a.schnitt = None; (self.a.glas, self.a.ueberhang, self.a.parallel) = (false, false, false); self.a.greifer = None; self.a.setze(vec![]); self.chat_wechsel();
        if r["doc"]["art"] == "code" { self.doc = Value::Null; self.modus = Modus::Ansicht; self.oeffne_code(id, r); return }
        self.doc = r["doc"].take(); self.basis = self.doc.clone(); self.w.name = s(&self.doc, "name").into(); self.modus = Modus::Werkstatt; self.w.bild_alt = r["bild"] != true; self.betten_neu(); self.a.zeig_alles(Some([1.0, -1.4, 0.9])); self.lade_akte(); self.rechne_neu()
    }
    pub fn rechne_neu(&mut self) {
        if self.w.laeuft.is_some() { self.w.nochmal = true; return } if self.doc.is_null() { return } self.w.laeuft = Some(Instant::now()); self.w.nochmal = false; let lauf = self.w.lauf; let bekannt: Vec<&String> = self.w.netze.keys().collect();
        self.d.ruf("bauen", json!({"id": self.id, "doc": self.doc, "aktiv": self.w.aktiv, "bekannt": bekannt}), move |st, r| {
            if st.w.lauf != lauf { return } st.w.laeuft = None; if st.doc.is_null() { return } if st.w.nochmal { if let Ok(mut r) = r { let k = koerper_aus(&mut r, &st.w.netze); for k in k { st.w.netze.insert(k.key, k.netz); } } st.rechne_neu(); return }
            match r {
                Ok(mut r) => { let k = koerper_aus(&mut r, &st.w.netze); st.w.netze = k.iter().map(|k| (k.key.clone(), k.netz.clone())).collect(); r["koerper"] = Value::Null; let geist = r["geist"].take(); st.w.erg = r; let voll = !k.is_empty(); st.a.setze(k); st.zeige_koerper(); if st.w.passt && voll { st.a.zeig_alles(None); st.w.passt = false } if !st.a.greifer.as_ref().is_some_and(|g| g.zieht()) { st.a.greifer = if st.w.aktiv.is_some() { Greifer::aus(&geist) } else { None } } }
                Err(e) => { if let Some(a) = st.w.aktiv.clone() { if !st.w.erg["fehler"].is_object() { st.w.erg = json!({"fehler": {}, "werte": {}, "paramfehler": {}}) } st.w.erg["fehler"][a] = json!(e) } st.fehler(e) }
            }
            if st.w.bild_alt && !st.w.dreckig { st.sichere_dann(|_| {}) }
        })
    }
    /// Offene Änderungen schreiben und danach weitermachen
    pub fn sichere_dann(&mut self, f: impl FnOnce(&mut Studio) + 'static) {
        if self.w.sichert { self.nach_sichern.push(Box::new(f)); return } let Some(id) = self.id.clone() else { return f(self) }; if self.doc.is_null() || !self.w.dreckig && !self.w.bild_alt { return f(self) }
        self.nach_sichern.push(Box::new(f)); self.w.sichert = true; self.w.dreckig = false; self.w.sichern_um = None; let mit = !self.a.koerper.is_empty() && self.w.laeuft.is_none(); self.w.bild_alt = !mit && !self.a.koerper.is_empty();
        let png = if mit && self.w.auf.is_empty() { self.gl.clone().and_then(|g| self.a.bild(&g)).map(|b| { use base64::Engine; base64::engine::general_purpose::STANDARD.encode(b) }) } else { None };
        self.d.ruf("speichern", json!({"id": id, "auf": self.w.auf, "doc": self.doc, "basis": self.w.rev, "png": png}), move |st, r| {
            st.w.sichert = false; match r { Ok(r) => if st.id.as_deref() == Some(&id) { if r["konflikt"] == true { st.neuer_stand(true) } else { st.w.rev = r["rev"].clone() } if !st.w.dreckig { st.w.status = t!("Gespeichert").into() } } Err(e) => { st.w.dreckig = true; st.w.sichern_um = Some(Instant::now() + Duration::from_secs(8)); st.w.status = t!("Nicht gespeichert").into(); st.fehler(f!("Speichern fehlgeschlagen: {e}")) } }
            for f in std::mem::take(&mut st.nach_sichern) { f(st) }
        })
    }
    /// Claude hat das Projekt geändert: neuen Stand holen, der alte bleibt über Strg+Z erreichbar
    pub fn neuer_stand(&mut self, konflikt: bool) { let Some(id) = self.id.clone() else { return }; let auf = self.w.auf.clone(); self.api("laden", json!({"id": id, "auf": auf}), move |st, mut r| {
        if st.id.as_deref() != Some(&id) || st.doc.is_null() || st.w.auf != auf { return } if r["rev"] == st.w.rev { if !auf.is_empty() { st.rechne_neu() } return } st.w.dreckig = false; st.w.sichern_um = None; let neu = r["doc"].take(); if neu != st.doc { let alt = std::mem::replace(&mut st.doc, neu); st.w.undo.push(alt); st.w.redo.clear() } if st.a.koerper.is_empty() { st.w.passt = true }
        st.w.rev = r["rev"].take(); st.w.bild_alt = true; st.w.merk = None; st.basis = st.doc.clone(); st.aktiv_pruefen(); st.a.wahl.clear(); st.w.status = t!("Gespeichert").into(); st.rechne_neu(); if konflikt { st.melde(t!("Claude hat gleichzeitig etwas geändert und das gilt jetzt. Strg+Z bringt deinen Stand zurück.")) }
    }) }
    fn aktiv_pruefen(&mut self) { if self.w.aktiv.as_ref().is_some_and(|a| self.schritt(a).is_none()) { self.w.aktiv = None } }
    /// Am Ende jedes Bildes: Hat sich das Projekt geändert, merken, rechnen und bald sichern
    pub fn nach_aenderung(&mut self, ctx: &Context) {
        let gedrueckt = ctx.input(|i| i.pointer.any_down()); let zug = Id::unique("zug"); if !gedrueckt && self.w.merk.as_ref().is_some_and(|m| m.1 == zug) { self.w.merk = None } if self.basis == self.doc || self.basis.is_null() || self.doc.is_null() { return }
        let alt = self.basis.take(); let jetzt = Instant::now(); let id = ctx.memory(|m| m.focused()).or(gedrueckt.then_some(zug));
        if !matches!((&self.w.merk, id), (Some((t, a)), Some(b)) if *a == b && (b == zug || jetzt - *t < Duration::from_millis(1500))) { self.w.undo.push(alt); if self.w.undo.len() > 200 { self.w.undo.remove(0); } } self.w.merk = id.map(|i| (jetzt, i)); self.w.redo.clear(); self.geaendert()
    }
    fn geaendert(&mut self) { self.w.dreckig = true; self.w.status = t!("Wird gespeichert …").into(); self.w.sichern_um = Some(Instant::now() + Duration::from_millis(1200)); self.w.entwurf["alt"] = json!(true); self.zeige_koerper(); self.rechne_neu() }
    pub fn rueckgaengig(&mut self, vor: bool) { let Some(n) = (if vor { self.w.redo.pop() } else { self.w.undo.pop() }) else { return }; let name = self.doc["name"].clone(); let alt = std::mem::replace(&mut self.doc, n); self.doc["name"] = name; if vor { self.w.undo.push(alt) } else { self.w.redo.push(alt) } self.w.merk = None; self.basis = self.doc.clone(); self.aktiv_pruefen(); self.geaendert() }
    pub fn takt(&mut self, ctx: &Context) { if let Some(t) = self.w.sichern_um { let j = Instant::now(); if t <= j { self.sichere_dann(|_| {}) } else { ctx.request_repaint_after(t - j) } } if self.w.laeuft.is_some() { ctx.request_repaint_after(Duration::from_millis(200)) } }

    // ---------- Schritte ----------
    pub fn schritt_neu(&self, typ: &str, p: Value) -> Value { let n = liste(&self.doc, "schritte").iter().filter(|x| s(x, "typ") == typ).count(); let mut q = st::vorgabe(typ); for (k, v) in p.as_object().into_iter().flatten() { q[k] = v.clone() } json!({"id": neue_id(), "typ": typ, "name": if n > 0 { format!("{} {}", st::name(typ), n + 1) } else { st::name(typ).into() }, "aktiv": true, "p": q}) }
    pub fn neuer_schritt(&mut self, typ: &'static str) {
        let wl = self.a.wahl.clone(); let w = wl.first(); let k = self.gewaehlt().cloned(); let mut p = json!({}); if (st::hat(typ, "ziel") || st::hat(typ, "quelle")) && k.is_none() { return self.melde(t!("Zuerst einen Körper anlegen.")) }
        let lege = |p: &mut Value, q: Vec3, n: Vec3, genau: bool| { let r = winkel(n); for (i, a) in ["x", "y", "z"].iter().enumerate() { let v = q[i] as f64; p[*a] = json!(rund(if n[i].abs() > 0.999 || genau { v } else { (v * 2.0).round() / 2.0 })); p[format!("r{a}")] = json!(rund_n(r[i], 4)) } };
        if grund(typ) {
            p["op"] = json!(if k.is_some() { "plus" } else { "neu" }); p["ziel"] = json!(k.as_ref().map_or("", |k| &k.id));
            if eben(w) { let w = w.unwrap(); let mitte = !w.info.is_null() && ["text", "skizze"].contains(&typ); lege(&mut p, if mitte { v3(&w.info["c"]) } else { w.punkt }, w.n, ["text", "skizze"].contains(&typ)); p["af"] = json!(true) }
            else if let Some(k) = k.as_ref().filter(|_| typ != "code" && typ != "import") { p["z"] = json!(rund(rahmen6(k)[5])) }
        } else {
            let k = k.as_ref(); if st::hat(typ, "ziel") { p["ziel"] = json!(k.unwrap().id) }
            if st::hat(typ, "quelle") { let a = self.w.aktiv.as_ref().and_then(|a| self.schritt(a)).filter(|a| w.is_none() && (s(a, "typ") == "loch" || grund(s(a, "typ")) && a["p"]["op"] != "neu")); p["quelle"] = a.map_or(json!(k.unwrap().id), |a| a["id"].clone()) }
            match typ {
                "loch" => { let r = rahmen6(k.unwrap()); if let Some(w) = w.filter(|w| w.was == Was::Flaeche) { lege(&mut p, w.punkt, w.n, !eben(Some(w))) } else if let Some(m) = w.map(|w| &w.info["z"]).filter(|m| m.is_array()) { for (i, a) in ["x", "y", "z"].iter().enumerate() { p[*a] = json!(rund(m[i].as_f64().unwrap_or(0.0))) } } else { p["x"] = json!(rund((r[0] + r[3]) / 2.0)); p["y"] = json!(rund((r[1] + r[4]) / 2.0)); p["z"] = json!(rund(r[5])) } }
                "rundung" | "fase" => { let k = k.unwrap(); let e: Vec<Value> = wl.iter().filter(|x| x.was == Was::Kante).map(|x| als_kante(&x.info, k)).collect(); if !e.is_empty() { p["punkte"] = json!(e) } else if let Some(l) = w.and_then(|w| w.info["k"].as_array()) { p["punkte"] = l.iter().filter_map(|i| k.netz.kanten.get(i.as_u64()? as usize)).map(|i| als_kante(i, k)).collect() } else { p["wahl"] = json!("senkrecht"); self.melde(t!("Keine Kante gewählt, deshalb alle senkrechten. Rechts lässt sich das ändern.")) } }
                "aushoehlen" => p["punkte"] = wl.iter().filter(|x| x.was == Was::Flaeche && !x.info.is_null()).map(|x| als_flaeche(&x.info, k.unwrap())).collect(),
                "ziehen" | "auflegen" => { let Some(w) = w.filter(|w| eben(Some(w))) else { return self.melde(t!("Zuerst eine ebene Fläche anklicken.")) }; let k = k.unwrap(); if typ == "ziehen" { if w.info.is_null() { return self.melde(t!("Drücken/Ziehen geht nur an exakten Körpern, nicht an Netzen.")) } p["punkte"] = wl.iter().filter(|x| eben(Some(x))).map(|x| als_flaeche(&x.info, k)).collect() } else { p["n"] = json!(w.n.to_array()); p["punkte"] = if w.info.is_null() { json!([]) } else { json!([als_flaeche(&w.info, k)]) } } }
                "schneiden" => { let r = rahmen6(k.unwrap()); p["o"] = json!(rund((r[2] + r[5]) / 2.0)) }
                "verbinden" => { let Some(b) = self.a.koerper.iter().find(|x| x.id != k.unwrap().id) else { return self.melde(t!("Dafür braucht es zwei Körper.")) }; p["werkzeug"] = json!(b.id) }
                _ => {}
            }
        }
        let x = self.schritt_neu(typ, p); if typ == "skizze" { let w = w.filter(|w| eben(Some(w)) && !w.info.is_null()).cloned(); return self.zeichne_skizze(&x.clone(), w, move |st, f| { let mut x = x; x["p"]["formen"] = f; st.fuege_ein(x) }) } self.fuege_ein(x)
    }
    fn fuege_ein(&mut self, x: Value) { self.a.wahl.clear(); if self.a.koerper.is_empty() { self.w.passt = true } self.w.reiter = Reiter::Teil; self.w.aktiv = Some(s(&x, "id").into()); if let Some(l) = self.doc["schritte"].as_array_mut() { l.push(x) } }
    fn zeichne_skizze(&mut self, x: &Value, w: Option<Treffer>, f: impl FnOnce(&mut Studio, Value) + 'static) {
        let p = &x["p"]; let we = self.werte().clone(); let v = |k: &str| { let r = rechne(&text(&p[k]), &we); if r.is_finite() { r } else { 0.0 } }; let pos = vec3(v("x") as f32, v("y") as f32, v("z") as f32); let m = crate::messen::drehung([v("rx"), v("ry"), v("rz")]).transpose(); let mut u = vec![];
        if let Some(w) = &w { if let Some(k) = self.a.koerper.iter().find(|k| k.id == w.koerper) { for nr in w.info["k"].as_array().into_iter().flatten().filter_map(Value::as_u64) { for [a, b] in k.netz.kante(nr as u32) { let (a, b) = (m * (a - pos), m * (b - pos)); u.push([a.x, a.y, b.x, b.y].map(f64::from)) } } } }
        self.skizze = Some(crate::skizze::Skizze::neu(p["formen"].as_array().cloned().unwrap_or_default(), we, u, p["art"] == "drehen", Box::new(f)))
    }
    pub fn gezogen(&mut self, d: Vec3, rot: Option<[f64; 3]>) { let we = self.werte().clone(); let Some(a) = self.w.aktiv.clone() else { return }; let Some(x) = self.doc["schritte"].as_array_mut().into_iter().flatten().find(|x| s(x, "id") == a) else { return }; let p = &mut x["p"]; if let Some(r) = rot { for (i, k) in ["rx", "ry", "rz"].iter().enumerate() { p[*k] = json!(rund_n(r[i], 2)) } } else { for (i, k) in ["x", "y", "z"].iter().enumerate() { if d[i].abs() > 1e-6 { p[*k] = json!(plus(&text(&p[*k]), d[i] as f64, &we)) } } } }
    pub fn waehle_schritt(&mut self, id: Option<String>) { self.w.aktiv = id; if self.w.aktiv.is_some() { self.w.reiter = Reiter::Teil } self.a.wahl.clear(); self.a.greifer = None; self.rechne_neu() }
    pub fn loesche_schritt(&mut self, id: &str) { if let Some(l) = self.doc["schritte"].as_array_mut() { l.retain(|x| s(x, "id") != id) } if self.w.aktiv.as_deref() == Some(id) { self.w.aktiv = None; self.a.greifer = None } }
    pub fn dupliziere_schritt(&mut self, id: &str) { let we = self.werte().clone(); let Some(l) = self.doc["schritte"].as_array_mut() else { return }; let Some(i) = l.iter().position(|x| s(x, "id") == id) else { return }; let mut c = l[i].clone(); let n = neue_id(); c["id"] = json!(n); c["name"] = json!(f!("{} Kopie", s(&c, "name"))); if c["p"].get("x").is_some() { c["p"]["x"] = json!(plus(&text(&c["p"]["x"]), 10.0, &we)) } l.insert(i + 1, c); self.w.aktiv = Some(n) }
    fn verschiebe(&mut self, v: usize, n: usize) { if let Some(l) = self.doc["schritte"].as_array_mut() { if v < l.len() && n < l.len() && v != n { let x = l.remove(v); l.insert(n, x) } } }
    fn benenne_param(&mut self, i: usize, neu: &str) {
        let alt = s(&self.doc["params"][i], "name").to_owned(); let neu = neu.trim(); if neu == alt { return } let gut = neu.chars().next().is_some_and(|c| c.is_alphabetic() || c == '_') && neu.chars().all(|c| c.is_alphanumeric() || c == '_') && !liste(&self.doc, "params").iter().enumerate().any(|(j, p)| j != i && s(p, "name") == neu);
        if !gut { return self.fehler(t!("Der Name muss mit einem Buchstaben beginnen, ohne Leerzeichen, und darf nur einmal vorkommen.")) }
        fn wort(t: &str, a: &str, n: &str) -> String { let mut o = String::new(); let mut w = String::new(); for c in t.chars().chain(['\0']) { if c.is_alphanumeric() || c == '_' { w.push(c) } else { o += if w == a { n } else { &w }; w.clear(); if c != '\0' { o.push(c) } } } o }
        fn geh(v: &mut Value, a: &str, n: &str) { const NICHT: [&str; 17] = ["text", "datei", "ziel", "quelle", "werkzeug", "typ", "art", "op", "wahl", "ebene", "behalten", "achse", "profil", "f1", "f2", "schrift", "norm"]; match v { Value::Object(m) => for (k, x) in m { if NICHT.contains(&k.as_str()) && x.is_string() { continue } geh(x, a, n) }, Value::Array(l) => for x in l { geh(x, a, n) }, Value::String(t) => *t = wort(t, a, n), _ => {} } }
        for x in self.doc["schritte"].as_array_mut().into_iter().flatten() { geh(&mut x["p"], &alt, neu) } for (j, p) in self.doc["params"].as_array_mut().into_iter().flatten().enumerate() { if j != i { let w = wort(&text(&p["wert"]), &alt, neu); p["wert"] = json!(w) } else { p["name"] = json!(neu) } }
    }

    // ---------- Teile und Körper ----------
    pub fn teil_taten(&self, k: &Koerper) -> Vec<(TeilTat, &'static str, &'static str)> {
        let doc = self.hat_doc(); let kann = self.kann_teile(); let mut l = vec![]; if doc && self.schritt(&k.id).is_some() || !doc && kann { l.push((TeilTat::Umbenennen, sy::STIFT, t!("Umbenennen"))) } if self.a.koerper.len() > 1 { l.push((TeilTat::Nur, sy::AUGE, t!("Nur dieses zeigen"))) } if !self.w.aus.is_empty() { l.push((TeilTat::Alle, sy::AUGE, t!("Alle zeigen"))) } if doc || kann { l.push((TeilTat::Loeschen, sy::WEG, t!("Löschen"))) } l
    }
    pub fn teil_tat(&mut self, id: &str, t: TeilTat) {
        let Some(k) = self.a.koerper.iter().find(|k| k.id == id).cloned() else { return };
        match t {
            TeilTat::Alle => { self.w.aus.clear(); self.zeige_koerper(); self.a.zeig_alles(None) } TeilTat::Nur => { self.w.aus = self.a.koerper.iter().filter(|x| x.id != k.id).map(|x| x.id.clone()).collect(); self.zeige_koerper(); self.a.zeig_alles(None) }
            TeilTat::Umbenennen if self.hat_doc() => self.eingabe(t!("Körper umbenennen"), &k.name.clone(), t!("Umbenennen"), 60, move |st, n| if let Some(x) = st.doc["schritte"].as_array_mut().into_iter().flatten().find(|x| s(x, "id") == k.id) { x["name"] = json!(n) }),
            TeilTat::Loeschen if self.hat_doc() => { let mut x = self.schritt_neu("loeschen", json!({"ziel": k.id})); x["name"] = json!(f!("{} gelöscht", k.name)); if let Some(l) = self.doc["schritte"].as_array_mut() { l.push(x) } self.w.koerper = None; self.w.aktiv = None; self.melde(f!("„{}“ gelöscht. Strg+Z holt den Körper zurück.", k.name)) }
            TeilTat::Umbenennen => self.benenne_teil(k), TeilTat::Loeschen => self.loesche_teil(k),
        }
    }
    pub fn teil_menue(&mut self, ui: &mut Ui, k: &Koerper) { ui.spacing_mut().item_spacing.y = 0.0; for (t, sym, n) in self.teil_taten(k) { let b = knopf(sym, n).still().links().breit(200.0); if b.zeig(ui).clicked() { let id = k.id.clone(); self.tu(move |st| st.teil_tat(&id, t)); ui.close() } } }

    // ---------- Linke Spalte ----------
    pub fn links(&mut self, ui: &mut Ui) {
        ui.spacing_mut().item_spacing = vec2(6.0, 4.0); self.vor_reiter(ui); if self.w.vor.an && self.id.is_some() && self.w.zurueck.is_none() { return self.vor_liste(ui) }
        if self.hat_doc() {
            let auf = self.hat_auf(); let an = self.selbst(); if auf { self.auf_block(ui) } else { block(ui, |ui| { let b = ui.available_width(); if knopf(sy::STIFT, t!("Selbst bauen")).an(an).breit(b).titel(if an { t!("Werkzeuge und Bauschritte wieder wegräumen") } else { t!("Werkzeuge zum Zeichnen und Bauen und die einzelnen Bauschritte zeigen") }).zeig(ui).clicked() { self.selbst_setzen(!an) } }) }
            // Steckt ein Bauschritt fest, muss man ihn auch ohne die Werkzeuge finden
            let fest = self.w.erg["fehler"].as_object().is_some_and(|f| !f.is_empty()); if an || !liste(&self.doc, "params").is_empty() { block(ui, |ui| self.params(ui)) } if an || fest { block(ui, |ui| self.schrittliste(ui)) } self.teileliste(ui); self.druck_block(ui)
        } else if self.datei.is_object() { self.druck_block(ui); self.teileliste(ui) } if self.ist_code() && self.w.zurueck.is_none() { self.code_links(ui) }
    }
    /// Bauwerkzeuge und Schritte sind nur zu sehen, wenn der Nutzer selbst bauen will
    pub fn selbst(&self) -> bool { self.bib["selbst"] == true || self.hat_auf() }
    pub fn selbst_setzen(&mut self, an: bool) { self.bib["selbst"] = json!(an); if !an { self.w.aktiv = None; self.a.greifer = None; self.rechne_neu() } self.api("einstellungen", json!({"selbst": an}), |_, _| {}) }
    fn params(&mut self, ui: &mut Ui) {
        let an = self.selbst(); let f = farben(ui.ctx()); let mut plus_ = false; ui.horizontal(|ui| { stil::h2(ui, t!("Parameter")); if an { stil::rechts(ui, |ui| plus_ = nur(sy::PLUS, t!("Parameter hinzufügen")).klein().zeig(ui).clicked()) } }); let we = self.werte().clone(); let pf = self.w.erg["paramfehler"].clone(); let n = liste(&self.doc, "params").len();
        if n == 0 { stil::leise(ui, t!("Benannte Maße. In jedem Zahlenfeld darf eine Formel stehen, zum Beispiel B/2 - W.")); } let mut weg = None;
        for i in 0..n {
            let b = ui.available_width(); let name = s(&self.doc["params"][i], "name").to_owned(); let notiz = s(&self.doc["params"][i], "notiz").to_owned();
            ui.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 4.0; let mut t = match &self.w.param_name { Some((j, t)) if *j == i => t.clone(), _ => name.clone() }; let mut a = stil::eingabe(&mut t, "").id_salt(("pn", i)).desired_width(b - 92.0 - 26.0 - 8.0).show(ui); if self.w.param_neu == Some(i) { self.w.param_neu = None; a.response.request_focus(); a.state.cursor.set_char_range(Some(text::CCursorRange::two(text::CCursor::new(0), text::CCursor::new(t.chars().count())))); a.state.clone().store(ui.ctx(), a.response.id); } let r = a.response.response; let r = if notiz.is_empty() { r } else { r.on_hover_text(&notiz) }; if r.changed() { self.w.param_name = Some((i, t)) } if r.lost_focus() { if let Some((_, t)) = self.w.param_name.take() { self.tu(move |st| st.benenne_param(i, &t)) } }
                zahlfeld(ui, &mut self.doc["params"][i]["wert"], &name, Some(""), &we, 92.0); if an && nur(sy::X, t!("Parameter entfernen")).klein().zeig(ui).clicked() { weg = Some(i) } });
            let fe = s(&pf, &name); if !fe.is_empty() { stil::text(ui, fe, stil::normal(12.5), f.rot); } else { let w = text(&self.doc["params"][i]["wert"]); let mut l = vec![]; if !notiz.is_empty() { l.push(notiz) } if !ist_zahl(&w) { if let Some(x) = we[&name].as_f64() { l.push(format!("= {}", zahl_de(x))) } } if !l.is_empty() { ui.horizontal(|ui| { ui.add_space(6.0); stil::leise(ui, l.join("  ")) }); } }
        }
        if let Some(l) = self.doc["params"].as_array_mut() { if let Some(i) = weg { l.remove(i); } if plus_ { let mut i = 1; while l.iter().any(|p| s(p, "name") == f!("Mass{i}")) { i += 1 } l.push(json!({"name": f!("Mass{i}"), "wert": "10", "notiz": ""})); self.w.param_neu = Some(l.len() - 1) } }
    }
    fn schrittliste(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); stil::h2(ui, t!("Schritte")); let l = liste(&self.doc, "schritte").to_vec(); if l.is_empty() { stil::leise(ui, t!("Oben ein Werkzeug wählen, zum Beispiel Skizze oder Quader. Jeder Schritt bleibt änderbar.")); } let fehler = self.w.erg["fehler"].clone(); let mut zug = None; ui.spacing_mut().item_spacing.y = 0.0;
        for (i, x) in l.iter().enumerate() {
            let id = s(x, "id").to_owned(); let fe = s(&fehler, &id).to_owned(); let (an, name) = (x["aktiv"] != false, s(x, "name").to_owned()); let gew = self.w.aktiv.as_deref() == Some(&id); let menue = Id::unique(("sm", &id));
            let r = zeile(ui, &name, gew, 32.0, |ui| { let k = nur(sy::MEHR, t!("Mehr")).klein().zeig(ui); Popup::menu(&k).id(menue).show(|ui| self.schritt_menue(ui, x, i, l.len())); if !an { stil::leise(ui, t!("abgeschaltet")).on_hover_text(t!("Dieser Schritt fehlt gerade im Modell. Einschalten über „…“")); } if !fe.is_empty() { stil::text(ui, "!", stil::dick(14.0), f.rot); }
                ui.with_layout(Layout::left_to_right(Align::Center), |ui| { symbol(ui, st::symbol(s(x, "typ")), f.tinte); let t = RichText::new(&name).color(if !fe.is_empty() { f.rot } else if an { f.tinte } else { f.leise }); ui.add(Label::new(if an { t } else { t.strikethrough() }).truncate()); }); });
            let r = if fe.is_empty() { r } else { r.on_hover_text(&fe) }; r.dnd_set_drag_payload(i); if let Some(v) = r.dnd_hover_payload::<usize>() { if *v != i { ui.painter().hline(r.rect.x_range(), r.rect.top(), Stroke::new(2.0, f.akzent)); } } if let Some(v) = r.dnd_release_payload::<usize>() { zug = Some((*v, i)) }
            if r.clicked() { self.waehle_schritt(if gew { None } else { Some(id) }) } r.context_menu(|ui| self.schritt_menue(ui, x, i, l.len()));
        }
        if let Some((v, n)) = zug { self.verschiebe(v, n) }
    }
    fn schritt_menue(&mut self, ui: &mut Ui, x: &Value, i: usize, n: usize) {
        let id = s(x, "id").to_owned(); let name = s(x, "name").to_owned(); ui.spacing_mut().item_spacing.y = 0.0; let m = |ui: &mut Ui, a: &str, b: &str| { let r = knopf(a, b).still().links().breit(210.0).zeig(ui).clicked(); if r { ui.close() } r };
        if m(ui, sy::STIFT, t!("Umbenennen")) { let id = id.clone(); self.tu(move |st| st.eingabe(t!("Schritt umbenennen"), &name, t!("Umbenennen"), 60, move |st, n| if let Some(x) = st.doc["schritte"].as_array_mut().into_iter().flatten().find(|x| s(x, "id") == id) { x["name"] = json!(n) })) }
        let an = x["aktiv"] != false; if m(ui, if an { sy::X } else { sy::PRUEFEN }, if an { t!("Schritt abschalten") } else { t!("Schritt wieder einschalten") }) { self.doc["schritte"][i]["aktiv"] = json!(!an) }
        if m(ui, sy::KOPIE, t!("Duplizieren (Strg+D)")) { let id = id.clone(); self.tu(move |st| st.dupliziere_schritt(&id)) } if i > 0 && m(ui, sy::ZURUECK, t!("Nach oben")) { self.tu(move |st| st.verschiebe(i, i - 1)) } if i + 1 < n && m(ui, sy::PFEIL, t!("Nach unten")) { self.tu(move |st| st.verschiebe(i, i + 1)) } if m(ui, sy::WEG, t!("Löschen")) { self.tu(move |st| st.loesche_schritt(&id)) }
    }
    fn teileliste(&mut self, ui: &mut Ui) {
        let doc = self.hat_doc(); let platten = liste(&self.w.datei.netz, "platten").to_vec(); let alle: Vec<Koerper> = self.a.koerper.iter().filter(|k| self.auf_platte(k)).cloned().collect(); if doc && alle.is_empty() { return } let viele = platten.len() > 1 && self.w.datei.platte.is_none(); let titel = if doc { t!("Körper").to_owned() } else { f!("Teile ({})", alle.len()) };
        block(ui, |ui| klappe(ui, "teile", &titel, !viele, |ui| {
            ui.spacing_mut().item_spacing.y = 0.0; if !viele { for k in &alle { self.teil_zeile(ui, k) } return }
            for (i, p) in platten.iter().enumerate() { let l: Vec<&Koerper> = alle.iter().filter(|k| k.info["platte"].as_u64() == Some(i as u64)).collect(); if l.is_empty() { continue } ui.add_space(8.0); let r = stil::h3(ui, format!("{}  {}", p["nr"], if s(p, "name").is_empty() { s(p, "inhalt") } else { s(p, "name") })); if self.kann_teile() { r.interact(Sense::click()).context_menu(|ui| self.platten_menue(ui, i)); } for k in l { self.teil_zeile(ui, k) } }
            let l: Vec<&Koerper> = alle.iter().filter(|k| k.info["platte"].is_null()).collect(); if !l.is_empty() { ui.add_space(8.0); stil::h3(ui, t!("Neben den Platten")); for k in l { self.teil_zeile(ui, k) } }
        }))
    }
    fn teil_zeile(&mut self, ui: &mut Ui, k: &Koerper) {
        let f = farben(ui.ctx()); let gew = self.w.koerper.as_ref() == Some(&k.id); let aus = self.w.aus.contains(&k.id); let taten = !self.teil_taten(k).is_empty(); let menue = Id::unique(("tm", &k.id));
        let r = zeile(ui, &k.name, gew, 32.0, |ui| {
            if taten { let b = nur(sy::MEHR, t!("Mehr")).klein().zeig(ui); Popup::menu(&b).id(menue).show(|ui| self.teil_menue(ui, k)); } if nur(if aus { sy::ZU } else { sy::AUGE }, if aus { t!("Wieder zeigen") } else { t!("Ausblenden (fehlt dann auch beim Export)") }).klein().zeig(ui).clicked() { let id = k.id.clone(); self.tu(move |st| { if !st.w.aus.remove(&id) { st.w.aus.insert(id); } st.zeige_koerper() }) }
            if k.info["art"] == "netz" { stil::leise(ui, t!("Netz")).on_hover_text(t!("Netz: Runden, Fasen und Aushöhlen gehen hier nicht")); } if let Some(n) = k.info["stuecke"].as_u64().filter(|n| *n > 1) { ui.add(Label::new(RichText::new(f!("{n} Stücke")).font(stil::normal(12.5)).color(f.gelb))).on_hover_text(t!("Der Körper besteht aus mehreren Stücken, die sich nicht berühren")); } if !k.netz.mal.is_empty() { stil::leise(ui, t!("bemalt")).on_hover_text(t!("In Bambu Studio mit mehreren Farben bemalt")); }
            ui.with_layout(Layout::left_to_right(Align::Center), |ui| { self.filament_punkt(ui, k); let t = RichText::new(&k.name).color(if aus { f.leise } else { f.tinte }); ui.add(Label::new(if aus { t.strikethrough() } else { t }).truncate()); });
        });
        if r.clicked() { self.w.koerper = if gew { None } else { Some(k.id.clone()) }; self.a.wahl.clear(); self.w.aktiv = None; self.a.greifer = None } if taten { r.context_menu(|ui| self.teil_menue(ui, k)); }
    }

    // ---------- Rechte Spalte: Werte ----------
    pub fn werte_spalte(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); ui.spacing_mut().item_spacing = vec2(6.0, 8.0); if let Some(i) = self.w.aktiv.as_ref().and_then(|a| liste(&self.doc, "schritte").iter().position(|x| s(x, "id") == a)) { return self.schritt_felder(ui, i) }
        let paare = |ui: &mut Ui, l: &[(&str, String)]| for (a, b) in l { ui.horizontal(|ui| { stil::text(ui, *a, stil::normal(14.0), f.leise); stil::rechts(ui, |ui| stil::text(ui, b, stil::normal(14.0), f.tinte)) }); };
        let w = &self.a.wahl; if let Some(e) = w.first().filter(|e| !e.info.is_null()) {
            let i = &e.info; let p3 = |v: &Value| [0, 1, 2].map(|k| zahl_de(v[k].as_f64().unwrap_or(0.0))).join(" | "); let mut d = vec![]; let r = i["r"].as_f64().filter(|r| *r > 0.0); let sum = |k: &str| w.iter().map(|x| z(&x.info, k)).sum::<f64>();
            let t = if e.was == Was::Kante { d.push((t!("Länge"), f!("{} mm", zahl_de(sum("l"))))); if let Some(r) = r.filter(|_| w.len() == 1) { d.push((t!("Durchmesser"), f!("{} mm", zahl_de(2.0 * r)))); d.push((t!("Mitte"), p3(&i["z"]))) } if w.len() > 1 { f!("{} Kanten", w.len()) } else if r.is_some() { t!("Runde Kante").into() } else { t!("Kante").into() } }
                else { d.push((t!("Fläche"), f!("{} mm²", de(sum("a"), 1)))); if let Some(r) = r { d.push((t!("Durchmesser"), f!("{} mm", zahl_de(2.0 * r)))) } d.push((t!("Mitte"), p3(&i["c"]))); if w.len() > 1 { f!("{} Flächen", w.len()) } else { match s(i, "art") { "PLANE" => t!("Ebene Fläche"), "CYLINDER" => t!("Zylinderfläche"), _ => t!("Fläche") }.into() } };
            stil::h2(ui, t); paare(ui, &d); if let Some(k) = self.a.koerper.iter().find(|k| k.id == e.koerper) { stil::leise(ui, f!("Körper: {}", k.name)); } if w.len() == 1 { stil::leise(ui, t!("Mit Umschalt mehrere auswählen.")); } return
        }
        if self.a.koerper.is_empty() { if self.hat_doc() { stil::h2(ui, t!("So geht’s los")); for t in [t!("Am einfachsten beschreibst du Claude, was du brauchst."), t!("Oder links auf „Selbst bauen“ klicken und oben mit „Skizze“ oder „Quader“ beginnen."), t!("Danach Kanten oder Flächen anklicken: Es erscheinen die passenden Werkzeuge."), t!("Vorhandene STL-, 3MF- oder STEP-Dateien einfach ins Fenster ziehen.")] { stil::text(ui, t, stil::normal(14.0), f.leise); } } return }
        let k = self.w.koerper.as_ref().and_then(|i| self.a.koerper.iter().find(|k| &k.id == i)); for q in k.map_or(&self.a.koerper[..self.a.koerper.len().min(30)], std::slice::from_ref) { let r = rahmen6(q); stil::h2(ui, &q.name); let mut l = vec![(t!("Maße"), f!("{} mm", [0, 1, 2].map(|i| de(r[i + 3] - r[i], 1)).join(" × "))), (t!("Volumen"), f!("{} cm³", zahl_de(z(&q.info, "volumen") / 1000.0)))]; if z(&q.info, "dreiecke") > 0.0 { l.push((t!("Dreiecke"), de(z(&q.info, "dreiecke"), 0))) } paare(ui, &l) }
        if self.datei.is_object() { stil::leise(ui, s(&self.datei, "pfad")); }
    }
    fn schritt_felder(&mut self, ui: &mut Ui, nr: usize) {
        let f = farben(ui.ctx()); let mut x = self.doc["schritte"][nr].take(); let id = s(&x, "id").to_owned(); let typ = s(&x, "typ").to_owned(); let we = self.werte().clone(); let koerper: Vec<(String, String)> = self.a.koerper.iter().map(|k| (k.id.clone(), k.name.clone())).collect(); let mut weg = false;
        ui.horizontal(|ui| { let mut n = match &self.w.schritt_name { Some((i, n)) if *i == id => n.clone(), _ => s(&x, "name").to_owned() }; let r = ui.add(stil::eingabe(&mut n, "").font(stil::dick(14.0)).id_salt("sname").desired_width(ui.available_width() - 76.0)); if r.changed() { self.w.schritt_name = Some((id.clone(), n)) } if r.lost_focus() { if let Some((i, n)) = self.w.schritt_name.take() { if i == id { x["name"] = json!(if n.trim().is_empty() { st::name(&typ) } else { n.trim() }) } } }
            if nur(sy::KOPIE, t!("Duplizieren (Strg+D)")).zeig(ui).clicked() { let i = id.clone(); self.tu(move |st| st.dupliziere_schritt(&i)) } if nur(sy::WEG, t!("Schritt löschen (Entf)")).zeig(ui).clicked() { weg = true } });
        let fe = s(&self.w.erg["fehler"], &id); if !fe.is_empty() { stil::text(ui, fe, stil::normal(14.0), f.rot); } let mut p = x["p"].take(); let voll = ui.available_width();
        if grund(&typ) {
            if let Some(k) = gruppe(ui, &[("neu", t!("Neu"), t!("Eigener Körper")), ("plus", t!("Dazu"), t!("Mit dem Körper vereinen")), ("minus", t!("Weg"), t!("Vom Körper abziehen")), ("schnitt", t!("Schnitt", "Intersect"), t!("Nur die Überschneidung behalten"))], s(&p, "op")) { p["op"] = json!(k); if p["af"] == true { p["tief"] = json!(k == "minus" || k == "schnitt") } if k != "neu" && (s(&p, "ziel").is_empty() || s(&p, "ziel") == id) { p["ziel"] = json!(koerper.iter().find(|k| k.0 != id).map_or("", |k| &k.0)) } }
            if p["op"] != "neu" { let mut l = vec![(String::new(), t!("Letzter").to_owned())]; l.extend(koerper.iter().filter(|k| k.0 != id).cloned()); feld(ui, t!("Körper", "Body"), |ui| { auswahl(ui, "ziel", &mut p["ziel"], &l); }) }
        }
        if typ == "skizze" && knopf(sy::STIFT, t!("Skizze bearbeiten")).haupt().breit(voll).zeig(ui).clicked() { let mut y = x.clone(); y["p"] = p.clone(); let i = id.clone(); self.zeichne_skizze(&y, None, move |st, f| if let Some(x) = st.doc["schritte"].as_array_mut().into_iter().flatten().find(|x| s(x, "id") == i) { x["p"]["formen"] = f }) }
        for q in liste(st::typ(&typ), "f") {
            if !st::gilt(q, &p) { continue } let k = s(q, "k"); let l = if typ == "loch" && k == "dk" && p["art"] == "mutter" { t!("Schlüsselweite") } else { wort(s(q, "l")) };
            match s(q, "art") {
                "zahl" => feld(ui, l, |ui| { let b = ui.available_width(); zahlfeld(ui, &mut p[k], l, Some(s(q, "e")), &we, b); }),
                "wahl" => { let o: Vec<(String, String)> = liste(q, "o").iter().map(|o| (text(&o[0]), wort(&text(&o[1])).to_owned())).collect(); let mut neu = false; feld(ui, l, |ui| neu = auswahl(ui, k, &mut p[k], &o)); if neu && typ == "loch" { st::norm(&mut p) } }
                "norm" => { let mut o = vec![(String::new(), t!("Eigenes Maß").to_owned())]; o.extend(st::normen().into_iter().map(|n| (n.into(), n.into()))); let mut neu = false; feld(ui, l, |ui| neu = auswahl(ui, k, &mut p[k], &o)); if neu { st::norm(&mut p) } }
                "ja" => { let mut an = p[k] == true; let r = ui.checkbox(&mut an, l); testzugang::merke(ui, l, r.rect); if r.changed() { p[k] = json!(an) } }
                "ziel" => { let mut o = vec![(String::new(), t!("Letzter").to_owned())]; o.extend(koerper.iter().cloned()); feld(ui, l, |ui| { auswahl(ui, k, &mut p[k], &o); }) }
                "quelle" => { let mut o: Vec<(String, String)> = koerper.iter().map(|k| (k.0.clone(), f!("Körper: {}", k.1))).collect(); o.extend(liste(&self.doc, "schritte").iter().take(nr).filter(|x| s(x, "typ") == "loch" || grund(s(x, "typ")) && x["p"]["op"] != "neu").map(|x| (s(x, "id").into(), f!("Schritt: {}", s(x, "name"))))); feld(ui, l, |ui| { auswahl(ui, k, &mut p[k], &o); }) }
                "text" => feld(ui, l, |ui| { let mut t = text(&p[k]); let r = ui.add(stil::eingabe(&mut t, "").id_salt((k, &id)).desired_width(ui.available_width())); testzugang::merke(ui, l, r.rect); if r.changed() { p[k] = json!(t) } }),
                "fest" => feld(ui, l, |ui| { stil::text(ui, s(&p, k).replace("import/", ""), stil::normal(14.0), f.tinte); }),
                "anzahl" => { let n = liste(&p, k).len(); feld(ui, l, |ui| { stil::text(ui, if n > 0 { f!("{n} gewählt") } else { let t = s(q, "leer"); if t.is_empty() { t!("nichts gewählt").into() } else { wort(t).to_owned() } }, stil::normal(14.0), f.leise); }) }
                "code" => { let mut t = match &self.w.code_text { Some((i, t)) if *i == id => t.clone(), _ => text(&p[k]) }; let r = ui.add(TextEdit::multiline(&mut t).code_editor().desired_rows(14).desired_width(f32::INFINITY)); testzugang::merke(ui, l, r.rect); self.mehrzeilig |= r.has_focus(); if r.changed() { self.w.code_text = Some((id.clone(), t)) } if r.lost_focus() { if let Some((i, t)) = self.w.code_text.take() { if i == id { p[k] = json!(t) } } } stil::leise(ui, t!("Wird beim Verlassen des Feldes ausgeführt. Es gelten alle Befehle aus deiner modell.py. Nur eigenen Code verwenden.")); }
                "pfad" => { drei(ui, |ui, i, _| { stil::leise(ui, ["x", "y", "z"][i]); }); let n = liste(&p, k).len(); for j in 0..n { drei(ui, |ui, i, b| { zahlfeld(ui, &mut p[k][j][i], &f!("Punkt {} {}", j + 1, ["x", "y", "z"][i]), None, &we, b); }) } ui.horizontal_wrapped(|ui| { if let Some(a) = p[k].as_array_mut() { if knopf(None, t!("Punkt hinzufügen")).zeig(ui).clicked() { let mut q = a[n - 1].clone(); q[0] = json!(plus(&text(&q[0]), 20.0, &we)); a.push(q) } if n > 2 && knopf(None, t!("Letzten entfernen")).zeig(ui).clicked() { a.pop(); } } }); }
                _ => {}
            }
        }
        if st::typ(&typ)["lage"] == 1 {
            if grund(&typ) && ["minus", "schnitt"].contains(&s(&p, "op")) { let mut an = p["tief"] == true; if ui.checkbox(&mut an, t!("In die Fläche hinein statt heraus")).changed() { p["tief"] = json!(an) } } ui.add_space(6.0);
            stil::h3(ui, if typ == "verschieben" { t!("Verschiebung") } else { t!("Lage") }); for r in ["", "r"] { if r == "r" { stil::h3(ui, t!("Drehung (°)")); } drei(ui, |ui, i, b| { let a = ["x", "y", "z"][i]; ui.vertical(|ui| { ui.spacing_mut().item_spacing.y = 2.0; stil::leise(ui, a); zahlfeld(ui, &mut p[format!("{r}{a}")], &if r.is_empty() { f!("Lage {a}") } else { f!("Drehung {a}") }, None, &we, b); }); }) }
            if grund(&typ) || typ == "loch" { if let Some(k) = gruppe(ui, &[("s", t!("Schieben (G)"), ""), ("d", t!("Drehen (R)"), "")], if self.a.dreh { "d" } else { "s" }) { self.a.dreh = k == "d" } }
        }
        let info = s(st::typ(&typ), "info"); if !info.is_empty() { stil::leise(ui, wort(info)); } x["p"] = p; self.doc["schritte"][nr] = x; if weg { self.loesche_schritt(&id) }
    }

    // ---------- Werkzeuge und Auswahl ----------
    pub fn werkzeuge(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx());
        Panel::top("werkzeuge").show_separator_line(false).frame(Frame::new().fill(f.flaeche).inner_margin(Margin::symmetric(8, 6)).stroke(Stroke::new(1.0, f.linie))).show(ui, |ui| ui.horizontal_wrapped(|ui| {
            ui.spacing_mut().item_spacing = vec2(4.0, 4.0); let b = |ui: &mut Ui, t: &'static str, st: &mut Studio| if knopf(st::symbol(t), st::name(t)).zeig(ui).clicked() { st.tu(move |st| st.neuer_schritt(t)) }; let mehr = |ui: &mut Ui, n: &str, l: &[&'static str], st: &mut Studio| { let k = knopf(sy::PFEIL, n).dahinter().zeig(ui); Popup::menu(&k).show(|ui| { ui.spacing_mut().item_spacing.y = 0.0; for t in l { let (sym, n) = if *t == "datei" { (st::symbol("import"), t!("STL, 3MF oder STEP importieren")) } else { (st::symbol(t), st::name(t)) }; if knopf(sym, n).still().links().breit(260.0).zeig(ui).clicked() { let t = *t; st.tu(move |st| if t == "datei" { st.import_dialog() } else { st.neuer_schritt(t) }); ui.close() } } }); };
            for t in ["skizze", "quader", "zylinder", "text"] { b(ui, t, self) } mehr(ui, t!("Weitere Körper"), &["rohr", "kegel", "kugel", "torus", "prisma", "keil", "uebergang", "pfad", "gewinde", "code", "datei"], self); let (r, _) = ui.allocate_exact_size(vec2(9.0, 32.0), Sense::hover()); ui.painter().vline(r.center().x, r.y_range().shrink(4.0), Stroke::new(1.0, f.linie));
            for t in ["loch", "rundung", "fase", "aushoehlen"] { b(ui, t, self) } mehr(ui, t!("Ändern"), &["ziehen", "muster", "kreismuster", "spiegeln", "verschieben", "verbinden", "schneiden", "auflegen", "loeschen"], self);
        }));
    }
    pub fn kontext(&mut self, ui: &Ui, r: Rect) {
        if self.hat_doc() && !self.selbst() { return }
        let mut l: Vec<(&'static str, &'static str, Result<&'static str, TeilTat>)> = vec![]; let w = self.a.wahl.first().cloned();
        if !self.hat_doc() { if let Some(k) = self.teil_da() { l.extend(self.teil_taten(k).into_iter().map(|(t, s, n)| (s, n, Err(t)))) } } else if let Some(w) = &w { let mut b = |t: &'static str, n: &'static str| l.push((st::symbol(t), if n.is_empty() { st::name(t) } else { n }, Ok(t))); let ex = !w.info.is_null();
            if w.was == Was::Kante { b("rundung", ""); b("fase", ""); if w.info["z"].is_array() { b("loch", t!("Loch in der Mitte")) } } else if eben(Some(w)) { b("skizze", t!("Skizze hier")); b("loch", t!("Loch hier")); if ex { b("ziehen", "") } b("text", t!("Text")); if ex { b("aushoehlen", t!("Hier offen aushöhlen")); b("rundung", t!("Kanten runden")) } b("auflegen", "") } else { b("loch", t!("Loch hier")); if ex { b("rundung", t!("Kanten runden")) } } }
        if l.is_empty() || !self.dialoge.is_empty() || self.skizze.is_some() { return } let f = farben(ui.ctx()); let id = self.teil_da().map(|k| k.id.clone()).unwrap_or_default();
        Area::new(Id::unique("kontext")).fixed_pos(pos2(r.center().x, r.bottom() - 14.0)).pivot(Align2::CENTER_BOTTOM).order(Order::Middle).constrain_to(r).show(ui.ctx(), |ui| Frame::new().fill(f.flaeche).stroke(Stroke::new(1.0, f.linie)).corner_radius(8.0).inner_margin(5.0).shadow(epaint::Shadow { offset: [0, 4], blur: 16, spread: 0, color: Color32::from_black_alpha(51) }).show(ui, |ui| { ui.set_max_width(r.width() * 0.94); ui.horizontal_wrapped(|ui| { ui.spacing_mut().item_spacing = vec2(4.0, 4.0); for (sym, n, t) in l { let k = knopf(sym, n); if (if t == Err(TeilTat::Loeschen) { k.weg() } else { k }).zeig(ui).clicked() { let id = id.clone(); self.tu(move |st| match t { Ok(t) => st.neuer_schritt(t), Err(t) => st.teil_tat(&id, t) }) } } }) }));
    }
    pub fn tasten(&mut self, ctx: &Context) {
        if !self.dialoge.is_empty() || self.skizze.is_some() || matches!(self.modus, Modus::Bibliothek | Modus::Markt) { return } let feld = ctx.egui_wants_keyboard_input(); let doc = self.hat_doc(); let mehrz = self.mehrzeilig;
        let (zu, vo, si, du) = ctx.input_mut(|i| { let vo = !mehrz && (i.consume_key(Modifiers::COMMAND | Modifiers::SHIFT, Key::Z) || i.consume_key(Modifiers::COMMAND, Key::Y)); (!mehrz && (doc || !feld) && i.consume_key(Modifiers::COMMAND, Key::Z), vo, i.consume_key(Modifiers::COMMAND, Key::S), !feld && i.consume_key(Modifiers::COMMAND, Key::D)) });
        if (zu || vo) && doc { if feld { ctx.memory_mut(|m| if let Some(i) = m.focused() { m.surrender_focus(i) }) } self.rueckgaengig(vo) } else if zu { self.teil_zurueck() } if si { if doc { self.w.dreckig = true; self.sichere_dann(|_| {}) } else if self.offen() { self.speichern_dialog() } } if feld { return } if self.vor_aktiv() { self.vor_tausch(); self.ansicht_tasten(ctx); if ctx.input(|i| i.key_pressed(Key::Escape)) { self.a.wahl.clear(); self.a.miss(None) } return self.vor_tausch() } if du { if let Some(a) = self.w.aktiv.clone() { self.dupliziere_schritt(&a) } }
        let t = |k: Key| ctx.input(|i| i.key_pressed(k) && i.modifiers.is_none()); if t(Key::Escape) { self.w.aktiv = None; self.a.greifer = None; self.a.wahl.clear() } if doc { if let Some(i) = self.w.aktiv.as_ref().and_then(|a| liste(&self.doc, "schritte").iter().position(|x| s(x, "id") == a)) { let (h, r) = ctx.input_mut(|i| (i.consume_key(Modifiers::ALT, Key::ArrowUp), i.consume_key(Modifiers::ALT, Key::ArrowDown))); if h && i > 0 { self.verschiebe(i, i - 1) } if r && i + 1 < liste(&self.doc, "schritte").len() { self.verschiebe(i, i + 1) } } } let (entf, rueck) = (t(Key::Delete), t(Key::Backspace));
        if (entf || rueck) && doc && self.w.aktiv.is_some() { let a = self.w.aktiv.clone().unwrap(); self.loesche_schritt(&a) } else if entf { if let Some(k) = self.teil_da().map(|k| k.id.clone()).filter(|_| doc || self.kann_teile()) { self.teil_tat(&k, TeilTat::Loeschen) } else if self.ist_code() && self.w.zurueck.is_none() && !s(&self.datei, "rel").is_empty() { let d = self.datei.clone(); self.loesche_datei(d) } }
        self.ansicht_tasten(ctx); if t(Key::G) { self.a.dreh = false } if t(Key::R) { self.a.dreh = true }
    }
    fn ansicht_tasten(&mut self, ctx: &Context) {
        let t = |k: Key| ctx.input(|i| i.key_pressed(k) && i.modifiers.is_none()); if t(Key::F) { self.a.zeig_alles(None) } for (k, r) in [(Key::Num1, [1.0, -1.4, 0.9]), (Key::Num2, [0.0, -1.0, 1e-4]), (Key::Num3, [1.0, 0.0, 1e-4]), (Key::Num4, [0.0, -1e-4, 1.0])] { if t(k) { self.a.zeig_alles(Some(r)) } }
    }

    // ---------- Import ----------
    pub fn import_dialog(&mut self) { self.waehle_dateien(t!("STL, 3MF oder STEP importieren"), &["stl", "3mf", "step", "stp"], |st, l| st.import(l)) }
    pub fn import(&mut self, l: Vec<String>) {
        let mut l: Vec<String> = l.into_iter().filter(|p| ["stl", "3mf", "step", "stp"].iter().any(|e| p.to_lowercase().ends_with(&format!(".{e}")))).collect(); if l.is_empty() { return } let p = l.remove(0); let name = std::path::Path::new(&p).file_stem().map(|n| n.to_string_lossy().into_owned()).unwrap_or(t!("Import").into());
        let rein = move |st: &mut Studio| { let id = st.id.clone(); st.api("import", json!({"id": id, "pfad": p}), move |st, r| { if st.id == id { st.import_schritte(r); st.import(l) } }) }; if self.hat_doc() { rein(self) } else { self.api("neu", json!({"name": name}), move |st, r| { let id = s(&r, "id").to_owned(); st.oeffne_dann(&id, rein) }) }
    }
    pub fn oeffne_dann(&mut self, id: &str, f: impl FnOnce(&mut Studio) + 'static) { let id = id.to_owned(); self.sichere_dann(move |st| st.api("laden", json!({"id": id}), move |st, r| { st.offen_geladen(&id, r); f(st) })) }
    pub fn import_schritte(&mut self, i: Value) {
        let t = liste(&i, "teile"); let neu: Vec<Value> = if t.len() > 40 { vec![json!({"name": t!("Alle Teile"), "teil": ""})] } else { t.iter().enumerate().map(|(n, x)| { let mut x = x.clone(); x["teil"] = json!(if t.len() > 1 { n.to_string() } else { String::new() }); x }).collect() }; let Some(e) = neu.first() else { return };
        if !s(e, "farbe").is_empty() && !s(e, "profil").is_empty() && liste(&self.doc, "schritte").is_empty() && liste(&self.doc, "filamente").len() == 1 && neu.iter().all(|x| x["farbe"] == e["farbe"]) { self.doc["filamente"] = json!([{"profil": e["profil"], "farbe": e["farbe"]}]) } let bunt = neu.iter().any(|x| x["farbe"] != e["farbe"]); if !self.doc["filament"].is_object() { self.doc["filament"] = json!({}) }
        for t in &neu { let mut p = json!({"datei": i["datei"], "teil": t["teil"], "op": "neu"}); if t["ort"].is_array() { p["x"] = json!(rund(z_i(&t["ort"], 0))); p["y"] = json!(rund(z_i(&t["ort"], 1))) } let mut x = self.schritt_neu("import", p); x["name"] = t["name"].clone(); let id = s(&x, "id").to_owned(); if bunt && !s(t, "farbe").is_empty() { let n = self.filament_fuer(s(t, "farbe"), s(t, "profil")); self.doc["filament"][&id] = json!(n) } if let Some(l) = self.doc["schritte"].as_array_mut() { l.push(x) } self.w.aktiv = Some(id) } self.w.passt = true
    }
    fn filament_fuer(&mut self, farbe: &str, profil: &str) -> usize { let Some(l) = self.doc["filamente"].as_array_mut() else { return 1 }; let p = if profil.is_empty() { s(&l[0], "profil").to_owned() } else { profil.into() }; if let Some(i) = l.iter().position(|f| s(f, "farbe").eq_ignore_ascii_case(farbe) && s(f, "profil") == p) { return i + 1 } l.push(json!({"profil": p, "farbe": farbe.to_uppercase()})); l.len() }
    /// Speicherort im Windows-Dialog wählen
    pub fn waehle_ziel(&mut self, name: &str, art: &str, f: impl FnOnce(&mut Studio, String) + 'static) {
        if self.test_an.is_some() { if let Ok(o) = std::env::var("STUDIO_ZIEL") { return f(self, format!("{o}\\{name}.{art}")) } } // Testzugang: ohne Dialog
        let (tx, rx) = std::sync::mpsc::channel(); let (n, a, ctx) = (format!("{name}.{art}"), art.to_owned(), self.ctx.clone()); std::thread::spawn(move || { let r = rfd::FileDialog::new().set_title(t!("Speichern unter")).add_filter(a.to_uppercase(), &[&a]).set_file_name(n).save_file(); let _ = tx.send(r.into_iter().map(|p| p.to_string_lossy().into_owned()).collect()); ctx.request_repaint() }); self.gewaehlt = Some((rx, Box::new(move |st, l| if let Some(z) = l.into_iter().next() { f(st, z) })))
    }
    /// Dateien im Windows-Dialog wählen, ohne das Fenster anzuhalten
    pub fn waehle_dateien(&mut self, titel: &str, arten: &[&str], f: impl FnOnce(&mut Studio, Vec<String>) + 'static) { let (tx, rx) = std::sync::mpsc::channel(); let (t, a, ctx) = (titel.to_owned(), arten.iter().map(|a| a.to_string()).collect::<Vec<_>>(), self.ctx.clone()); std::thread::spawn(move || { let r = rfd::FileDialog::new().set_title(t).add_filter(t!("Dateien"), &a).pick_files().unwrap_or_default(); let _ = tx.send(r.into_iter().map(|p| p.to_string_lossy().into_owned()).collect()); ctx.request_repaint() }); self.gewaehlt = Some((rx, Box::new(f))) }
}
pub fn z_i(v: &Value, i: usize) -> f64 { v[i].as_f64().unwrap_or(0.0) }

// ---------- Bausteine der Spalten ----------
pub fn block<R>(ui: &mut Ui, f: impl FnOnce(&mut Ui) -> R) -> R { let r = Frame::new().inner_margin(10.0).show(ui, |ui| { ui.set_width(ui.available_width()); f(ui) }); ui.painter().hline(r.response.rect.x_range(), r.response.rect.bottom(), Stroke::new(1.0, farben(ui.ctx()).linie)); r.inner }
/// Aufklappbarer Abschnitt mit Überschrift
pub fn klappe(ui: &mut Ui, salz: &str, titel: &str, offen: bool, f: impl FnOnce(&mut Ui)) {
    let id = ui.make_persistent_id(("klappe", salz, offen)); let mut z = collapsing_header::CollapsingState::load_with_default_open(ui.ctx(), id, offen); let fa = farben(ui.ctx()); let g = ui.painter().layout(titel.to_owned(), stil::serifen(15.0), fa.tinte, ui.available_width() - 20.0); let (r, a) = ui.allocate_exact_size(vec2(ui.available_width(), g.size().y + 6.0), Sense::click()); testzugang::merke(ui, titel, r);
    let m = pos2(r.left() + 6.0, r.center().y); let v = if z.is_open() { [vec2(-4.0, -2.0), vec2(0.0, 2.5), vec2(4.0, -2.0)] } else { [vec2(-2.0, -4.0), vec2(2.5, 0.0), vec2(-2.0, 4.0)] }; ui.painter().add(Shape::line(v.iter().map(|v| m + *v).collect(), Stroke::new(1.6, fa.leise))); ui.painter().galley(r.min + vec2(18.0, 3.0), g, fa.tinte);
    if a.on_hover_cursor(CursorIcon::PointingHand).clicked() { z.toggle(ui) } z.show_body_unindented(ui, f); z.store(ui.ctx());
}
pub fn symbol(ui: &mut Ui, d: &str, c: Color32) { let (r, _) = ui.allocate_exact_size(Vec2::splat(18.0), Sense::hover()); sy::male(ui.painter(), d, r, c) }
/// Anklickbare Zeile; der Inhalt beginnt rechts mit den Knöpfen
pub fn zeile(ui: &mut Ui, name: &str, an: bool, hoch: f32, inhalt: impl FnOnce(&mut Ui)) -> Response {
    let f = farben(ui.ctx()); let (r, a) = ui.allocate_exact_size(vec2(ui.available_width(), hoch), Sense::click_and_drag()); testzugang::merke(ui, name, Rect::from_min_max(r.min, pos2(r.left() + r.width() * 0.5, r.bottom()))); if ui.is_rect_visible(r) { if an || ui.rect_contains_pointer(r) { ui.painter().rect(r.shrink(0.5), 8.0, f.hauch, Stroke::new(1.0, if an { f.akzent } else { Color32::TRANSPARENT }), StrokeKind::Middle); } let mut c = ui.new_child(UiBuilder::new().id_salt(("zeile", name, r.top() as i32)).max_rect(Rect::from_min_max(r.min + vec2(6.0, 0.0), r.max - vec2(4.0, 0.0))).layout(Layout::right_to_left(Align::Center))); c.spacing_mut().item_spacing.x = 4.0; inhalt(&mut c) } a.on_hover_cursor(CursorIcon::PointingHand)
}
pub fn feld<R>(ui: &mut Ui, l: &str, f: impl FnOnce(&mut Ui) -> R) { let fa = farben(ui.ctx()); ui.horizontal(|ui| { ui.allocate_ui_with_layout(vec2(108.0, 32.0), Layout::left_to_right(Align::Center), |ui| { ui.set_min_width(108.0); ui.set_max_width(108.0); stil::text(ui, l, stil::normal(14.0), fa.leise) }); f(ui) }); }
pub fn drei(ui: &mut Ui, mut f: impl FnMut(&mut Ui, usize, f32)) { ui.horizontal_top(|ui| { ui.spacing_mut().item_spacing.x = 4.0; let b = (ui.available_width() - 8.0) / 3.0; for i in 0..3 { ui.allocate_ui_with_layout(vec2(b, 20.0), Layout::top_down(Align::Min), |ui| { ui.set_width(b); f(ui, i, b) }); } }); }
pub fn auswahl(ui: &mut Ui, salz: &str, w: &mut Value, l: &[(String, String)]) -> bool { let alt = text(w); let mut neu = alt.clone(); let r = ComboBox::from_id_salt(salz).width(ui.available_width() - 4.0).truncate().selected_text(l.iter().find(|x| x.0 == alt).map_or(alt.as_str(), |x| &x.1)).show_ui(ui, |ui| for (k, t) in l { let r = ui.selectable_value(&mut neu, k.clone(), t); testzugang::merke(ui, t, r.rect) }); testzugang::merke(ui, salz, r.response.rect); if neu != alt { *w = json!(neu); true } else { false } }
/// Knöpfe nebeneinander, einer davon gedrückt
pub fn gruppe(ui: &mut Ui, l: &[(&'static str, &str, &str)], an: &str) -> Option<&'static str> { let mut r = None; ui.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 2.0; let b = (ui.available_width() - 2.0 * (l.len() - 1) as f32) / l.len() as f32; for (k, t, h) in l { if knopf(None, t).an(an == *k).breit(b).titel(h).zeig(ui).clicked() { r = Some(*k) } } }); r }
/// Zahlenfeld, in dem auch Formeln stehen dürfen. Pfeiltasten ändern um 1, mit Umschalt 0,1, mit Strg 10
pub fn zahlfeld(ui: &mut Ui, v: &mut Value, name: &str, einheit: Option<&str>, werte: &Value, breite: f32) -> Response {
    let f = farben(ui.ctx()); let mut t = text(v); let x = rechne(&t, werte); let formel = !ist_zahl(&t); let gut = x.is_finite(); let info = match einheit { None => String::new(), Some(_) if formel && gut => format!("= {}", zahl_de(x)), Some(e) if !formel => e.to_owned(), _ => String::new() };
    let gal = ui.painter().layout_no_wrap(info, stil::normal(12.0), f.leise); let rand = if gal.size().x > 0.0 { gal.size().x as i8 + 8 } else { 0 }; let id = ui.make_persistent_id(("zahl", name)); let vorher = ui.memory(|m| m.has_focus(id));
    if vorher && !formel { let d = ui.input_mut(|i| { let s = if i.modifiers.shift { 0.1 } else if i.modifiers.command { 10.0 } else { 1.0 }; let m = i.modifiers; if i.consume_key(m, Key::ArrowUp) { s } else if i.consume_key(m, Key::ArrowDown) { -s } else { 0.0 } }); if d != 0.0 { t = rund(rechne(&t, werte) + d); *v = json!(t) } }
    if !gut { let s = &mut ui.visuals_mut().widgets; for w in [&mut s.inactive, &mut s.hovered] { w.bg_stroke.color = f.rot } }
    let mut a = TextEdit::singleline(&mut t).id(id).margin(Margin { left: 7, right: 7 + rand, top: 6, bottom: 6 }).desired_width(breite).show(ui); if !gut { let g = ui.ctx().global_style(); ui.visuals_mut().widgets = g.visuals.widgets.clone() } let r = a.response.response; ui.painter().galley(pos2(r.rect.right() - 7.0 - gal.size().x, r.rect.center().y - gal.size().y / 2.0), gal, f.leise); testzugang::merke(ui, name, r.rect);
    if r.gained_focus() { a.state.cursor.set_char_range(Some(text::CCursorRange::two(text::CCursor::new(0), text::CCursor::new(t.chars().count())))); a.state.store(ui.ctx(), id) } if r.changed() { *v = json!(t) } r
}
