//! Selbst weiterbauen in Skript-Projekten: Bauschritte auf fertigen Teilen und die Maße der Skripte.
//! Eine Bearbeitung ist ein gewöhnliches Dokument (`doc`), das neben dem Skript-Projekt (`w.code`) offen ist; `w.auf` ist ihre id.
use texte::{f, t};
use crate::{akte::spaet, liste, s, stil::{self, farben, knopf, nur}, symbole as sy, testzugang, werkstatt::{block, klappe, text as wert_text, zeile, Werk}, Modus, Studio};
use eframe::egui::*;
use serde_json::{json, Value};

const MODELL: [&str; 4] = ["stl", "3mf", "step", "stp"];
/// Getippte Zahl, Komma oder Punkt. Bewusst ohne Tausenderpunkte: „1.234“ ist hier ein Maß knapp über eins
fn mass_aus(t: &str) -> Option<f64> { t.trim().replace(',', ".").parse::<f64>().ok().filter(|x| x.is_finite()) }
fn mass_text(w: &str) -> String { if crate::sprache::en() { w.into() } else { w.replace('.', ",") } }

impl Studio {
    pub fn hat_auf(&self) -> bool { !self.w.auf.is_empty() && self.hat_doc() }
    /// Die Datei in der Ansicht lässt sich mit den Werkzeugen weiterbauen
    fn auf_moeglich(&self) -> bool { self.ist_code() && !self.hat_doc() && self.w.zurueck.is_none() && !s(&self.datei, "rel").is_empty() && MODELL.contains(&s(&self.datei, "typ").to_lowercase().as_str()) }
    fn auf_zu(&self, rel: &str) -> Option<&Value> { liste(&self.w.code, "bearbeitungen").iter().find(|b| s(b, "quelle").eq_ignore_ascii_case(rel)) }
    pub fn auf_knopf(&mut self, ui: &mut Ui) {
        if !self.auf_moeglich() { return } let da = self.auf_zu(s(&self.datei, "rel")).is_some();
        if knopf(sy::STIFT, t!("Bearbeiten")).titel(if da { t!("Deine Bearbeitung dieser Datei öffnen") } else { t!("Mit den Werkzeugen des Studios weiterbauen. Die Datei und das Skript bleiben, wie sie sind.") }).zeig(ui).clicked() { self.tu(|st| st.bearbeite_teil()) }
    }
    /// Bearbeitung zur offenen Datei: mit gewähltem Teil nur dieses, sonst alle sichtbaren
    pub fn bearbeite_teil(&mut self) {
        if !self.auf_moeglich() { return } let k = &self.a.koerper; let nr = |i: &str| i.parse::<usize>().ok(); let wahl = self.teil_da().map(|k| k.id.clone());
        let teile: Vec<usize> = if k.len() < 2 { vec![] } else if let Some(i) = wahl { nr(&i).into_iter().collect() } else if self.auf_zu(s(&self.datei, "rel")).is_some() { vec![] } else { k.iter().filter(|k| k.sichtbar && !self.w.aus.contains(&k.id)).filter_map(|k| nr(&k.id)).collect() };
        let q = json!({"id": self.id, "datei": self.datei["rel"], "teile": teile}); self.verwerfen(move |st| { st.w.datei.rueck.clear(); st.w.datei.fil_neu = false; st.melde(t!("Bearbeitung wird geöffnet …")); let id = st.id.clone(); st.api("aufsatz", q, move |st, r| if st.id == id && st.ist_code() { st.auf_geladen(r); st.lade_dateien(|_| {}) }) })
    }
    pub fn oeffne_auf(&mut self, auf: &str) { let q = json!({"id": self.id, "auf": auf}); self.verwerfen(move |st| st.sichere_dann(move |st| { let id = st.id.clone(); st.api("laden", q, move |st, r| if st.id == id && st.ist_code() { st.auf_geladen(r) }) })) }
    pub fn auf_geladen(&mut self, mut r: Value) {
        let alt = std::mem::take(&mut self.w); self.w = Werk { lauf: alt.lauf + 1, paar: alt.paar, mw: alt.mw, code: alt.code, akte: alt.akte, name: alt.name, reiter: alt.reiter, masse: alt.masse, baut: alt.baut, auf: s(&r, "auf").into(), rev: r["rev"].take(), status: t!("Gespeichert").into(), passt: true, ..Default::default() };
        self.datei = Value::Null; self.laedt = None; self.a.miss(None); self.a.schnitt = None; self.a.greifer = None; self.a.wahl.clear(); self.a.setze(vec![]); self.doc = r["doc"].take(); self.basis = self.doc.clone(); self.modus = Modus::Werkstatt; self.betten_neu(); self.a.zeig_alles(Some([1.0, -1.4, 0.9])); self.rechne_neu()
    }
    /// Bearbeitung zumachen; gesichert hat der Aufrufer
    pub fn auf_schliessen(&mut self) { let alt = std::mem::take(&mut self.w); self.w = Werk { lauf: alt.lauf + 1, paar: alt.paar, mw: alt.mw, code: alt.code, akte: alt.akte, name: alt.name, reiter: alt.reiter, masse: alt.masse, baut: alt.baut, ..Default::default() }; self.doc = Value::Null; self.basis = Value::Null; self.a.greifer = None; self.a.wahl.clear() }
    /// Nach dem Schließen wieder die Datei zeigen, auf der die Bearbeitung sitzt, sonst irgendein Modell
    fn auf_original(&mut self) { let q = s(&self.doc, "quelle").to_owned(); self.sichere_dann(move |st| { st.auf_schliessen(); st.nach_auf(&q) }) }
    fn nach_auf(&mut self, q: &str) { let l = liste(&self.w.code, "dateien"); match l.iter().find(|d| s(d, "rel").eq_ignore_ascii_case(q)).or_else(|| l.iter().find(|d| d["doku"] != true)).cloned() { Some(d) => self.zeige_datei(d), None => { self.modus = Modus::Ansicht; self.datei = Value::Null; self.a.setze(vec![]); self.zeige_koerper() } } }
    /// Das Projekt hat sich geändert, während eine Bearbeitung offen ist: Vielleicht ist die Datei neu gebaut oder die Bearbeitung weg
    pub fn auf_neu(&mut self) { let q = s(&self.doc, "quelle").to_owned(); let auf = self.w.auf.clone(); self.lade_dateien(move |st| if st.w.auf == auf && st.hat_doc() { if liste(&st.w.code, "bearbeitungen").iter().any(|b| s(b, "id") == auf) { st.neuer_stand(false) } else { st.auf_schliessen(); st.nach_auf(&q) } }) }
    fn auf_loeschen(&mut self, b: Value) {
        let n = s(&b, "name").to_owned(); self.frage(t!("Bearbeitung löschen?"), f!("Deine Schritte zu „{n}“ werden entfernt. Das Modell aus dem Skript bleibt. Über die Versionen lässt sich die Bearbeitung zurückholen."), t!("Löschen"), true, move |st| st.sichere_dann(move |st| { let id = st.id.clone(); let auf = b["id"].clone(); st.api("aufsatz_weg", json!({"id": id, "auf": auf}), move |st, _| if st.id == id { st.melde(t!("Bearbeitung gelöscht.")); st.lade_dateien(|_| {}) }) }))
    }
    /// Kopf der linken Spalte, solange eine Bearbeitung offen ist
    pub fn auf_block(&mut self, ui: &mut Ui) {
        let q = s(&self.doc, "quelle").to_owned(); block(ui, |ui| { stil::h2(ui, t!("Deine Bearbeitung")); stil::leise(ui, f!("Baut auf {q} auf. Wird das Skript neu gebaut, gelten deine Schritte für die neue Form.")); ui.add_space(2.0);
            ui.horizontal_wrapped(|ui| { if knopf(sy::ZURUECK, t!("Original")).titel(t!("Das Modell zeigen, wie es aus dem Skript kommt")).zeig(ui).clicked() { self.tu(|st| st.auf_original()) }
                let eigene = liste(&self.doc, "schritte").iter().any(|x| s(x, "typ") != "import"); if eigene && self.claude["angemeldet"] == true && knopf(sy::CLAUDE, t!("Ins Skript übernehmen")).titel(t!("Claude baut deine Schritte fest in das Skript ein")).zeig(ui).clicked() { let n = s(&self.doc, "name").to_owned(); self.reiter(crate::werkstatt::Reiter::Claude); self.chat_vorgabe(&f!("Übernimm meine Bearbeitung „{n}“ fest ins Skript, mit denselben Maßen, und bau neu.")) } }); });
    }
    pub fn auf_liste(&mut self, ui: &mut Ui) {
        let l = liste(&self.w.code, "bearbeitungen").to_vec(); if l.is_empty() { return } let f = farben(ui.ctx());
        block(ui, |ui| klappe(ui, "bearbeitungen", &f!("Deine Bearbeitungen ({})", l.len()), true, |ui| { ui.spacing_mut().item_spacing.y = 0.0; for b in &l {
            let (id, n) = (s(b, "id").to_owned(), s(b, "quelle").rsplit('/').next().unwrap_or("").to_owned()); let fehlt = b["fehlt"] == true;
            let r = zeile(ui, &f!("Bearbeitung {n}"), self.w.auf == id, 32.0, |ui| { if nur(sy::WEG, t!("Bearbeitung löschen")).klein().zeig(ui).clicked() { let b = b.clone(); self.tu(move |st| st.auf_loeschen(b)) } if fehlt { stil::text(ui, "!", stil::dick(14.0), f.rot).on_hover_text(t!("Die Modelldatei dazu fehlt")); } ui.with_layout(Layout::left_to_right(Align::Center), |ui| { crate::werkstatt::symbol(ui, sy::STIFT, f.tinte); stil::kurz(ui, &n, stil::normal(14.0), f.tinte); }); }).on_hover_text(s(b, "quelle"));
            if r.clicked() && self.w.auf != id { self.tu(move |st| st.oeffne_auf(&id)) }
        } }));
    }

