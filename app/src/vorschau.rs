//! Reiter „Vorschauen“: der fertige Aufbau mit allem, was dazugehört, auch mit Dingen, die nicht gedruckt werden
use texte::{f, t};
use crate::{ansicht::{koerper_aus, Ansicht}, bilder, liste, s, stil::{self, farben, knopf, nur}, symbole as sy, testzugang, werkstatt::{block, zeile, Reiter}, z, Studio};
use eframe::egui::*;
use serde_json::{json, Value};
use std::collections::{BTreeSet, HashMap};

/// Stand des Reiters für das offene Projekt
#[derive(Default)] pub struct Vor { pub an: bool, geladen: bool, liste: Vec<Value>, id: String, info: Value, a: Option<Ansicht>, aus: BTreeSet<u64>, laedt: bool, fehler: String, rev: Value, soll: String }
fn richtung(b: &str) -> [f32; 3] { match b { "vorne" => [0.0, -1.0, 1e-4], "hinten" => [0.0, 1.0, 1e-4], "links" => [-1.0, 0.0, 1e-4], "rechts" => [1.0, 0.0, 1e-4], "oben" => [0.0, -1e-4, 1.0], "unten" => [0.0, -1e-4, -1.0], _ => [1.0, -1.4, 0.9] } }
/// Zusammenfassung eines Eintrags: „4 Teile, 1 Umgebung“
fn umfang(v: &Value) -> String { let n = liste(v, "teile").len(); let u = z(v, "fremd") as usize; format!("{n} {}{}", if n == 1 { t!("Teil") } else { t!("Teile") }, match u { 0 => String::new(), u if u == n => t!(", nur Umgebung").into(), u => f!(", {u} Umgebung") }) }

