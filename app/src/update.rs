//! Updates: Hinweis, Fenster und Einstellung. Laden und Prüfen übernimmt update.py, installiert wird nach dem Beenden
use texte::{f, t};
use crate::{chat::markdown, dialoge::{fuss, Fuss}, s, stil::{self, farben, knopf}, symbole as sy, werkstatt::auswahl, z, Studio};
use eframe::egui::*;
use serde_json::{json, Value};
use std::time::{Duration, Instant};

pub const VERSION: &str = env!("CARGO_PKG_VERSION");
#[derive(Default)] pub struct Upd { pub info: Value, zuletzt: Option<Instant>, gemeldet: String, /** Der Nutzer will jetzt aktualisieren und danach weitermachen */ sofort: bool }
impl Studio {
    fn upd_frage(&self, tu: &str) -> Value { json!({"version": VERSION, "ort": crate::eigen().to_string_lossy(), "tu": tu}) }
    fn upd(&self) -> &Value { &self.upd.info["update"] }
    pub fn upd_pruefe(&mut self) { self.upd.zuletzt = Some(Instant::now()); let q = self.upd_frage("pruefen"); self.d.ruf("update", q, |st, r| if let Ok(r) = r { st.upd.info = r }) }
    /// Zwölf Sekunden nach dem Start und danach alle zwölf Stunden, außer es ist ausgeschaltet
    pub fn upd_takt(&mut self) {
        if self.test_an.is_some() && std::env::var_os("STUDIO_UPDATE_TEST").is_none() || self.d.tot { return } if self.upd.zuletzt.map_or(self.seit() < Duration::from_secs(12), |t| t.elapsed() < Duration::from_secs(12 * 3600)) { return }
        self.upd.zuletzt = Some(Instant::now()); let q = self.upd_frage(""); self.d.ruf("update", q, |st, r| if let Ok(r) = r { let an = s(&r, "wahl") != "aus"; st.upd.info = r; if an { st.upd_pruefe() } })
    }
    pub fn upd_ereignis(&mut self, e: &Value) {
        self.upd.info["update"] = e["update"].clone(); let u = self.upd().clone(); let v = s(&u, "version").to_owned();
        match s(&u, "stand") { "bereit" if self.upd.sofort => self.upd_jetzt(), "bereit" if self.upd.gemeldet != v => { self.upd.gemeldet = v.clone(); if self.upd.info["wahl"] == "auto" { self.melde(f!("Version {v} ist geladen und wird installiert, sobald du das Studio schließt.")) } } "neu" if self.upd.gemeldet != v => { self.upd.gemeldet = v.clone(); self.melde(f!("Version {v} ist da. Oben rechts kannst du sie ansehen und installieren.")) } "fehler" | "zugang" => self.upd.sofort = false, _ => {} }
    }
    /// Knopf im Kopf, nur wenn es etwas Neues gibt
    pub fn upd_knopf(&mut self, ui: &mut Ui) { let u = self.upd().clone(); if !["neu", "laedt", "bereit"].contains(&s(&u, "stand")) { return } let t = if s(&u, "stand") == "laedt" { f!("Update {} %", z(&u, "prozent")) } else { f!("Update {}", s(&u, "version")) }; if knopf(sy::NEU, &t).an(true).titel(t!("Neue Version ansehen und installieren")).zeig(ui).clicked() { self.upd_dialog() } }
    pub fn upd_dialog(&mut self) {
        let v = s(self.upd(), "version").to_owned(); self.dialog(f!("Version {v}"), 620.0, move |st, ui| {
            let f = farben(ui.ctx()); let u = st.upd().clone(); let stand = s(&u, "stand").to_owned(); stil::leise(ui, f!("Du hast Version {VERSION}. Der Download ist etwa {:.0} MB groß.", z(&u, "laden").max(z(&u, "groesse")) / 1e6)); let text = s(&u, "text"); if !text.trim().is_empty() { ScrollArea::vertical().id_salt("neues").max_height(320.0).show(ui, |ui| markdown(ui, text, 14.0, false)); }
            if stand == "laedt" { ui.add(ProgressBar::new(z(&u, "prozent") as f32 / 100.0).desired_height(8.0).fill(f.akzent)); stil::leise(ui, if st.upd.sofort { t!("Wird geladen. Danach startet das Studio von selbst neu.") } else { t!("Wird im Hintergrund geladen.") }); } if stand == "fehler" { stil::text(ui, s(&u, "fehler"), stil::normal(14.0), f.rot); } else { stil::leise(ui, t!("Das Studio schließt sich kurz, installiert die neue Version und öffnet sich wieder. Deine Projekte bleiben, wie sie sind.")); }
            match fuss(ui, Some((t!("Jetzt installieren"), false, st.upd.sofort))) { Fuss::Zu => { st.upd.sofort = false; true } Fuss::Nichts => false, Fuss::Ja => { st.upd.sofort = true; if stand == "bereit" { st.upd_jetzt() } else { let q = st.upd_frage("laden"); st.d.ruf("update", q, |_, _| {}) } false } }
        })
    }
    /// Installer noch einmal prüfen, sichern, schließen. Gestartet wird er in `upd_ende`
    fn upd_jetzt(&mut self) { self.api("update_bereit", json!({}), |st, r| { if s(&r, "datei").is_empty() { st.upd.sofort = false; return st.fehler(t!("Die geladene Datei stimmt nicht mehr. Bitte noch einmal versuchen.")) } st.verwerfen(|st| st.sichere_dann(|st| { st.upd.sofort = true; st.schliesse_fenster() })) }) }
    /// Beim Beenden: ein fertig geladenes Update installieren, wenn es gewünscht ist
    pub fn upd_ende(&self) {
        let u = self.upd(); if s(u, "stand") != "bereit" || !self.upd.sofort && self.upd.info["wahl"] != "auto" { return } let Some(o) = std::env::current_exe().ok().and_then(|e| e.parent().map(|o| o.to_path_buf())) else { return }; let datei = s(u, "datei"); if std::fs::metadata(datei).map_or(true, |m| m.len() as f64 != z(u, "groesse")) { return }
        let mut c = std::process::Command::new(datei); c.arg("/update"); if self.upd.sofort { c.arg("/start"); } c.arg(format!("/D={}", o.display())).current_dir(std::env::temp_dir()); let _ = c.spawn();
    }
    pub fn upd_einstellungen(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); stil::h2(ui, t!("Updates")); if self.upd.info.is_null() { self.upd.info = json!({}); let q = self.upd_frage(""); self.d.ruf("update", q, |st, r| if let Ok(r) = r { st.upd.info = r }) }
        let mut w = self.upd.info["wahl"].clone(); let l = [("auto", t!("Automatisch laden und beim Schließen installieren")), ("melden", t!("Nur Bescheid sagen")), ("aus", t!("Nicht nach Updates suchen"))].map(|(a, b)| (a.to_owned(), b.to_owned())); if auswahl(ui, t!("Updates einstellen"), &mut w, &l) { self.upd.info["wahl"] = w.clone(); let an = w != "aus"; self.api("einstellungen", json!({"update": w}), move |st, _| if an { st.upd_pruefe() }) }
        let u = self.upd().clone(); let stand = s(&u, "stand"); let t = match stand { "sucht" => t!("Sucht nach einer neuen Version …").into(), "aktuell" => f!("Version {VERSION} ist aktuell."), "neu" => f!("Version {} ist da, installiert ist {VERSION}.", s(&u, "version")), "laedt" => f!("Version {} wird geladen, {} %", s(&u, "version"), z(&u, "prozent")), "bereit" => f!("Version {} ist geladen und bereit.", s(&u, "version")), "zugang" => t!("GitHub lässt das Studio noch nicht an die Updates.").into(), "fehler" => s(&u, "fehler").to_owned(), "fest" => f!("Version {VERSION}, aus dem Quelltext gestartet. Updates gibt es nur für die installierte App."), _ => f!("Installiert ist Version {VERSION}.") };
        ui.horizontal(|ui| stil::rechts(ui, |ui| { if ["neu", "laedt", "bereit"].contains(&stand) { if knopf(None, t!("Ansehen")).haupt().zeig(ui).clicked() { self.upd_dialog() } } else if knopf(None, t!("Jetzt suchen")).aus(stand == "sucht" || stand == "fest").zeig(ui).clicked() { self.upd_pruefe() } ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::text(ui, t, stil::normal(14.0), if stand == "fehler" || stand == "zugang" { f.gelb } else { f.tinte })) }));
    }
}
