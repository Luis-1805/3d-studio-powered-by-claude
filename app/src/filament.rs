//! Filamentsammlung: Spulen aus Bambu Studio, eigene Rollen und die Standardrolle für neue Projekte
use texte::{f, t};
use crate::{de, dialoge::{fuss, Fuss}, druck::punkt, liste, s, stil::{self, farben, hex, knopf, nur}, symbole as sy, testzugang, werkstatt::{feld, zeile}, z, Studio};
use eframe::egui::*;
use serde_json::{json, Value};

fn m(ui: &mut Ui, sym: &str, t: &str) -> bool { let r = knopf(sym, t).still().links().breit(260.0).zeig(ui).clicked(); if r { ui.close() } r }
fn gleich(a: &Value, b: &Value) -> bool { s(a, "profil") == s(b, "profil") && s(a, "farbe").eq_ignore_ascii_case(s(b, "farbe")) }
/// „gerade eben“, „vor 5 Minuten“, „vor 3 Stunden“ oder das Datum
pub fn wann(t: f64) -> String { let d = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64()) - t; let n = |x: f64, e: &str, l: &str| { let x = x as i64; f!("vor {x} {}", if x == 1 { e } else { l }) }; if d < 90.0 { t!("gerade eben").into() } else if d < 3600.0 { n(d / 60.0, t!("Minute"), t!("Minuten")) } else if d < 86400.0 { n(d / 3600.0, t!("Stunde"), t!("Stunden")) } else { f!("am {}", crate::bibliothek::datum(t, true)) } }
/// Restmenge einer Spule in Worten
pub fn rest(x: &Value) -> String { let (r, g) = (z(x, "rest"), z(x, "gesamt")); if g > 0.0 { f!("noch {} von {} g", de(r, 0), de(g, 0)) } else if r > 0.0 { f!("noch {} g", de(r, 0)) } else { String::new() } }
fn gramm_feld(ui: &mut Ui, name: &str, t: &mut String) -> Option<f64> { feld(ui, name, |ui| { let r = ui.add(stil::eingabe(t, "").char_limit(6).desired_width(90.0)); testzugang::merke(ui, name, r.rect); stil::text(ui, "g", stil::normal(14.0), farben(ui.ctx()).leise); }); crate::zahl_aus(t).filter(|x: &f64| (0.0..=20000.0).contains(x)) }

