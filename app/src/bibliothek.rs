//! Bibliothek: Projekte und Modelldateien als Karten, Kategorien, Mehrfachauswahl
use texte::{f, t};
use crate::{bilder, de, dialoge::{fuss, Fuss}, liste, s, stil::{self, farben, knopf, nur, Farben}, symbole as sy, testzugang, z, Studio};
use eframe::{egui::*, glow};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashSet};

pub fn groesse(b: f64) -> String { if b > 1e6 { format!("{} MB", de(b / 1e6, 1)) } else { format!("{} KB", de(b / 1e3, 0)) } }
/// „26. Dez. 2026“ in Ortszeit
pub fn datum(t: f64, jahr: bool) -> String {
    let lokal = chrono::DateTime::from_timestamp(t as i64, 0).unwrap_or_default().with_timezone(&chrono::Local); use chrono::Datelike;
    let m = [t!("Jan."), t!("Feb."), t!("März"), t!("Apr."), t!("Mai"), t!("Juni"), t!("Juli"), t!("Aug."), t!("Sept."), t!("Okt."), t!("Nov."), t!("Dez.")][lokal.month0() as usize]; let p = if crate::sprache::en() { "" } else { "." }; if jahr { format!("{}{p} {m} {}", lokal.day(), lokal.year()) } else { format!("{}{p} {m}", lokal.day()) }
}
pub fn dauer(sek: f64) -> String { let m = (sek / 60.0).round() as i64; if m >= 60 { f!("{} h {} min", m / 60, m % 60) } else { f!("{m} min") } }
fn text_oder(v: &Value) -> String { v.as_str().map(str::to_owned).unwrap_or_default() }
enum Tat { Oeffne(String), Datei(Value), Stern(String), Waehle(String), Umbenennen(String, String), Duplizieren(String), Explorer(String), Loeschen(HashSet<String>), Einordnen(Vec<String>, Vec<String>), DateiName(Value), Bearbeiten(Value), Bambu(String), Filter(String), NeueKat, KatName(String), KatWeg(String), Ordner, Zurueck, Neu(Option<Value>), Duplikate, Los, Alle(Vec<String>, bool), Fertig, Sortiere,
}

