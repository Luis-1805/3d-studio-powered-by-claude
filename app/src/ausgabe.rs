//! Modell- und Druckansicht, Druckversion eines Modells, Speichern in anderen Formaten
use crate::{de, dialoge::{fuss, Fuss}, druck::punkt, liste, s, stil::{self, farben, hex, knopf, Knopf}, symbole as sy, testzugang, werkstatt::{block, feld, zeile}, Modus, Studio};
use eframe::egui::*;
use serde_json::{json, Value};

pub const FORMATE: [(&str, &str, &str); 5] = [("3mf", "3MF", "Mit Farben, für Slicer und Windows"), ("stl", "STL", "Einfaches Netz, liest fast jedes Programm"), ("step", "STEP", "Genaue Flächen für CAD-Programme"), ("obj", "OBJ", "Mit Farben, für 3D-Grafik"), ("glb", "GLB", "Mit Farben, für Blender, Webseiten und AR")];
const PALETTE: [&str; 8] = ["#D97757", "#3E8E7E", "#3F8FD6", "#E3B341", "#9A6FB0", "#C2473D", "#F2F0E8", "#2B2B2A"];
fn m(ui: &mut Ui, sym: &str, t: &str, h: &str) -> bool { let r = knopf(sym, t).still().links().breit(270.0).titel(h).zeig(ui).clicked(); if r { ui.close() } r }