impl Studio {
    /// Gibt es den Reiter gerade?
    fn vor_moeglich(&self) -> bool { self.id.is_some() && self.w.zurueck.is_none() && (self.hat_doc() || self.ist_code()) }
    /// Steht in der 3D-Ansicht eine Vorschau statt des Modells?
    pub fn vor_aktiv(&self) -> bool { self.w.vor.an && self.w.vor.a.is_some() && self.vor_moeglich() }
    /// Ansicht des Modells und der Vorschau vertauschen. Immer paarweise um das Zeichnen herum aufrufen
    pub fn vor_tausch(&mut self) { if let Some(a) = &mut self.w.vor.a { std::mem::swap(a, &mut self.a) } }
    pub fn vor_reiter(&mut self, ui: &mut Ui) {
        if !self.vor_moeglich() { return } if !self.w.vor.geladen { self.vor_lade(String::new()) } let an = self.w.vor.an; let n = self.w.vor.liste.len(); let t = if n > 0 { f!("Vorschauen ({n})") } else { t!("Vorschauen").into() };
        block(ui, |ui| ui.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 2.0; let b = ui.available_width(); if knopf(None, t!("Modell")).an(!an).breit(b * 0.4).zeig(ui).clicked() { self.vor_schalte(false) } if knopf(None, &t).an(an).breit(ui.available_width()).titel(t!("Das Teil zusammengebaut und mit seiner Umgebung ansehen")).zeig(ui).clicked() { self.vor_schalte(true) } }));
    }
    pub fn vor_schalte(&mut self, an: bool) { self.w.vor.an = an; if an && self.w.vor.id.is_empty() { if let Some(i) = self.w.vor.liste.first().map(|v| s(v, "id").to_owned()) { self.vor_zeig(&i) } } }
    /// Liste holen. `zeige`: Diese Vorschau danach öffnen
    pub fn vor_lade(&mut self, zeige: String) {
        self.w.vor.geladen = true; let id = self.id.clone(); self.api("vorschauen", json!({"id": id}), move |st, mut r| { if st.id != id { return } let v = &mut st.w.vor; v.liste = r["vorschauen"].as_array_mut().map(std::mem::take).unwrap_or_default(); let weg = !v.id.is_empty() && !v.liste.iter().any(|x| s(x, "id") == v.id); if weg { v.id.clear(); v.a = None }
            if !zeige.is_empty() { v.an = true; st.vor_zeig(&zeige) } else if weg && v.an { st.vor_schalte(true) } })
    }
    /// Claude hat eine Vorschau angelegt, geändert oder gelöscht
    pub fn vor_ereignis(&mut self, v: &str) { self.vor_lade(v.to_owned()) }
    pub fn vor_zeig(&mut self, i: &str) {
        let v = &mut self.w.vor; if v.laedt { v.soll = i.to_owned(); return } let neu = v.id != i; v.id = i.to_owned(); v.laedt = true; v.fehler.clear(); if neu { v.aus.clear(); v.a = None } let (id, i) = (self.id.clone(), i.to_owned()); let lauf = self.w.lauf;
        self.sichere_dann(move |st| { let rev = st.w.rev.clone(); st.d.ruf("vorschau_netz", json!({"id": id, "vorschau": i}), move |st, r| {
            if st.w.lauf != lauf { return } st.w.vor.laedt = false; let soll = std::mem::take(&mut st.w.vor.soll); if !soll.is_empty() { return st.vor_zeig(&soll) } if st.w.vor.id != i { return } st.w.vor.rev = rev;
            let mut r = match r { Ok(r) => r, Err(e) => { st.w.vor.fehler = e; st.w.vor.a = None; return } }; let alt: HashMap<_, _> = st.w.vor.a.iter().flat_map(|a| &a.koerper).map(|k| (k.key.clone(), k.netz.clone())).collect(); let k = koerper_aus(&mut r, &alt); st.w.vor.info = json!({"vorschau": r["vorschau"], "hinweise": r["hinweise"]});
            let mut a = st.w.vor.a.take().unwrap_or_else(|| Ansicht { zeichner: st.a.zeichner.clone(), betten: vec![], linien: st.a.linien, parallel: st.a.parallel, ..Default::default() }); a.setze(k); if neu { a.flaeche = st.a.flaeche; a.zeig_alles(Some(richtung(s(&st.w.vor.info["vorschau"], "blick")))) }
            let bild = st.gl.clone().and_then(|g| a.bild(&g)); st.w.vor.a = Some(a); st.vor_sicht();
            if let Some(b) = bild { use base64::Engine; let b = base64::engine::general_purpose::STANDARD.encode(b); let id = st.id.clone(); st.d.ruf("vorschau_bild", json!({"id": id, "vorschau": i, "png": b}), move |st, r| if let Ok(r) = r { let p = s(&r, "bild").to_owned(); st.bilder.vergiss(&p); if let Some(v) = st.w.vor.liste.iter_mut().find(|v| s(v, "id") == i) { v["bild"] = json!(p) } }) }
        }) })
    }
    fn vor_sicht(&mut self) { let v = &mut self.w.vor; if let Some(a) = &mut v.a { let mut k = std::mem::take(&mut a.koerper); for k in &mut k { k.sichtbar = !v.aus.contains(&k.info["nr"].as_u64().unwrap_or(0)) } a.setze(k) } }
    /// Je Bild: Hat sich das Modell geändert, wächst die offene Vorschau mit
    pub fn vor_takt(&mut self) { let v = &self.w.vor; if v.an && v.a.is_some() && !v.laedt && self.hat_doc() && !self.ist_code() && !self.w.dreckig && !self.w.sichert && v.rev != self.w.rev { let i = v.id.clone(); self.vor_zeig(&i) } }
    pub fn vor_neu(&mut self) { if self.w.vor.an && !self.w.vor.id.is_empty() { let i = self.w.vor.id.clone(); self.vor_zeig(&i) } else { self.w.vor.id.clear(); self.w.vor.a = None } }
    pub fn vor_liste(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); let l = self.w.vor.liste.clone();
        if l.is_empty() { block(ui, |ui| { stil::h2(ui, t!("Noch keine Vorschau")); stil::leise(ui, t!("Claude kann hier das fertige Teil zusammengebaut zeigen, auch mit Dingen, die nicht gedruckt werden: Gerät, Kabel, Schrauben oder Wand.")); ui.add_space(4.0); if knopf(sy::CLAUDE, t!("Claude darum bitten")).haupt().zeig(ui).clicked() { self.vor_bitte(t!("Zeig mir eine Vorschau, wie das Teil eingebaut aussieht, mit allem, was drumherum wichtig ist.")) } }); return }
        for (n, v) in l.iter().enumerate() {
            let id = s(v, "id").to_owned(); if n == 0 || (v["fund"].is_string() && !l[n - 1]["fund"].is_string()) { if v["fund"].is_string() { Frame::new().inner_margin(Margin { left: 10, right: 10, top: 10, bottom: 2 }).show(ui, |ui| { stil::h3(ui, t!("Aus den Projektdateien")).on_hover_text(t!("Diese Ansichten sind in Claude Code entstanden. Das Studio zeigt sie nur an.")) }); } }
            block(ui, |ui| { self.vor_zeile(ui, v); if self.w.vor.id == id { self.vor_teile(ui, &f) } });
        }
        block(ui, |ui| if knopf(sy::PLUS, t!("Weitere von Claude")).still().zeig(ui).clicked() { self.vor_bitte(t!("Leg eine weitere Vorschau an: ")) });
    }
    fn vor_bitte(&mut self, t: &str) { self.reiter(Reiter::Claude); self.chat_vorgabe(t) }
    fn vor_zeile(&mut self, ui: &mut Ui, v: &Value) {
        let f = farben(ui.ctx()); let id = s(v, "id").to_owned(); let an = self.w.vor.id == id; let menue = Id::unique(("vm", &id)); let bild = s(v, "bild").to_owned(); let name = s(v, "name").to_owned();
        let r = zeile(ui, &name, an, 76.0, |ui| {
            let k = nur(sy::MEHR, t!("Mehr")).klein().zeig(ui); testzugang::merke(ui, &f!("Mehr zu {name}"), k.rect); Popup::menu(&k).id(menue).show(|ui| self.vor_menue(ui, v));
            ui.with_layout(Layout::left_to_right(Align::Center), |ui| { let (b, _) = ui.allocate_exact_size(vec2(72.0, 54.0), Sense::hover()); ui.painter().rect_filled(b, 6.0, f.buehne); match (!bild.is_empty()).then(|| self.bilder.datei(&bild)).flatten().flatten() { Some(t) => { bilder::passe(ui, &t, b); } None => sy::male(ui.painter(), sy::QUADER, Rect::from_center_size(b.center(), Vec2::splat(20.0)), f.leise) } ui.add_space(4.0);
                let breit = ui.available_width(); let kurz = |t: &str, fo: FontId, c, n| { let mut j = text::LayoutJob::simple(t.to_owned(), fo, c, breit); j.wrap.max_rows = n; j.wrap.break_anywhere = false; ui.painter().layout_job(j) }; let a = kurz(&name, stil::dick(14.0), f.tinte, 2); let b = kurz(&umfang(v), stil::normal(12.0), f.leise, 2); let h = a.size().y + b.size().y + 2.0; let (r, _) = ui.allocate_exact_size(vec2(breit, h), Sense::hover()); let y = r.top() + a.size().y + 2.0; ui.painter().galley(r.min, a, f.tinte); ui.painter().galley(pos2(r.left(), y), b, f.leise); });
        });
        let r = if s(v, "text").is_empty() { r } else { r.on_hover_text(s(v, "text")) }; if r.clicked() { self.vor_zeig(&id) } r.context_menu(|ui| self.vor_menue(ui, v));
    }
    fn vor_menue(&mut self, ui: &mut Ui, v: &Value) {
        ui.spacing_mut().item_spacing.y = 0.0; let k = |ui: &mut Ui, i: &str, t: &str| { let r = knopf(i, t).still().links().breit(240.0).zeig(ui).clicked(); if r { ui.close() } r }; let (id, name) = (s(v, "id").to_owned(), s(v, "name").to_owned()); let pid = self.id.clone();
        if k(ui, sy::CLAUDE, t!("Von Claude ändern lassen")) { let t = f!("Ändere die Vorschau „{name}“: "); self.tu(move |st| st.vor_bitte(&t)) }
        if v["fund"].is_string() { return }
        if k(ui, sy::STIFT, t!("Umbenennen")) { let (id, pid, name) = (id.clone(), pid.clone(), name.clone()); self.tu(move |st| st.eingabe(t!("Vorschau umbenennen"), &name, t!("Umbenennen"), 80, move |st, n| st.api("vorschau_name", json!({"id": pid, "vorschau": id, "name": n}), |st, _| st.vor_lade(String::new())))) }
        if k(ui, sy::WEG, t!("Löschen")) { self.tu(move |st| st.frage(t!("Vorschau löschen?"), &f!("„{name}“ verschwindet aus der Liste. Am Modell ändert sich nichts, und in den früheren Versionen des Projekts bleibt sie erhalten."), t!("Löschen"), true, move |st| st.api("vorschau_weg", json!({"id": pid, "vorschau": id}), |st, _| st.vor_lade(String::new())))) }
    }
    /// Legende der offenen Vorschau, jede Zeile lässt sich ausblenden
    fn vor_teile(&mut self, ui: &mut Ui, f: &stil::Farben) {
        let v = &self.w.vor; if !v.fehler.is_empty() { stil::text(ui, v.fehler.clone(), stil::normal(13.0), f.rot); return } if v.a.is_none() { stil::leise(ui, t!("Wird geladen …")); return }
        let mut teile: Vec<(u64, String, Color32, f32, bool)> = vec![]; for k in v.a.iter().flat_map(|a| &a.koerper) { let n = k.info["nr"].as_u64().unwrap_or(0); if !teile.iter().any(|t| t.0 == n) { teile.push((n, k.name.clone(), k.farbe, k.deckkraft, k.info["fremd"] == true)) } }
        let t = s(&v.info["vorschau"], "text").to_owned(); let hinweise: Vec<String> = liste(&v.info, "hinweise").iter().filter_map(|h| h.as_str().map(str::to_owned)).collect(); if !t.is_empty() { stil::text(ui, t, stil::normal(13.0), f.tinte); } for h in hinweise { stil::text(ui, h, stil::normal(12.5), f.gelb); }
        let mut aus = v.aus.clone(); let umg: Vec<u64> = teile.iter().filter(|t| t.4).map(|t| t.0).collect(); ui.spacing_mut().item_spacing.y = 0.0;
        for (gruppe, fremd) in [("", false), (t!("Nicht Teil des Drucks"), true)] {
            let l: Vec<_> = teile.iter().filter(|t| t.4 == fremd).collect(); if l.is_empty() { continue }
            if fremd { ui.add_space(6.0); ui.horizontal(|ui| { stil::h3(ui, gruppe); stil::rechts(ui, |ui| { let weg = umg.iter().all(|n| aus.contains(n)); if nur(if weg { sy::ZU } else { sy::AUGE }, if weg { t!("Umgebung zeigen") } else { t!("Umgebung ausblenden") }).klein().zeig(ui).clicked() { for n in &umg { if weg { aus.remove(n); } else { aus.insert(*n); } } } }) }); }
            for (n, name, farbe, dk, _) in l {
                let zu = aus.contains(n); let r = zeile(ui, name, false, 28.0, |ui| { if nur(if zu { sy::ZU } else { sy::AUGE }, if zu { t!("Zeigen") } else { t!("Ausblenden") }).klein().zeig(ui).clicked() { if zu { aus.remove(n); } else { aus.insert(*n); } }
                    ui.with_layout(Layout::left_to_right(Align::Center), |ui| { let (p, _) = ui.allocate_exact_size(Vec2::splat(14.0), Sense::hover()); ui.painter().circle(p.center(), 6.0, farbe.gamma_multiply(dk.max(0.25)), Stroke::new(1.0, f.linie)); let t = RichText::new(name).font(stil::normal(13.0)).color(if zu { f.leise } else { f.tinte }); ui.add(Label::new(if zu { t.strikethrough() } else { t }).truncate()); }); }); r.on_hover_text(name);
            }
        }
        if aus != self.w.vor.aus { self.w.vor.aus = aus; self.vor_sicht() }
    }
    /// Name in der 3D-Ansicht und Klick auf ein Teil. Aufruf bei vertauschten Ansichten
    pub fn vor_bedient(&mut self, ui: &Ui, r: Rect, g: crate::ansicht::Geschehen) {
        let f = farben(ui.ctx()); let v = &self.w.vor.info["vorschau"]; ui.painter().text(r.left_top() + vec2(12.0, 28.0), Align2::LEFT_TOP, s(v, "name"), stil::serifen(17.0), f.leise);
        if let Some((t, _, _)) = g.klick { self.a.wahl = t.into_iter().collect() } if let Some(p) = g.doppelt { let d = self.a.auge - self.a.ziel; self.a.ziel = p; self.a.auge = p + d }
        if let Some(k) = self.a.wahl.first().and_then(|w| self.a.koerper.iter().find(|k| k.id == w.koerper)) { let m = k.rahmen.mass(); let t = f!("{}{}   {} × {} × {} mm", k.name, if k.info["fremd"] == true { t!(" (nicht Teil des Drucks)") } else { "" }, crate::de(m.x as f64, 1), crate::de(m.y as f64, 1), crate::de(m.z as f64, 1)); self.a.schild(ui, pos2(r.center().x, r.bottom() - 10.0), &t) }
    }
    /// Was Claude im Chat über die offene Vorschau erfährt: (für den Nutzer, für Claude)
    pub fn vor_kontext(&self) -> Option<(String, String)> {
        if !self.vor_aktiv() { return None } let v = &self.w.vor.info["vorschau"]; let a = self.w.vor.a.as_ref()?; let w = a.wahl.first().and_then(|w| Some((w, a.koerper.iter().find(|k| k.id == w.koerper)?)));
        Some((f!("Vorschau „{}“{}", s(v, "name"), w.map_or(String::new(), |(_, k)| format!(", „{}“", k.name))), format!("Der Nutzer sieht gerade die Vorschau „{}“ (id {}).{}", s(v, "name"), s(v, "id"), w.map_or(String::new(), |(w, k)| format!(" Angeklickt („hier“): Teil „{}“, Punkt [{:.1}, {:.1}, {:.1}] in der Vorschau", k.name, w.punkt.x, w.punkt.y, w.punkt.z)))))
    }
}
#[cfg(test)] mod test { use super::*; #[test] fn texte() { assert_eq!(umfang(&json!({"teile": ["a", "b"], "fremd": 1})), "2 Teile, 1 Umgebung"); assert_eq!(umfang(&json!({"teile": ["a"], "fremd": 0})), "1 Teil"); assert!(richtung("oben")[2] > 0.9) } }