impl Studio {
    pub fn neues_projekt(&mut self, mut v: Option<Value>) {
        // Vorlagen stehen auf Deutsch in der Datei. Parameternamen bleiben, weil Formeln sie nutzen
        if let Some(v) = v.as_mut().filter(|_| crate::en()) { let w = |x: &mut Value| if let Some(t) = x.as_str().map(|t| crate::worte::wort(t).to_owned()) { *x = json!(t) }; w(&mut v["name"]); for x in v["params"].as_array_mut().into_iter().flatten() { w(&mut x["notiz"]) } for x in v["schritte"].as_array_mut().into_iter().flatten() { w(&mut x["name"]); if x["typ"] == "text" { w(&mut x["p"]["text"]) } } }
        let n = v.as_ref().map(|v| s(v, "name").to_owned()).unwrap_or(t!("Neues Projekt").into()); let (mut n, mut erst) = (n, true); let mut modell = v.is_none() && self.neu_modell;
        self.dialog(t!("Neues Projekt"), 640.0, move |st, ui| {
            let mut a = stil::eingabe(&mut n, t!("Name des Projekts")).char_limit(60).desired_width(f32::INFINITY).show(ui); testzugang::merke(ui, t!("Name"), a.response.rect); if erst { erst = false; a.response.request_focus(); a.state.cursor.set_char_range(Some(text::CCursorRange::two(text::CCursor::new(0), text::CCursor::new(n.chars().count())))); a.state.clone().store(ui.ctx(), a.response.id); } let enter = a.response.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter));
            zweck_wahl(ui, &mut modell); stil::leise(ui, if modell { t!("Ohne Druckplatte, Filamente und Druckprüfung. Eine Druckversion kannst du später mit einem Klick erstellen.") } else { t!("Mit Druckplatte, Filamenten, Druckzeit und Druckprüfung.") });
            let leer = n.trim().is_empty(); let e = fuss(ui, Some((t!("Anlegen"), false, leer))); if (enter && !leer) || matches!(e, Fuss::Ja) { st.neu_modell = modell; st.api("neu", json!({"name": n.trim(), "doc": v, "zweck": if modell { "modell" } else { "druck" }}), |st, r| { let id = s(&r, "id").to_owned(); st.oeffne(&id) }); return true } matches!(e, Fuss::Zu)
        }) }
    fn favorit(&self, k: &str) -> bool { liste(&self.bib, "favoriten").iter().any(|f| f == k) }
    fn tue(&mut self, t: Tat) {
        let neu = |st: &mut Studio, _: Value| st.bibliothek();
        match t {
            Tat::Oeffne(i) => self.oeffne(&i), Tat::Datei(d) => self.zeige_datei(d), Tat::Filter(f) => self.filter = f, Tat::Explorer(p) => self.explorer(&p), Tat::Bambu(p) => self.bambu(&p), Tat::Neu(v) => self.neues_projekt(v), Tat::Ordner => self.ordner_dialog(), Tat::Duplikate => self.duplikate(), Tat::Fertig => self.wahl = None,
            Tat::Stern(k) => { let mut f: Vec<Value> = liste(&self.bib, "favoriten").to_vec(); if self.favorit(&k) { f.retain(|x| x != k.as_str()) } else { f.push(json!(k)) } self.api("einstellungen", json!({"favoriten": f}), move |st, _| st.bib["favoriten"] = json!(f)) }
            Tat::Waehle(k) => if let Some(w) = &mut self.wahl { if !w.remove(&k) { w.insert(k); } },
            Tat::Alle(l, an) => if let Some(w) = &mut self.wahl { for k in l { if an { w.insert(k); } else { w.remove(&k); } } },
            Tat::Umbenennen(i, n) => self.eingabe(t!("Projekt umbenennen"), &n, t!("Umbenennen"), 60, move |st, n| st.api("umbenennen", json!({"id": i, "name": n}), neu)),
            Tat::Duplizieren(i) => self.api("duplizieren", json!({"id": i}), neu),
            Tat::DateiName(d) => { let alt = s(&d, "name").to_owned(); self.eingabe(t!("Datei umbenennen"), &alt.clone(), t!("Umbenennen"), 60, move |st, n| if n != alt { st.api("datei_umbenennen", json!({"pfad": d["pfad"], "name": n}), neu) }) }
            Tat::Bearbeiten(d) => self.bearbeite(d),
            Tat::Loeschen(w) => self.loesche(w), Tat::Einordnen(p, i) => self.einordnen(p, i),
            Tat::NeueKat => self.eingabe(t!("Neue Kategorie"), "", t!("Anlegen"), 60, move |st, n| { let mut l = liste(&st.bib, "kategorien").to_vec(); l.push(json!(n)); st.api("kategorien", json!({"liste": l}), neu) }),
            Tat::KatName(k) => self.eingabe(t!("Kategorie umbenennen"), &k.clone(), t!("Umbenennen"), 60, move |st, n| { st.filter = format!("k:{n}"); st.api("kategorien", json!({"umbenennen": {k: n}}), neu) }),
            Tat::KatWeg(k) => { let u = liste(&self.bib, "kategorien").iter().any(|x| x.as_str().is_some_and(|x| x.starts_with(&format!("{k} / ")))); self.frage(t!("Kategorie löschen?"), f!("„{k}“ verschwindet. Die Modelle darin bleiben und haben danach keine Kategorie.{}", if u { t!(" Unterkategorien bleiben als eigene Kategorien erhalten.") } else { "" }), t!("Löschen"), true, move |st| { st.filter = "alle".into(); st.api("kategorien", json!({"umbenennen": {k: ""}}), neu) }) }
            Tat::Zurueck => self.api("ablage_zurueck", json!({}), |st, _| { st.melde(t!("Die Zuordnung von vorher gilt wieder.")); st.bibliothek() }),
            Tat::Los => { let t = self.neu_text.trim().to_owned(); if t.is_empty() { return } if self.claude["angemeldet"] != true { return self.anmelden() } let n: String = t.split(['.', ',', ';', ':', '\n']).next().unwrap_or("").chars().take(42).collect(); self.api("neu", json!({"name": if n.trim().is_empty() { t!("Neues Teil") } else { n.trim() }, "zweck": if self.neu_modell { "modell" } else { "druck" }}), move |st, r| { st.neu_text.clear(); let id = s(&r, "id").to_owned(); st.oeffne_dann(&id, move |st| st.chat_start(&t)) }) }
            Tat::Sortiere => { if self.claude["angemeldet"] != true { return self.anmelden() } self.bchat = true; self.chat_wechsel(); self.chat_vorgabe(t!("Ordne alle Modelle, die noch keine Kategorie haben, sinnvollen Kategorien zu. Markiere Testdrucke und fremde Vorlagen als solche und ordne Dateien vorhandenen Projekten zu, wo es eindeutig ist.")) }
        }
    }
    fn entferne(&mut self, pfade: Vec<String>, projekte: Vec<String>, behalten: Option<Value>) {
        let mut q = json!({"pfade": pfade, "projekte": projekte}); if let Some(b) = behalten { q["behalten"] = b }
        self.api("entfernen", q, |st, r| { st.melde(f!("{} in den Papierkorb verschoben.", r["ok"])); let n = liste(&r, "nicht").to_vec(); if !n.is_empty() { st.dialog(t!("Nicht alles ging"), 640.0, move |_, ui| { let f = farben(ui.ctx()); for x in &n { stil::text(ui, s(x, "name"), stil::dick(14.0), f.tinte); stil::text(ui, s(x, "grund"), stil::normal(14.0), f.rot); } matches!(fuss(ui, None), Fuss::Zu) }) } st.bibliothek() })
    }
    fn loesche(&mut self, w: HashSet<String>) {
        let p: Vec<String> = w.iter().filter_map(|k| k.strip_prefix("p:").map(str::to_owned)).collect(); let d: Vec<Value> = liste(&self.bib, "dateien").iter().filter(|d| w.contains(s(d, "pfad"))).cloned().collect(); let n = p.len() + d.len(); if n == 0 { return }
        let mut t = vec![]; if !d.is_empty() { t.push(f!("{} {} in den Windows-Papierkorb ({}).", d.len(), if d.len() == 1 { t!("Datei kommt") } else { t!("Dateien kommen") }, groesse(d.iter().map(|d| z(d, "gr")).sum()))) } if !p.is_empty() { t.push(f!("{} {} in den Ordner _papierkorb im 3D Studio-Ordner.", p.len(), if p.len() == 1 { t!("Projekt kommt") } else { t!("Projekte kommen") })) } t.push(t!("Von dort lässt sich alles zurückholen.").into()); let t = t.join(" ");
        self.dialog(if n == 1 { t!("Ein Modell entfernen?").to_owned() } else { f!("{n} Modelle entfernen?") }, 640.0, move |st, ui| {
            let f = farben(ui.ctx()); stil::text(ui, &t, stil::normal(14.0), f.tinte); ScrollArea::vertical().max_height(ui.ctx().content_rect().height() * 0.48).show(ui, |ui| { for i in &p { stil::text(ui, f!("•  Projekt: {i}"), stil::normal(14.0), f.tinte); } for x in &d { ui.horizontal(|ui| { stil::text(ui, format!("•  {}.{}", s(x, "name"), s(x, "typ")), stil::normal(14.0), f.tinte); stil::leise(ui, s(x, "ordner")) }); } });
            match fuss(ui, Some((t!("In den Papierkorb"), true, false))) { Fuss::Ja => { st.entferne(d.iter().map(|d| s(d, "pfad").to_owned()).collect(), p.clone(), None); true } Fuss::Zu => true, _ => false }
        })
    }
    fn duplikate(&mut self) {
        let alle = liste(&self.bib, "dateien").to_vec(); let mut g: BTreeMap<String, Vec<Value>> = BTreeMap::new(); for d in &alle { if let Some(o) = d["kopie"].as_str().filter(|o| !o.is_empty()) { g.entry(o.into()).or_default().push(d.clone()) } }
        let von = move |p: &str| alle.iter().find(|d| s(d, "pfad") == p).cloned().unwrap_or_default(); let gruppen: Vec<(Value, Vec<Value>)> = g.into_iter().map(|(o, l)| (von(&o), l)).collect(); let mut an: HashSet<String> = gruppen.iter().flat_map(|(o, l)| l.iter().filter(|d| s(d, "ordner") == s(o, "ordner")).map(|d| s(d, "pfad").to_owned())).collect(); let fremd = gruppen.iter().any(|(_, l)| l.iter().any(|d| !an.contains(s(d, "pfad"))));
        self.dialog(t!("Duplikate löschen"), 640.0, move |st, ui| {
            let f = farben(ui.ctx()); stil::text(ui, t!("Diese Dateien haben genau denselben Inhalt. Je Gruppe bleibt die erste Datei erhalten. Die angehakten kommen in den Windows-Papierkorb."), stil::normal(14.0), f.tinte); if fremd { stil::text(ui, t!("Kopien in anderen Ordnern sind nicht angehakt, weil sie dort zu einem Projekt gehören können."), stil::normal(14.0), f.gelb); }
            ScrollArea::vertical().max_height(ui.ctx().content_rect().height() * 0.48).show(ui, |ui| for (o, l) in &gruppen { ui.horizontal_wrapped(|ui| { stil::text(ui, s(o, "name"), stil::dick(14.0), f.tinte); stil::leise(ui, f!("bleibt · {} · {}", s(o, "ordner"), groesse(z(o, "gr")))); }); for d in l { let p = s(d, "pfad"); let mut a = an.contains(p); if ui.checkbox(&mut a, format!("{}{}", s(d, "name"), if s(d, "ordner") != s(o, "ordner") { format!("  ({})", s(d, "ordner")) } else { String::new() })).changed() { if a { an.insert(p.into()); } else { an.remove(p); } } } stil::strich(ui); });
            let w: Vec<(&Value, &Value)> = gruppen.iter().flat_map(|(o, l)| l.iter().map(move |d| (o, d))).filter(|(_, d)| an.contains(s(d, "pfad"))).collect(); let t = f!("{} in den Papierkorb ({})", w.len(), groesse(w.iter().map(|x| z(x.1, "gr")).sum()));
            match fuss(ui, Some((&t, true, w.is_empty()))) { Fuss::Ja => { let b: serde_json::Map<String, Value> = w.iter().map(|(o, d)| (s(d, "pfad").to_owned(), o["pfad"].clone())).collect(); st.entferne(b.keys().cloned().collect(), vec![], Some(Value::Object(b))); true } Fuss::Zu => true, _ => false }
        })
    }
    fn einordnen(&mut self, pfade: Vec<String>, projekte: Vec<String>) {
        let ein = pfade.len() + projekte.len() == 1; let b = &self.bib; let x = if !ein { Value::Null } else if let Some(p) = pfade.first() { liste(b, "dateien").iter().find(|d| s(d, "pfad") == p).cloned().unwrap_or_default() } else { liste(b, "projekte").iter().find(|p| s(p, "id") == projekte[0]).cloned().unwrap_or_default() };
        let paare = |v: &Value| -> Vec<(String, String)> { v.as_object().into_iter().flatten().map(|(k, t)| (k.clone(), text_oder(t))).collect() }; let mit = |mut l: Vec<(String, String)>| { if !ein { l.insert(0, ("\0".into(), t!("Nicht ändern").into())) } l };
        let kats: Vec<String> = liste(b, "kategorien").iter().map(text_oder).collect(); let mut pl = vec![(String::new(), t!("Kein Projekt").to_owned())]; pl.extend(liste(b, "projekte").iter().map(|p| (s(p, "id").to_owned(), s(p, "name").to_owned()))); let mut al = vec![(String::new(), t!("Modell").to_owned())]; al.extend(paare(&b["arten"]).into_iter().filter(|(k, _)| !["modell", "notiz", "foto", "dokument"].contains(&k.as_str())));
        let (pl, al, sl) = (mit(pl), mit(al), mit(paare(&b["status"]))); let start = |k: &str| if ein { s(&x, k).to_owned() } else { "\0".into() }; let (mut kat, mut pro, mut art, mut st_) = (s(&x, "kategorie").to_owned(), start("projekt"), start("art"), start("status"));
        self.dialog(if ein { f!("„{}“ einordnen", s(&x, "name")) } else { f!("{} Modelle einordnen", pfade.len() + projekte.len()) }, 640.0, move |st, ui| {
            let f = farben(ui.ctx()); let feld = |ui: &mut Ui, n: &str, i: &mut dyn FnMut(&mut Ui)| { ui.horizontal(|ui| { ui.allocate_ui(vec2(108.0, 32.0), |ui| { ui.set_min_width(108.0); stil::text(ui, n, stil::normal(14.0), f.leise) }); i(ui) }); };
            let auswahl = |ui: &mut Ui, n: &str, w: &mut String, l: &[(String, String)]| { ComboBox::from_id_salt(n).width(ui.available_width() - 8.0).selected_text(l.iter().find(|x| x.0 == *w).map_or("", |x| &x.1)).show_ui(ui, |ui| for (k, t) in l { ui.selectable_value(w, k.clone(), t); }); };
            feld(ui, t!("Kategorie"), &mut |ui| { let r = ui.add(stil::eingabe(&mut kat, if ein { t!("z. B. Werkstatt / Skadis") } else { t!("Leer lassen, um nichts zu ändern") }).desired_width(ui.available_width() - 56.0)); testzugang::merke(ui, t!("Kategorie"), r.rect); let k = nur(sy::PFEIL, t!("Vorhandene Kategorien")).zeig(ui); Popup::menu(&k).show(|ui| for x in &kats { if knopf(None, x).still().links().zeig(ui).clicked() { kat = x.clone() } }); });
            if !pfade.is_empty() { feld(ui, t!("Projekt"), &mut |ui| auswahl(ui, "projekt", &mut pro, &pl)); feld(ui, t!("Art"), &mut |ui| auswahl(ui, "art", &mut art, &al)) } if !projekte.is_empty() { feld(ui, t!("Status"), &mut |ui| auswahl(ui, "status", &mut st_, &sl)) }
            match fuss(ui, Some((t!("Speichern"), false, false))) { Fuss::Ja => { let mut q = json!({"pfade": pfade, "projekte": projekte}); if ein || !kat.trim().is_empty() { q["kategorie"] = json!(kat.trim()) } if !pfade.is_empty() { if pro != "\0" { q["projekt"] = json!(pro) } if art != "\0" { q["art"] = json!(art) } } if !projekte.is_empty() && st_ != "\0" { q["status"] = json!(st_) } st.api("ordnen", q, |st, _| st.bibliothek()); true } Fuss::Zu => true, _ => false }
        })
    }
    pub fn ordner_dialog(&mut self) {
        let mut l: Vec<String> = liste(&self.bib, "ordner").iter().map(text_oder).collect(); let mut neu = String::new();
        self.dialog(t!("Ordner in der Bibliothek"), 640.0, move |st, ui| {
            let f = farben(ui.ctx()); stil::text(ui, t!("Das Studio zeigt alle STL-, 3MF- und STEP-Dateien aus diesen Ordnern. Die Dateien bleiben, wo sie sind."), stil::normal(14.0), f.leise); let mut weg = None;
            for (i, o) in l.iter().enumerate() { ui.horizontal(|ui| stil::rechts(ui, |ui| { if nur(sy::X, t!("Ordner nicht mehr zeigen")).zeig(ui).clicked() { weg = Some(i) } ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::kurz(ui, o, stil::normal(14.0), f.tinte)) })); } if let Some(i) = weg { l.remove(i); }
            let mut dazu = false; ui.horizontal(|ui| { ui.add(stil::eingabe(&mut neu, "C:\\Users\\…\\Modelle").desired_width(ui.available_width() - 130.0)); dazu = knopf(None, t!("Hinzufügen")).zeig(ui).clicked() }); let k = fuss(ui, Some((t!("Speichern"), false, false))); let n = neu.trim().trim_matches('"').to_owned();
            if (dazu || matches!(k, Fuss::Ja)) && !n.is_empty() { if !l.contains(&n) { l.push(n) } neu.clear() } match k { Fuss::Ja => { st.api("einstellungen", json!({"ordner": l}), |st, _| st.bibliothek()); true } Fuss::Zu => true, _ => false }
        })
    }

    pub fn zeig_bibliothek(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); if self.bib.is_null() { ui.centered_and_justified(|ui| stil::text(ui, if self.d.tot { t!("Der Rechenteil läuft nicht. Bitte 3D Studio neu starten.") } else { t!("Modelle werden geladen …") }, stil::normal(14.0), f.leise)); return }
        let mut taten: Vec<Tat> = vec![]; let b = std::mem::take(&mut self.bib); let (pro, dat, kats) = (liste(&b, "projekte"), liste(&b, "dateien"), liste(&b, "kategorien")); let echt: Vec<&Value> = dat.iter().filter(|d| s(d, "kopie").is_empty()).collect(); let filter = self.filter.clone();
        let in_kat = |x: &Value, k: &str| { let e = s(x, "kategorie"); if k.is_empty() { e.is_empty() } else { e == k || e.starts_with(&format!("{k} / ")) } }; let zahl = |k: &str| pro.iter().chain(echt.iter().copied()).filter(|x| in_kat(x, k)).count(); let fav = liste(&b, "favoriten"); let ist_fav = |k: &str| fav.iter().any(|x| x == k);
        let von_mw = |p: &Value| !p["mw"].is_null(); let mein = |_: &Value| true; let meine = t!("Projekte");
        // ---------- Filter ----------
        Panel::left("filter").exact_size(230.0).resizable(false).show_separator_line(true).frame(Frame::new().fill(f.flaeche).inner_margin(12.0)).show(ui, |ui| ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            ui.spacing_mut().item_spacing.y = 2.0; let breite = ui.available_width() - 2.0; let e = |ui: &mut Ui, k: &str, sym: &str, t: &str, n: usize, ein: f32| { ui.horizontal(|ui| { ui.add_space(ein); knopf(sym, t).still().an(filter == k).links().zahl(n).breit(breite - ein).zeig(ui) }).inner };
            for (k, i, t, n) in [("alle", sy::GANZ, t!("Alles"), pro.len() + dat.len()), ("projekte", sy::STIFT, meine, pro.iter().filter(|p| mein(p)).count()), ("mw", sy::NETZ, t!("Von MakerWorld"), pro.iter().filter(|p| von_mw(p)).count()), ("fav", sy::STERN, t!("Favoriten"), fav.len())] { if e(ui, k, i, t, n, 0.0).clicked() { taten.push(Tat::Filter(k.into())) } }
            ui.add_space(14.0); ui.horizontal(|ui| { ui.add_space(10.0); stil::h3(ui, t!("Kategorien")); stil::rechts(ui, |ui| if nur(sy::PLUS, t!("Neue Kategorie")).klein().zeig(ui).clicked() { taten.push(Tat::NeueKat) }) });
            for k in kats {
                let k = k.as_str().unwrap_or(""); let ein = if k.contains(" / ") { 18.0 } else { 0.0 }; let titel = f!("Kategorie „{k}“ bearbeiten"); let (r, m) = ui.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 0.0; ui.add_space(ein); (knopf(sy::ORDNER, k.rsplit(" / ").next().unwrap_or(k)).still().an(filter == format!("k:{k}")).links().zahl(zahl(k)).breit(breite - ein - 26.0).zeig(ui).on_hover_text(k), nur(sy::MEHR, &titel).klein().zeig(ui)) }).inner; if r.clicked() { taten.push(Tat::Filter(format!("k:{k}"))) }
                let mut menue = |ui: &mut Ui| { ui.spacing_mut().item_spacing.y = 0.0; if knopf(sy::STIFT, t!("Umbenennen")).still().links().breit(180.0).zeig(ui).clicked() { taten.push(Tat::KatName(k.into())); ui.close() } if knopf(sy::WEG, t!("Löschen")).still().links().breit(180.0).zeig(ui).clicked() { taten.push(Tat::KatWeg(k.into())); ui.close() } }; Popup::menu(&m).id(Id::unique(("kat", k))).show(&mut menue); r.context_menu(menue);
            }
            if e(ui, "k:", sy::ZU, t!("Ohne Kategorie"), zahl(""), 0.0).clicked() { taten.push(Tat::Filter("k:".into())) } if knopf(sy::CLAUDE, t!("Von Claude ordnen lassen")).still().claude().links().breit(breite).zeig(ui).clicked() { taten.push(Tat::Sortiere) }
            if b["zurueck"] == true && knopf(sy::RUECK, t!("Ordnung zurücknehmen")).still().links().breit(breite).zeig(ui).clicked() { taten.push(Tat::Zurueck) }
            ui.add_space(14.0); ui.horizontal(|ui| { ui.add_space(10.0); stil::h3(ui, t!("Ordner auf dem PC")) }); ui.add_space(4.0); let mut o: BTreeMap<String, (String, usize)> = BTreeMap::new(); for d in dat { let x = o.entry(s(d, "ordner").to_lowercase()).or_insert((s(d, "ordner").into(), 0)); x.1 += 1 }
            for (n, a) in o.values() { let t = n.split_once('\\').map_or(n.clone(), |x| x.1.replace('\\', " / ")); if e(ui, &format!("o:{n}"), sy::ORDNER, &t, *a, 0.0).on_hover_text(n).clicked() { taten.push(Tat::Filter(format!("o:{n}"))) } }
            if knopf(sy::PLUS, t!("Ordner verwalten")).still().links().breit(breite).zeig(ui).clicked() { taten.push(Tat::Ordner) }
        }));
        // ---------- Karten ----------
        let such: Vec<String> = self.suche.to_lowercase().split_whitespace().map(str::to_owned).collect(); let passt = |t: String| { let t = t.to_lowercase(); such.iter().all(|s| t.contains(s)) }; let kf = filter.strip_prefix("k:"); let arten = &b["arten"];
        let p_da: Vec<&Value> = pro.iter().filter(|p| passt([s(p, "name"), s(p, "kategorie"), s(p, "beschreibung"), s(&p["mw"], "von")].join(" ")) && match filter.as_str() { "alle" => true, "projekte" => mein(p), "mw" => von_mw(p), "fav" => ist_fav(&format!("p:{}", s(p, "id"))), _ => kf.is_some_and(|k| in_kat(p, k)) }).collect();
        let d_da: Vec<&Value> = dat.iter().filter(|d| passt([s(d, "name"), s(d, "ordner"), s(d, "typ"), s(d, "kategorie"), s(d, "projekt"), s(arten, s(d, "art"))].join(" ")) && (self.kopien || s(d, "kopie").is_empty() || filter == "fav") && (filter == "alle" || kf.is_some_and(|k| in_kat(d, k)) || filter == "fav" && ist_fav(s(d, "pfad")) || filter.strip_prefix("o:") == Some(s(d, "ordner")))).collect();
        let bereich = ui.available_rect_before_wrap(); let start = such.is_empty() && ["alle", "projekte"].contains(&filter.as_str()); let kopien = dat.iter().filter(|d| !s(d, "kopie").is_empty()).count();
        CentralPanel::default().frame(Frame::new().fill(f.flaeche).inner_margin(Margin { left: 20, right: 12, top: 0, bottom: 0 })).show(ui, |ui| ScrollArea::vertical().auto_shrink(false).show_viewport(ui, |ui, _| {
            ui.set_width(ui.available_width() - 8.0); ui.spacing_mut().item_spacing = vec2(8.0, 0.0); ui.add_space(16.0);
            if start {
                ui.add_space(18.0); stil::text(ui, t!("Mit Claude ein neues Teil bauen"), stil::serifen(28.0), f.tinte); ui.add_space(12.0);
                ui.horizontal(|ui| { let b = ui.available_width() - 78.0; let r = ui.add_sized([b, 64.0], TextEdit::multiline(&mut self.neu_text).hint_text(if self.neu_modell { t!("Zum Beispiel: Kleines Raumschiff mit runden Düsen und blauen Streifen") } else { t!("Zum Beispiel: Wandhalter für einen Akkuschrauber, 60 mm Griffbreite, zwei Schrauben M4") }).desired_rows(2).margin(Margin::symmetric(14, 12)).return_key(KeyboardShortcut::new(Modifiers::SHIFT, Key::Enter))); testzugang::merke(ui, t!("Neues Teil"), r.rect); let enter = r.has_focus() && ui.input(|i| i.key_pressed(Key::Enter) && !i.modifiers.shift); let mut k = knopf(None, t!("Bauen")).haupt(); k.hoch = 64.0; if k.zeig(ui).clicked() || enter { taten.push(Tat::Los) } }); ui.add_space(6.0); zweck_wahl(ui, &mut self.neu_modell);
                ui.add_space(6.0); if self.claude["angemeldet"] == true { ui.horizontal(|ui| self.modell_knopf(ui)); } else { ui.horizontal(|ui| { stil::text(ui, crate::worte::wort(crate::chat::DAFUER), stil::normal(14.0), f.leise); if knopf(None, crate::worte::wort(crate::chat::VERBINDEN)).haupt().zeig(ui).clicked() { self.anmelden() } }); }
                ui.add_space(22.0); stil::h2(ui, t!("Selbst beginnen")); ui.add_space(10.0);
                ui.horizontal_wrapped(|ui| { ui.spacing_mut().item_spacing = vec2(8.0, 8.0); if vorlage(ui, &f, t!("Leeres Projekt"), t!("Selbst zeichnen und bauen")) { taten.push(Tat::Neu(None)) } for v in &self.vorlagen { if vorlage(ui, &f, crate::worte::wort(s(v, "name")), crate::worte::wort(s(v, "text"))) { taten.push(Tat::Neu(Some(v.clone()))) } } });
                ui.add_space(22.0);
            }
            let gruppen = [(meine, p_da.clone(), true)];
            for (titel, l, eigen) in &gruppen { if l.is_empty() { continue } let _ = eigen; stil::h2(ui, *titel); ui.add_space(10.0); ui.push_id(*titel, |ui| raster(ui, l.len(), |ui, i, r| {
                let p = l[i]; let (id, name) = (s(p, "id"), s(p, "name")); let k = format!("p:{id}"); let sc = p["schritte"].as_u64().unwrap_or(0);
                let mut u: Vec<String> = vec![]; if !s(p, "version").is_empty() { u.push(f!("Version {}{}", s(p, "version"), if s(p, "reife") == "frei" { " ✓" } else { "" })) } let st = s(&b["status"], s(p, "status")); if !st.is_empty() { u.push(st.into()) } u.push(if s(p, "art") == "code" { t!("Skript-Projekt").into() } else if sc == 1 { t!("1 Schritt").into() } else { f!("{sc} Schritte") }); if s(p, "zweck") == "modell" { u.push(t!("nicht zum Drucken").into()) }
                let auf = Tat::Oeffne(id.into());
                let bild =
                    if z(p, "bild") > 0.0 { Some((format!("{k}|{}", p["bild"]), json!({"id": id}))) } else if !s(p, "datei").is_empty() { Some((format!("{}|{}", s(p, "datei"), p["zeit"]), json!({"pfad": p["datei"]}))) } else { None };
                self.karte(ui, r, &f, Karte { kenn: &k, titel: name, unter: &u.join(" · "), druck: &p["druck"], mark: s(p, "kategorie"), bild, fav: ist_fav(&k), datei: std::fs::metadata(s(p, "datei")).map_or(true, |m| m.len() < 40_000_000),
                }, &mut taten, auf, &mut |ui, t| {
                    if m(ui, sy::ORDNER, t!("Einordnen")) { t.push(Tat::Einordnen(vec![], vec![id.into()])) } if m(ui, sy::STIFT, t!("Umbenennen")) { t.push(Tat::Umbenennen(id.into(), name.into())) } if s(p, "art") != "code" && m(ui, sy::KOPIE, t!("Duplizieren")) { t.push(Tat::Duplizieren(id.into())) } if m(ui, sy::ORDNER, t!("Im Explorer zeigen")) { t.push(Tat::Explorer(format!("{}\\{id}", s(&b, "daten")))) } if m(ui, sy::WEG, t!("In den Papierkorb")) { t.push(Tat::Loeschen([format!("p:{id}")].into())) } });
            })); ui.add_space(22.0) }
            if !d_da.is_empty() { ui.horizontal(|ui| { stil::h2(ui, f!("Modelldateien ({})", d_da.len())); if kopien > 0 { stil::rechts(ui, |ui| { if knopf(sy::KOPIE, t!("Duplikate löschen")).zeig(ui).clicked() { taten.push(Tat::Duplikate) } ui.checkbox(&mut self.kopien, RichText::new(f!("Kopien zeigen ({kopien})")).font(stil::normal(12.5)).color(f.leise)) }); } }); ui.add_space(10.0); raster(ui, d_da.len(), |ui, i, r| {
                let d = d_da[i]; let p = s(d, "pfad"); let mark: Vec<&str> = [s(arten, s(d, "art")), if s(d, "projekt").is_empty() { s(d, "kategorie") } else { s(d, "projekt") }].into_iter().filter(|x| !x.is_empty()).collect();
                self.karte(ui, r, &f, Karte { kenn: p, titel: s(d, "name"), unter: &format!("{} · {} · {}{}", s(d, "typ").to_uppercase(), groesse(z(d, "gr")), datum(z(d, "zeit"), true), if s(d, "kopie").is_empty() { "" } else { t!(" · doppelt") }), druck: &d["druck"], mark: &mark.join(" · "), bild: Some((format!("{p}|{}", d["zeit"]), json!({"pfad": p}))), fav: ist_fav(p), datei: z(d, "gr") < 4e7,
                }, &mut taten, Tat::Datei(d.clone()), &mut |ui, t| {
                    if m(ui, sy::ORDNER, t!("Einordnen")) { t.push(Tat::Einordnen(vec![p.into()], vec![])) } if m(ui, sy::STIFT, t!("Umbenennen")) { t.push(Tat::DateiName(d.clone())) } if m(ui, sy::QUADER, t!("Als Projekt bearbeiten")) { t.push(Tat::Bearbeiten(d.clone())) }
                    if m(ui, sy::DRUCK, t!("In Bambu Studio öffnen")) { t.push(Tat::Bambu(p.into())) } if m(ui, sy::ORDNER, t!("Im Explorer zeigen")) { t.push(Tat::Explorer(p.into())) } if m(ui, sy::WEG, t!("In den Papierkorb")) { t.push(Tat::Loeschen([p.to_owned()].into())) } });
            }) }
            if p_da.is_empty() && d_da.is_empty() && filter != "projekte" { ui.vertical_centered(|ui| { ui.add_space(48.0); stil::text(ui, if such.is_empty() { t!("Hier ist noch nichts.").to_owned() } else { f!("Nichts gefunden für „{}“.", self.suche) }, stil::normal(14.0), f.leise); ui.add_space(10.0); if !such.is_empty() && knopf(None, t!("Suche leeren")).zeig(ui).clicked() { self.suche.clear() } }); }
            ui.add_space(40.0);
        }));
        if let Some(w) = &self.wahl {
            let da: Vec<String> = p_da.iter().map(|p| format!("p:{}", s(p, "id"))).chain(d_da.iter().map(|d| s(d, "pfad").to_owned())).collect(); let alle = !da.is_empty() && da.iter().all(|k| w.contains(k)); let leer = w.is_empty();
            Area::new(Id::unique("wahl")).fixed_pos(pos2(bereich.center().x, bereich.bottom() - 18.0)).pivot(Align2::CENTER_BOTTOM).order(Order::Middle).show(ui.ctx(), |ui| Frame::new().fill(f.flaeche).stroke(Stroke::new(1.0, f.linie)).corner_radius(10.0).inner_margin(Margin { left: 14, right: 8, top: 8, bottom: 8 }).shadow(epaint::Shadow { offset: [0, 6], blur: 24, spread: 0, color: Color32::from_black_alpha(68) }).show(ui, |ui| ui.horizontal(|ui| {
                ui.add(Label::new(RichText::new(if leer { t!("Modelle anklicken").to_owned() } else { f!("{} gewählt", w.len()) }).font(stil::dick(14.0))).extend()); if knopf(None, if alle { t!("Keine") } else { t!("Alle sichtbaren") }).zeig(ui).clicked() { taten.push(Tat::Alle(da, !alle)) }
                if knopf(sy::ORDNER, t!("Einordnen")).aus(leer).zeig(ui).clicked() { let (p, d): (Vec<String>, Vec<String>) = w.iter().cloned().partition(|k| k.starts_with("p:")); taten.push(Tat::Einordnen(d, p.into_iter().map(|k| k[2..].to_owned()).collect())) } if knopf(sy::WEG, t!("In den Papierkorb")).weg().aus(leer).zeig(ui).clicked() { taten.push(Tat::Loeschen(w.clone())) } if knopf(None, t!("Fertig")).zeig(ui).clicked() { taten.push(Tat::Fertig) }
            })));
        }
        self.bib = b; for t in taten { self.tue(t) }
    }
    /// Vorschaubild einer Datei oder eines Projekts; fehlt es, malt die App es im Hintergrund
    pub fn vorschaubild(&mut self, ui: &Ui, br: Rect, key: String, q: Value, malbar: bool, f: &Farben) {
        match self.vorschau.get(&key).cloned() {
            None => { self.vorschau.insert(key.clone(), None); let pf = q["pfad"].as_str().map(str::to_owned); self.d.ruf("vorschau", q, move |st, r| { let b = r.ok().map(|r| s(&r, "bild").to_owned()).unwrap_or_default(); if b.is_empty() { if let Some(p) = pf.filter(|_| malbar) { st.malen.push(format!("{key}\n{p}")) } } st.bilder.vergiss(&b); st.vorschau.insert(key, Some(b)); }) }
            Some(Some(b)) if !b.is_empty() => if let Some(Some(t)) = self.bilder.datei(&b) { bilder::passe(ui, &t, br); return }, _ => {} }
        sy::male(ui.painter(), sy::QUADER, Rect::from_center_size(br.center(), Vec2::splat(18.0)), f.leise)
    }
    #[allow(clippy::too_many_arguments)]
    fn karte(&mut self, ui: &mut Ui, r: Rect, f: &Farben, k: Karte, taten: &mut Vec<Tat>, auf: Tat, menue: &mut dyn FnMut(&mut Ui, &mut Vec<Tat>)) {
        let a = ui.interact(r, ui.scope_id().with(("karte", k.kenn)), Sense::click()).on_hover_cursor(CursorIcon::PointingHand); testzugang::merke(ui, k.titel, r); let gewaehlt = self.wahl.as_ref().map(|w| w.contains(k.kenn)); let ueber = ui.rect_contains_pointer(r); let p = ui.painter().clone();
        p.rect(r, 8.0, f.feld, Stroke::new(if gewaehlt == Some(true) { 2.0 } else { 1.0 }, if ueber || gewaehlt == Some(true) { f.akzent } else { f.linie }), StrokeKind::Inside); let br = Rect::from_min_size(r.min + vec2(1.0, 1.0), vec2(r.width() - 2.0, (r.width() - 2.0) * 0.75)); p.rect_filled(br, CornerRadius { nw: 7, ne: 7, sw: 0, se: 0 }, f.buehne);
        if let Some((key, q)) = k.bild { self.vorschaubild(ui, br, key, q, k.datei, f) } else { sy::male(&p, sy::QUADER, Rect::from_center_size(br.center(), Vec2::splat(18.0)), f.leise) }
        let mut c = ui.new_child(UiBuilder::new().max_rect(Rect::from_min_max(pos2(r.left() + 10.0, br.bottom() + 8.0), r.max - vec2(10.0, 8.0)))); c.set_clip_rect(r.intersect(ui.clip_rect())); c.spacing_mut().item_spacing.y = 1.0;
        let mut job = text::LayoutJob::simple(k.titel.into(), stil::dick(14.0), f.tinte, r.width() - 20.0); job.wrap.max_rows = 2; job.wrap.break_anywhere = false; c.label(job); let mut job = text::LayoutJob::simple(k.unter.into(), stil::normal(12.5), f.leise, r.width() - 20.0); job.wrap.max_rows = 2; c.label(job);
        if z(k.druck, "gramm") > 0.0 { c.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 4.0; let (q, _) = ui.allocate_exact_size(vec2(13.0, 16.0), Sense::hover()); sy::male(ui.painter(), sy::UHR, Rect::from_center_size(q.center(), Vec2::splat(13.0)), f.leise); let t = if z(k.druck, "zeit") > 0.0 { format!("{} · {} g", dauer(z(k.druck, "zeit")), de(z(k.druck, "gramm"), 0)) } else { format!("{} g", de(z(k.druck, "gramm"), 0)) }; stil::leise(ui, t) }).response.on_hover_text(t!("Druckzeit und Filament")); }
        if !k.mark.is_empty() { c.add_space(4.0); stil::chip(&mut c, k.mark) }
        if let Some(an) = gewaehlt { let m = r.min + vec2(19.0, 19.0); p.circle(m, 11.0, if an { f.akzent } else { f.feld }, Stroke::new(1.5, if an { f.akzent } else { f.leise })); if an { sy::male(&p, sy::PRUEFEN, Rect::from_center_size(m, Vec2::splat(14.0)), f.auf) } if a.clicked() { taten.push(Tat::Waehle(k.kenn.into())) } return }
        let mut e = ui.new_child(UiBuilder::new().id_salt(("ecke", k.kenn)).max_rect(Rect::from_min_size(pos2(r.right() - 66.0, r.top() + 6.0), vec2(60.0, 28.0))).layout(Layout::right_to_left(Align::Min))); e.spacing_mut().item_spacing.x = 4.0; let offen = Popup::is_id_open(ui.ctx(), Id::unique(("menue", k.kenn)));
        if ueber || offen { let mut b = knopf(sy::MEHR, "").titel(t!("Mehr")).breit(28.0); b.hoch = 28.0; let x = b.zeig(&mut e); Popup::menu(&x).id(Id::unique(("menue", k.kenn))).show(|ui| { ui.spacing_mut().item_spacing.y = 0.0; menue(ui, taten) }); }
        if ueber || offen || k.fav { let mut b = knopf(sy::STERN, "").titel(t!("Favorit")).breit(28.0).an(k.fav); b.hoch = 28.0; if b.zeig(&mut e).clicked() { taten.push(Tat::Stern(k.kenn.into())); return } }
        if a.clicked() { taten.push(auf) } a.context_menu(|ui| { ui.spacing_mut().item_spacing.y = 0.0; menue(ui, taten) });
    }
    /// Vorschaubilder für Dateien ohne eigenes Bild, eins nach dem anderen
    pub fn male_vorschau(&mut self, gl: &std::sync::Arc<glow::Context>) {
        if self.malt { return }
        if self.modus != crate::Modus::Bibliothek { return }
        let Some(x) = self.malen.pop() else { return }; let Some((key, pfad)) = x.split_once('\n').map(|(a, b)| (a.to_owned(), b.to_owned())) else { return }; self.malt = true; let gl = gl.clone();
        self.d.ruf("netz", json!({"pfad": pfad}), move |st, r| { st.malt = false; let Ok(mut n) = r else { return }; let mut a = crate::Ansicht { zeichner: st.a.zeichner.clone(), ..Default::default() }; a.setze(crate::ansicht::koerper_aus(&mut n, &Default::default())); let Some(png) = a.bild(&gl) else { return }; use base64::Engine; let t = base64::engine::general_purpose::STANDARD.encode(&png); let k = format!("bild:{key}"); st.bilder.daten(&k, png); st.vorschau.insert(key, Some(k)); st.d.ruf("bild", json!({"pfad": pfad, "png": t}), |_, _| {}) });
    }
}
struct Karte<'a> { kenn: &'a str, titel: &'a str, unter: &'a str, druck: &'a Value, mark: &'a str, bild: Option<(String, Value)>, fav: bool, datei: bool,
}
/// Zum Drucken oder nur als Modell
fn zweck_wahl(ui: &mut Ui, modell: &mut bool) { ui.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 4.0; for (an, sym, t) in [(false, sy::DRUCK, t!("Zum Drucken")), (true, sy::QUADER, t!("Nur als 3D-Modell"))] { if knopf(sym, t).an(*modell == an).zeig(ui).clicked() { *modell = an } } }); }
fn m(ui: &mut Ui, sym: &str, t: &str) -> bool { let k = knopf(sym, t).links().breit(230.0); let k = if sym == sy::WEG { stil::Knopf { art: stil::Art::Still, ..k } } else { k.still() }; let r = k.zeig(ui).clicked(); if r { ui.close() } r }
fn vorlage(ui: &mut Ui, f: &Farben, t: &str, u: &str) -> bool {
    let (a, b) = (ui.painter().layout_no_wrap(t.into(), stil::dick(14.0), f.tinte), ui.painter().layout_no_wrap(u.into(), stil::normal(12.5), f.leise)); let (r, e) = ui.allocate_exact_size(vec2(a.size().x.max(b.size().x) + 24.0, a.size().y + b.size().y + 18.0), Sense::click());
    ui.painter().rect(r, 8.0, f.feld, Stroke::new(1.0, if e.hovered() { f.leise } else { f.linie }), StrokeKind::Inside); let y = a.size().y; ui.painter().galley(r.min + vec2(12.0, 8.0), a, f.tinte); ui.painter().galley(r.min + vec2(12.0, 9.0 + y), b, f.leise); testzugang::merke(ui, t, r); e.on_hover_cursor(CursorIcon::PointingHand).clicked()
}
/// Karten gleicher Größe, so viele Spalten wie passen. Nur sichtbare Reihen werden gezeichnet
pub fn raster(ui: &mut Ui, n: usize, mut f: impl FnMut(&mut Ui, usize, Rect)) {
    if n == 0 { return } let (l, b) = (12.0, ui.available_width()); let sp = ((b + l) / (190.0 + l)).floor().max(1.0) as usize; let kb = (b - l * (sp - 1) as f32) / sp as f32; let kh = kb * 0.75 + 118.0; let zeilen = n.div_ceil(sp);
    let (r, _) = ui.allocate_exact_size(vec2(b, zeilen as f32 * (kh + l) - l), Sense::hover()); for i in 0..n { let k = Rect::from_min_size(r.min + vec2((i % sp) as f32 * (kb + l), (i / sp) as f32 * (kh + l)), vec2(kb, kh)); if ui.is_rect_visible(k) { f(ui, i, k) } }
}