impl Studio {
    // ---------- Modell oder Druck ----------
    /// Umschalter in der Kopfzeile. Die Modellansicht zeigt nichts, was mit Drucken zu tun hat
    pub fn ansicht_wahl(&mut self, ui: &mut Ui) {
        let alt = ui.spacing().item_spacing.x; let rl = ui.layout().prefer_right_to_left(); let p = &self.w.paar; let (vo, dv) = (s(p, "vorlage").to_owned(), s(p, "druckversion").to_owned()); let modell = s(p, "zweck") == "modell";
        let hm = if vo.is_empty() { "Modellansicht: ohne Druckplatte, Filamente und Druckprüfung".to_owned() } else { format!("Zum ursprünglichen Modell „{vo}“") }; let hd = if !dv.is_empty() { format!("Zur Druckversion „{dv}“") } else if modell && !self.ist_code() { "Druckversion dieses Modells erstellen".into() } else { "Druckansicht: mit Druckplatte, Filamenten und Druckprüfung".into() };
        let mut l = [("Modell", sy::QUADER, false, hm), ("Druck", sy::DRUCK, true, hd)]; if rl { l.reverse() } for (i, (t, sym, an, h)) in l.iter().enumerate() { ui.spacing_mut().item_spacing.x = if i == 0 { 2.0 } else { alt }; if knopf(*sym, t).an(self.druck == *an).titel(h).zeig(ui).clicked() { let an = *an; self.tu(move |st| st.zur_ansicht(an)) } } ui.spacing_mut().item_spacing.x = alt;
    }
    pub fn zur_ansicht(&mut self, druck: bool) {
        if druck == self.druck { return } let p = self.w.paar.clone();
        if druck && !s(&p, "druckversion").is_empty() { let i = s(&p, "druckversion").to_owned(); return self.oeffne(&i) } if druck && s(&p, "zweck") == "modell" && self.hat_doc() { return self.druckversion() }
        if !druck && !s(&p, "vorlage").is_empty() { let i = s(&p, "vorlage").to_owned(); return self.oeffne_dann(&i, |st| st.setze_ansicht(false)) } self.setze_ansicht(druck)
    }
    pub fn setze_ansicht(&mut self, druck: bool) { self.druck = druck; self.a.ueberhang = false; if self.modus == Modus::Werkstatt || self.modus == Modus::Ansicht { self.zeige_koerper() } }
    /// Kopie zum Drucken anlegen, auf Wunsch kleiner und von Claude druckbar gemacht
    pub fn druckversion(&mut self) {
        let r = self.a.rahmen(); if r.leer() { return self.melde("Es gibt noch keinen Körper.") } let g = r.mass(); let gr = [g.x, g.y, g.z].map(|x| x as f64); let lang = gr.iter().cloned().fold(0.0, f64::max); let bett: Vec<f64> = [256.0, 256.0, 256.0].iter().enumerate().map(|(i, v)| self.bib["bett"][i].as_f64().unwrap_or(*v)).collect(); let name = s(&self.doc, "name").to_owned();
        let passt = move |f: f64| { let (mut a, mut b) = ([gr[0] * f, gr[1] * f, gr[2] * f], [bett[0] - 4.0, bett[1] - 4.0, bett[2]]); a.sort_by(f64::total_cmp); b.sort_by(f64::total_cmp); a.iter().zip(b).all(|(a, b)| *a <= b) }; let mut ziel = de(if passt(1.0) { lang } else { let mut f = 1.0; while !passt(f) { f *= 0.95 } (lang * f).floor().max(1.0) }, 1); let mut claude = self.claude["angemeldet"] == true; let kann = claude;
        self.dialog("Druckversion erstellen", 640.0, move |st, ui| {
            let f = farben(ui.ctx()); let t = |ui: &mut Ui, t: String, c: Color32| { stil::text(ui, t, stil::normal(14.0), c); }; t(ui, format!("„{name}“ ist nicht zum Drucken gedacht und bleibt, wie es ist. Für den Druck legt das Studio eine eigene Kopie an."), f.tinte);
            feld(ui, "Längste Seite", |ui| { let r = ui.add(stil::eingabe(&mut ziel, "").char_limit(10).desired_width(90.0)); testzugang::merke(ui, "Längste Seite", r.rect); stil::text(ui, "mm", stil::normal(14.0), f.leise); stil::leise(ui, format!("bisher {} mm", de(lang, 1))); }); let x = ziel.trim().replace('.', "").replace(',', ".").parse::<f64>().ok().filter(|x| *x > 0.0).map(|x| x / lang);
            if let Some(x) = x { t(ui, format!("Die Druckversion wird {} mm groß.", gr.map(|g| de(g * x, 1)).join(" × ")), f.leise); if !passt(x) { t(ui, "Das ist größer als der Druckraum. Das Modell müsste dann geteilt werden.".into(), f.gelb) } }
            if kann { ui.checkbox(&mut claude, "Claude soll es gleich druckbar machen (Wände, Überhänge, Teilung)"); }
            match fuss(ui, Some(("Druckversion erstellen", false, x.is_none()))) { Fuss::Ja => { let x = x.unwrap(); let k: Vec<String> = st.a.koerper.iter().map(|k| k.id.clone()).collect(); let id = st.id.clone(); let mit = claude; let x = if (x - 1.0).abs() < 2e-3 { 1.0 } else { x };
                st.sichere_dann(move |st| st.api("druckversion", json!({"id": id, "faktor": x, "koerper": k, "neu": true}), move |st, r| { let i = s(&r, "id").to_owned(); st.oeffne_dann(&i, move |st| { st.setze_ansicht(true); if mit { st.chat_start("Dies ist die Druckversion eines Modells, das bisher nicht zum Drucken gedacht war. Mach es druckbar: Prüfe Wandstärken, Überhänge, schwebende und lose Teile, Drucklage und Größe, und ändere, was nötig ist. Das Aussehen soll dabei so gut wie möglich erhalten bleiben. Sag mir am Ende kurz, was du geändert hast.") } else { st.melde("Druckversion angelegt. Das Modell selbst ist unverändert.") } }) })); true } Fuss::Zu => true, _ => false }
        })
    }
    /// Modellansicht: Farben statt Filamente
    pub fn farben_block(&mut self, ui: &mut Ui) {
        let n = self.filamente().len(); if n == 0 { return } let doc = self.hat_doc(); let f = farben(ui.ctx());
        block(ui, |ui| { ui.horizontal(|ui| { stil::h2(ui, "Farben"); stil::rechts(ui, |ui| if stil::nur(sy::PLUS, "Farbe hinzufügen").klein().zeig(ui).clicked() { self.tu(|st| st.farbe_dazu(None)) }) }); ui.spacing_mut().item_spacing.y = 0.0;
            for i in 0..n { let mut c = hex(s(&self.filamente()[i], "farbe")); let alt = c; let k = self.a.koerper.iter().filter(|k| self.fil_nr(k) == i + 1).count(); zeile(ui, &format!("Farbe {}", i + 1), false, 32.0, |ui| { stil::leise(ui, match k { 0 => "unbenutzt".into(), 1 => "1 Körper".into(), k => format!("{k} Körper") }); ui.with_layout(Layout::left_to_right(Align::Center), |ui| { punkt(ui, i + 1, c, false); let r = color_picker::color_edit_button_srgba(ui, &mut c, color_picker::Alpha::Opaque); testzugang::merke(ui, &format!("Farbe {} ändern", i + 1), r.rect); stil::kurz(ui, &crate::druck::hexa(c), stil::normal(12.5), f.leise) }); });
                if c != alt { let h = json!(crate::druck::hexa(c)); if doc { self.doc["filamente"][i]["farbe"] = h } else if let Some(l) = &mut self.w.datei.fil { l[i]["farbe"] = h; self.w.datei.fil_neu = true } self.zeige_koerper() } } })
    }
    pub fn farbe_dazu(&mut self, id: Option<String>) {
        let da: Vec<String> = self.filamente().iter().map(|f| s(f, "farbe").to_uppercase()).collect(); let c = PALETTE.iter().find(|p| !da.contains(&p.to_string())).unwrap_or(&"#8A949E"); let mut v = self.filamente().first().cloned().unwrap_or(json!({"profil": "Bambu PETG Basic"})); v["farbe"] = json!(c);
        let n = if self.hat_doc() { let Some(l) = self.doc["filamente"].as_array_mut() else { return }; l.push(v); l.len() } else { let l = self.w.datei.fil.get_or_insert_default(); l.push(v); self.w.datei.fil_neu = true; l.len() }; if let Some(i) = id { self.setze_filament(&i, n) } self.zeige_koerper()
    }