    // ---------- Maße der Skripte ----------
    pub fn lade_masse(&mut self) { let id = self.id.clone(); self.d.ruf("masse", json!({"id": id}), move |st, r| if let Ok(r) = r { if st.id == id && st.ist_code() { st.w.masse = r } }) }
    pub fn masse_block(&mut self, ui: &mut Ui) {
        let l = liste(&self.w.masse, "skripte").to_vec(); let bauen: Vec<String> = liste(&self.w.masse, "bauen").iter().map(wert_text).collect(); let offen = self.w.masse["offen"] == true; let f = farben(ui.ctx()); if l.is_empty() { return }
        block(ui, |ui| klappe(ui, "masse", t!("Maße im Skript"), true, |ui| {
            let viele = l.len() > 1; for x in &l { let sk = s(x, "skript").to_owned(); let m = liste(x, "masse").to_vec(); let zeig = |st: &mut Studio, ui: &mut Ui| for m in &m { st.mass_feld(ui, &sk, m) }; if viele { klappe(ui, &format!("masse {sk}"), &sk, l.len() < 3, |ui| zeig(self, ui)) } else { zeig(self, ui) } }
            ui.add_space(4.0); if self.w.baut { ui.horizontal(|ui| { ui.spinner(); stil::leise(ui, t!("Wird neu gebaut …")); }); return }
            if offen { stil::text(ui, t!("Geändert, aber noch nicht neu gebaut."), stil::normal(12.5), f.gelb); }
            if bauen.is_empty() { if offen && self.claude["angemeldet"] == true && knopf(sy::CLAUDE, t!("Claude neu bauen lassen")).zeig(ui).clicked() { self.reiter(crate::werkstatt::Reiter::Claude); self.chat_vorgabe(t!("Ich habe Maße im Skript geändert. Bau das Modell damit neu.")) } }
            else { let ti = f!("Startet {}", bauen.join(", ")); let k = knopf(None, t!("Neu bauen")).titel(&ti); if (if offen { k.haupt() } else { k }).zeig(ui).clicked() { self.tu(|st| st.neu_bauen()) } }
        }))
    }
    fn mass_feld(&mut self, ui: &mut Ui, sk: &str, m: &Value) {
        let (n, w) = (s(m, "name").to_owned(), s(m, "wert").to_owned()); let mut merk = self.w.mass_merk.take(); let b = ui.available_width(); let schl = format!("{sk}:{n}"); let mut neu = None;
        ui.horizontal(|ui| { ui.allocate_ui_with_layout(vec2(b - 92.0, 30.0), Layout::left_to_right(Align::Center), |ui| { ui.set_min_width(b - 92.0); ui.set_max_width(b - 92.0); let f = farben(ui.ctx()); let no = s(m, "notiz"); let mut l = text::LayoutJob::default(); l.append(&n, 0.0, TextFormat { font_id: stil::normal(14.0), color: f.tinte, ..Default::default() }); if !no.is_empty() { l.append(no, 7.0, TextFormat { font_id: stil::normal(12.5), color: f.leise, ..Default::default() }); } ui.add(Label::new(l).truncate()).on_hover_text(if no.is_empty() { &n } else { no }) }); let (r, x) = spaet(ui, &mut merk, &schl, &mass_text(&w), |t| stil::eingabe(t, "").desired_width(78.0)); testzugang::merke(ui, &f!("Maß {n}"), r.rect); neu = x });
        self.w.mass_merk = merk;
        if let Some(t) = neu { let sk = sk.to_owned(); self.tu(move |st| { let Some(x) = mass_aus(&t) else { return st.fehler(t!("Hier geht nur eine Zahl, zum Beispiel 2,4.")) }; let id = st.id.clone(); st.d.ruf("mass_setzen", json!({"id": id, "skript": sk, "name": n, "alt": w, "wert": x}), move |st, r| { if st.id != id { return } match r { Ok(r) => st.w.masse = r, Err(e) => { st.fehler(e); st.lade_masse() } } }) }) }
    }
    fn neu_bauen(&mut self) {
        let los = |st: &mut Studio| st.sichere_dann(|st| { st.w.baut = true; let id = st.id.clone(); st.d.ruf("neu_bauen", json!({"id": id}), move |st, r| { if st.id != id { if let Err(e) = r { st.fehler(e) } return } st.w.baut = false; st.lade_masse(); match r {
            Err(e) => st.fehler(e),
            Ok(r) if r["gut"] == true => { let l: Vec<&str> = liste(&r, "bearbeitungen").iter().filter(|b| b["passt"] != true).map(|b| s(b, "name")).collect(); if l.is_empty() { st.melde(t!("Neu gebaut.")) } else { st.fehler(f!("Neu gebaut. In deiner Bearbeitung „{}“ passt ein Schritt nicht mehr zur neuen Form.", l.join("“, „"))) } }
            Ok(r) => { let (sk, aus) = (s(&r, "skript").to_owned(), s(&r, "ausgabe").trim().to_owned()); let kann = st.claude["angemeldet"] == true; st.dialog(t!("Das Skript meldet einen Fehler"), 760.0, move |st, ui| { let f = farben(ui.ctx()); stil::text(ui, f!("{sk} ist nicht durchgelaufen. Oft passt dann ein Maß nicht zu den anderen. Du kannst es zurückstellen oder Claude fragen."), stil::normal(14.0), f.tinte); ScrollArea::both().max_height(260.0).show(ui, |ui| ui.add(Label::new(RichText::new(&aus).monospace().size(12.5)).extend().selectable(true))); match crate::dialoge::fuss(ui, kann.then_some((t!("Claude fragen"), false, false))) { crate::dialoge::Fuss::Ja => { st.reiter(crate::werkstatt::Reiter::Claude); st.chat_vorgabe(t!("Nach meiner Maßänderung läuft das Skript nicht mehr durch. Schau, woran es liegt, und sag mir, was geht.")); true } crate::dialoge::Fuss::Zu => true, _ => false } }) }
        } }) });
        if self.w.akte["skripte"] == true { los(self) } else { let n = liste(&self.w.masse, "bauen").iter().map(wert_text).collect::<Vec<_>>().join(", "); self.frage(t!("Skript starten?"), f!("Zum Bauen startet das Studio {n} aus diesem Projekt. Skripte dürfen alles, was du auch darfst. Starte sie nur, wenn du ihnen vertraust."), t!("Starten"), false, los) }
    }
}
#[cfg(test)] mod test { #[test] fn masse() { for (t, x) in [("2,4", Some(2.4)), ("1.234", Some(1.234)), ("-3", Some(-3.0)), ("1.234,5", None), ("B/2", None), ("inf", None)] { assert_eq!(super::mass_aus(t), x, "{t}") } } }