impl Studio {
    pub fn filament_sammlung(&mut self) {
        self.katalog(); self.spulen_tu(json!({"tu": "abgleich"}), |_| {});
        self.dialog(t!("Filamente"), 760.0, |st, ui| { st.sammlung_inhalt(ui); matches!(fuss(ui, None), Fuss::Zu) })
    }
    /// Auftrag an die Spulenliste; danach steht überall der neue Stand
    fn spulen_tu(&mut self, q: Value, f: impl FnOnce(&mut Studio) + 'static) { self.spulen["laedt"] = json!(true); self.d.ruf("spulen", q, move |st, r| { st.spulen["laedt"] = json!(false); match r { Ok(r) => { st.spulen = r; st.katalog_neu(); f(st) } Err(e) => { st.spulen["fehler"] = json!(e); st.fehler(e) } } }) }
    fn rollen_setzen(&mut self, l: Vec<Value>) { self.api("einstellungen", json!({"rollen": l}), |st, _| st.katalog_neu()) }
    fn als_standard(&mut self, l: &[Value], x: &Value) { let mut l = l.to_vec(); l.retain(|y| !gleich(x, y)); l.insert(0, json!({"profil": x["profil"], "farbe": x["farbe"], "name": ""})); self.rollen_setzen(l) }
    fn sammlung_inhalt(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); let k = self.katalog(); let rollen = liste(&k, "rollen").to_vec(); let sp = self.spulen.clone(); let spulen = liste(&sp, "liste"); let laedt = sp["laedt"] == true; let konto = sp["konto"] == true; let vom_konto = s(&sp, "quelle") == "konto";
        let name = |x: &Value| { let p = s(x, "profil"); format!("{} {}", p, Self::fil_name(&k, p, s(x, "farbe"))) };
        // Standardrolle
        stil::h2(ui, t!("Standard für neue Projekte")); if let Some(x) = rollen.first() { let (r2, x2) = (rollen.clone(), x.clone()); ui.horizontal(|ui| stil::rechts(ui, |ui| { if knopf(None, t!("Ändern")).titel(t!("Standardrolle ändern")).zeig(ui).clicked() { self.waehle_filament(x2, t!("Standard für neue Projekte"), false, move |st, r| if let Some(r) = r { st.als_standard(&r2, &r) }) } ui.with_layout(Layout::left_to_right(Align::Center), |ui| { punkt(ui, 1, hex(s(x, "farbe")), false); stil::kurz(ui, &name(x), stil::normal(14.0), f.tinte) }) })); }
        // Bambu Studio
        ui.add_space(8.0); ui.horizontal(|ui| stil::rechts(ui, |ui| {
            if knopf(sy::NEU, if laedt { t!("Wird abgeglichen …") } else { t!("Jetzt abgleichen") }).aus(laedt).zeig(ui).clicked() { self.spulen_tu(json!({"tu": "abgleich"}), |_| {}) }
            ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::h2(ui, t!("Aus Bambu Studio")))
        }));
        stil::leise(ui, if vom_konto { f!("Dieselbe Liste wie im Filamentmanager von Bambu Studio, abgeglichen {}.{}", wann(z(&sp, "stand")), if konto { "" } else { t!(" Die Anmeldung ist abgelaufen.") }) } else if spulen.is_empty() { t!("Hier stehen die Filamente, die in Bambu Studio eingestellt sind. Bisher ist dort nichts eingestellt.").into() } else { t!("Diese Filamente waren in Bambu Studio auf diesem PC zuletzt eingestellt.").into() });
        if !vom_konto { stil::leise(ui, t!("Die Spulenliste mit Restmengen speichert Bambu Studio nur im Bambu-Konto. Darauf greift dieses Programm nicht zu.")); }
        if vom_konto && spulen.is_empty() { stil::leise(ui, t!("Dein Filamentmanager ist leer.")); }
        ui.spacing_mut().item_spacing.y = 2.0;
        for (i, x) in spulen.iter().enumerate() {
            let p = s(x, "profil"); let kennt = !p.is_empty(); let farbe = if s(x, "farbname").is_empty() { s(x, "farbe") } else { s(x, "farbname") }; let titel = format!("{} {farbe}", s(x, "name")); let std = rollen.first().is_some_and(|r| gleich(r, x));
            let mut u: Vec<String> = [s(x, "marke").to_owned(), rest(x), if x["drin"] == true { f!("im Drucker{}", if s(x, "geraet").is_empty() { String::new() } else { format!(" {}", s(x, "geraet")) }) } else { String::new() }, s(x, "notiz").to_owned()].into_iter().filter(|x| !x.is_empty()).collect(); if std { u.push(t!("Standard").into()) } if !kennt { u.push(t!("kein Profil für deinen Drucker").into()) }
            let (l, x2, y) = (rollen.clone(), x.clone(), x.clone()); let menue = |st: &mut Studio, ui: &mut Ui| { ui.spacing_mut().item_spacing.y = 0.0; if kennt && !std && m(ui, sy::STERN, t!("Als Standard für neue Projekte")) { st.als_standard(&l, &y) } if konto && !s(&y, "id").is_empty() { if m(ui, sy::STIFT, t!("Restmenge und Notiz ändern")) { st.spule_dialog(y.clone()) } if m(ui, sy::WEG, t!("Aus Bambu Studio löschen")) { let i = y["id"].clone(); st.frage(t!("Spule löschen?"), f!("„{titel}“ verschwindet auch aus dem Filamentmanager von Bambu Studio. Das lässt sich nicht rückgängig machen."), t!("Löschen"), true, move |st| st.spulen_tu(json!({"tu": "weg", "spule": i}), |st| st.melde(t!("Spule gelöscht.")))) } } };
            ui.push_id(("spule", i), |ui| { let hoch = if u.is_empty() { 34.0 } else { 44.0 }; let r = zeile(ui, &format!("{} {farbe}", s(x, "name")), false, hoch, |ui| {
                if kennt && !std || konto { let b = nur(sy::MEHR, t!("Mehr")).klein().zeig(ui); Popup::menu(&b).id(Id::unique(("spm", i))).show(|ui| menue(self, ui)); }
                if z(&x2, "gesamt") > 0.0 { let (r, _) = ui.allocate_exact_size(vec2(90.0, 6.0), Sense::hover()); let a = (z(&x2, "rest") / z(&x2, "gesamt")).clamp(0.0, 1.0) as f32; ui.painter().rect_filled(r, 3.0, f.linie); ui.painter().rect_filled(Rect::from_min_size(r.min, vec2(r.width() * a, r.height())), 3.0, if a < 0.1 { f.rot } else if a < 0.25 { f.gelb } else { f.akzent }); }
                ui.with_layout(Layout::left_to_right(Align::Center), |ui| { let (r, _) = ui.allocate_exact_size(vec2(24.0, 24.0), Sense::hover()); let fl = liste(&x2, "farben"); if fl.len() > 1 { let n = fl.len(); for (j, c) in fl.iter().enumerate() { let b = r.width() / n as f32; ui.painter().rect_filled(Rect::from_min_size(r.min + vec2(b * j as f32, 0.0), vec2(b, r.height())), 0.0, hex(c.as_str().unwrap_or(""))); } ui.painter().rect_stroke(r, 0.0, Stroke::new(1.0, f.leise), StrokeKind::Outside); } else { ui.painter().circle(r.center(), 11.0, hex(s(&x2, "farbe")), Stroke::new(1.0, f.leise)); }
                    ui.vertical(|ui| { ui.spacing_mut().item_spacing.y = 0.0; ui.add_space(if u.is_empty() { 7.0 } else { 3.0 }); stil::kurz(ui, &format!("{} {farbe}", s(&x2, "name")), stil::normal(14.0), f.tinte); if !u.is_empty() { stil::kurz(ui, &u.join(" · "), stil::normal(12.5), f.leise); } }); });
            }); if !kennt { r.on_hover_text(t!("Für den eingestellten Drucker bringt Bambu Studio kein passendes Profil mit")); } else if !p.trim_start_matches("Bambu ").eq_ignore_ascii_case(s(x, "name")) && p != s(x, "name") { r.on_hover_text(f!("Druckt mit dem Profil „{p}“")); } });
        }
        // Eigene Rollen
        let eigen: Vec<(usize, &Value)> = rollen.iter().enumerate().skip(1).filter(|(_, r)| !spulen.iter().any(|x| gleich(x, r))).collect(); ui.add_space(12.0); ui.horizontal(|ui| stil::rechts(ui, |ui| { if knopf(sy::PLUS, t!("Rolle hinzufügen")).zeig(ui).clicked() { let (l, v) = (rollen.clone(), rollen.first().cloned().unwrap_or_default()); self.waehle_filament(v, t!("Neue Rolle"), false, move |st, r| if let Some(r) = r { if konto { st.rolle_wohin(l, r) } else { let mut l = l; l.push(r); st.rollen_setzen(l) } }) } ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::h2(ui, t!("Nur im 3D Studio"))) }));
        if eigen.is_empty() { stil::leise(ui, t!("Keine weiteren Rollen.")); }
        for (i, x) in eigen { let l = rollen.clone(); let menue = |st: &mut Studio, ui: &mut Ui| { ui.spacing_mut().item_spacing.y = 0.0; if m(ui, sy::STERN, t!("Als Standard für neue Projekte")) { st.als_standard(&l, x) } if m(ui, sy::STIFT, t!("Ändern")) { let l = l.clone(); st.waehle_filament(x.clone(), t!("Rolle ändern"), false, move |st, r| if let Some(r) = r { let mut l = l; l[i] = r; st.rollen_setzen(l) }) }
                if konto && m(ui, sy::PLUS, t!("In Bambu Studio eintragen")) { st.rolle_wohin(l.clone(), x.clone()) } if m(ui, sy::WEG, t!("Entfernen")) { let mut l = l.clone(); l.remove(i); st.rollen_setzen(l) } };
            ui.push_id(("rolle", i), |ui| zeile(ui, &name(x), false, 34.0, |ui| { let b = nur(sy::MEHR, t!("Mehr")).klein().zeig(ui); Popup::menu(&b).id(Id::unique(("rom", i))).show(|ui| menue(self, ui)); ui.with_layout(Layout::left_to_right(Align::Center), |ui| { let (r, _) = ui.allocate_exact_size(vec2(24.0, 24.0), Sense::hover()); ui.painter().circle(r.center(), 11.0, hex(s(x, "farbe")), Stroke::new(1.0, f.leise)); stil::kurz(ui, &name(x), stil::normal(14.0), f.tinte) }); })); }
        self.fehlt_text(ui)
    }
    /// Neue Rolle: auch in Bambu Studio eintragen oder nur hier merken
    fn rolle_wohin(&mut self, l: Vec<Value>, r: Value) {
        let k = self.katalog(); let n = format!("{} {}", s(&r, "profil"), Self::fil_name(&k, s(&r, "profil"), s(&r, "farbe"))); let (mut g, mut notiz) = ("1000".to_owned(), String::new());
        self.dialog(t!("Rolle eintragen"), 640.0, move |st, ui| {
            stil::text(ui, &n, stil::dick(14.0), farben(ui.ctx()).tinte); let gw = gramm_feld(ui, t!("Inhalt"), &mut g); feld(ui, t!("Notiz"), |ui| { let r = ui.add(stil::eingabe(&mut notiz, t!("z. B. Kaufdatum oder Lagerort")).char_limit(200).desired_width(f32::INFINITY)); testzugang::merke(ui, t!("Notiz"), r.rect) }); stil::leise(ui, t!("In Bambu Studio erscheint die Rolle im Filamentmanager, sobald er sich dort das nächste Mal aktualisiert."));
            let da = l.iter().skip(1).any(|x| gleich(x, &r)); let mut hier = false; if !da { hier = knopf(None, t!("Nur im 3D Studio merken")).zeig(ui).clicked() }
            if hier { let mut l = l.clone(); l.push(r.clone()); st.rollen_setzen(l); return true }
            match fuss(ui, Some((t!("In Bambu Studio eintragen"), false, gw.is_none_or(|g| g < 1.0)))) { Fuss::Ja => { let mut l = l.clone(); let r2 = r.clone(); st.spulen_tu(json!({"tu": "neu", "profil": r["profil"], "farbe": r["farbe"], "gewicht": gw, "notiz": notiz}), move |st| { if da { let erst = l.remove(0); l.retain(|x| !gleich(x, &r2)); l.insert(0, erst); st.rollen_setzen(l) } st.melde(t!("In Bambu Studio eingetragen.")) }); true } Fuss::Zu => true, _ => false }
        })
    }
    fn spule_dialog(&mut self, x: Value) {
        let (mut g, mut notiz) = (format!("{:.0}", z(&x, "rest")), s(&x, "notiz").to_owned());
        self.dialog(format!("{} {}", s(&x, "name"), if s(&x, "farbname").is_empty() { s(&x, "farbe") } else { s(&x, "farbname") }), 640.0, move |st, ui| {
            let gw = gramm_feld(ui, t!("Noch drauf"), &mut g); feld(ui, t!("Notiz"), |ui| { let r = ui.add(stil::eingabe(&mut notiz, "").char_limit(200).desired_width(f32::INFINITY)); testzugang::merke(ui, t!("Notiz"), r.rect) }); stil::leise(ui, t!("Die Änderung gilt auch in Bambu Studio."));
            match fuss(ui, Some((t!("Speichern"), false, gw.is_none()))) { Fuss::Ja => { st.spulen_tu(json!({"tu": "aendern", "spule": x["id"], "rest": gw, "notiz": notiz}), |st| st.melde(t!("Spule geändert."))); true } Fuss::Zu => true, _ => false }
        })
    }
}
#[cfg(test)] mod test { use super::*; #[test] fn texte() { assert_eq!(rest(&json!({"rest": 640, "gesamt": 1000})), "noch 640 von 1.000 g"); assert_eq!(rest(&json!({"rest": 0, "gesamt": 0})), ""); let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs_f64(); assert_eq!(wann(t - 5.0), "gerade eben"); assert_eq!(wann(t - 3700.0), "vor 1 Stunde"); assert!(gleich(&json!({"profil": "a", "farbe": "#ab"}), &json!({"profil": "a", "farbe": "#AB", "name": "x"}))) } }