    // ---------- Exportieren ----------
    /// Hauptknopf mit angesetztem Pfeil, der weitere Wege aufklappt
    pub fn mit_menue(&mut self, ui: &mut Ui, k: Knopf, inhalt: impl FnOnce(&mut Studio, &mut Ui)) -> bool {
        let alt = ui.spacing().item_spacing.x; let rl = ui.layout().prefer_right_to_left(); ui.spacing_mut().item_spacing.x = 1.0; let mut pf = knopf(sy::PFEIL, "").titel("Andere Exportwege").breit(28.0); pf.art = k.art; pf.hoch = k.hoch; let (mut j, mut p) = (false, None);
        for i in 0..2 { if i == 1 { ui.spacing_mut().item_spacing.x = alt } if (i == 0) == rl { p = Some(pf.zeig(ui)) } else { j = k.zeig(ui).clicked() } } Popup::menu(&p.unwrap()).show(|ui| inhalt(self, ui)); j
    }
    /// Alle Wege aus dem Studio heraus: für das offene Projekt oder eine Modelldatei
    pub fn export_menue(&mut self, ui: &mut Ui, pfad: Option<&str>) {
        ui.spacing_mut().item_spacing.y = 0.0; let typ = pfad.map(|p| p.rsplit('.').next().unwrap_or("").to_lowercase().replace("stp", "step"));
        if let Some(p) = pfad { if m(ui, sy::RAUS, "Öffnen mit …", "Windows fragt, mit welchem Programm") { self.api("oeffnen", json!({"pfad": p, "womit": "wahl"}), |_, _| {}) } if m(ui, sy::ORDNER, "Im Explorer zeigen", "") { self.explorer(p) } } else if self.druck && m(ui, sy::DRUCK, "Für Bambu Studio vorbereiten …", "Drucklage, Platten, Stützen und Druckzeit") { self.tu(|st| st.exportiere()) }
        ui.add_space(6.0); Frame::new().inner_margin(Margin::symmetric(11, 2)).show(ui, |ui| stil::leise(ui, "Speichern unter …"));
        for (k, n, h) in FORMATE { if k == "step" && typ.as_ref().is_some_and(|t| t != "step") { continue } if m(ui, sy::QUADER, &if typ.as_deref() == Some(k) { format!("{n} (Kopie dieser Datei)") } else { n.to_owned() }, h) { let p = pfad.map(str::to_owned); self.tu(move |st| st.speichere_als(k, p)) } }
        if (pfad.is_none() || self.datei["pfad"].as_str() == pfad) && m(ui, sy::BILD, "Bild dieser Ansicht (PNG)", "In 1920 × 1440 Punkten") { self.tu(|st| st.bild_speichern()) }
    }
    fn datei_name(&self, pfad: Option<&str>) -> String { let n = pfad.map(|p| { let n = p.rsplit('\\').next().unwrap_or(p); n.rsplit_once('.').map_or(n, |x| x.0).to_owned() }).unwrap_or_else(|| if self.hat_doc() { s(&self.doc, "name").to_owned() } else { s(&self.datei, "name").to_owned() }); n.chars().map(|c| if "<>:\"/\\|?*".contains(c) { '_' } else { c }).collect() }
    fn speichere_als(&mut self, art: &'static str, pfad: Option<String>) {
        if pfad.is_none() && self.a.koerper.is_empty() { return self.melde(if self.w.laeuft.is_some() { "Das Modell wird noch berechnet. Bitte gleich noch einmal." } else { "Es gibt noch keinen Körper." }) }
        self.waehle_ziel(&self.datei_name(pfad.as_deref()), art, move |st, z| { let q = match pfad { Some(p) => json!({"pfad": p, "art": art, "ziel": z}), None => { let k: Vec<Value> = st.a.koerper.iter().filter(|k| !st.w.aus.contains(&k.id)).map(|k| json!({"id": k.id, "farbe": crate::druck::hexa(k.farbe)})).collect(); json!({"id": st.id, "doc": st.doc, "koerper": k, "art": art, "ziel": z}) } };
            st.melde("Wird gespeichert …"); st.api("speichern_als", q, |st, r| { st.gespeichert(s(&r, "pfad")); for h in liste(&r, "hinweise") { st.fehler(format!("{}.", h.as_str().unwrap_or(""))) } }) })
    }
    fn gespeichert(&mut self, p: &str) { let (o, n) = p.rsplit_once('\\').unwrap_or(("", p)); self.melde(format!("„{n}“ gespeichert in {o}")) }
    fn bild_speichern(&mut self) { let Some(b) = self.gl.clone().and_then(|g| self.a.foto(&g, 1920, 1440)) else { return self.fehler("Das Bild ließ sich nicht erstellen.") }; self.waehle_ziel(&self.datei_name(None), "png", move |st, z| match std::fs::write(&z, &b) { Ok(_) => st.gespeichert(&z), Err(e) => st.fehler(format!("Das Bild ließ sich nicht speichern: {e}")) }) }
}
