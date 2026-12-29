//! Modell- und Druckansicht, Druckversion eines Modells, Speichern in anderen Formaten
use texte::{f, t};
use crate::{de, dialoge::{fuss, Fuss}, druck::punkt, liste, s, stil::{self, farben, hex, knopf, Knopf}, symbole as sy, testzugang, werkstatt::{block, feld, zeile}, Modus, Studio};
use eframe::egui::*;
use serde_json::{json, Value};

pub const FORMATE: [(&str, &str, &str); 5] = [("3mf", "3MF", "Mit Farben, für Slicer und Windows"), ("stl", "STL", "Einfaches Netz, liest fast jedes Programm"), ("step", "STEP", "Genaue Flächen für CAD-Programme"), ("obj", "OBJ", "Mit Farben, für 3D-Grafik"), ("glb", "GLB", "Mit Farben, für Blender, Webseiten und AR")];
const PALETTE: [&str; 8] = ["#D97757", "#3E8E7E", "#3F8FD6", "#E3B341", "#9A6FB0", "#C2473D", "#F2F0E8", "#2B2B2A"];
fn m(ui: &mut Ui, sym: &str, t: &str, h: &str, an: bool) -> bool { let r = knopf(sym, t).still().an(an).links().breit(270.0).titel(h).zeig(ui).clicked(); if r { ui.close() } r }

impl Studio {
    // ---------- Modell oder Druck ----------
    /// Umschalter in der Kopfzeile. Die Modellansicht zeigt nichts, was mit Drucken zu tun hat
    pub fn ansicht_wahl(&mut self, ui: &mut Ui) {
        let alt = ui.spacing().item_spacing.x; let rl = ui.layout().prefer_right_to_left(); let p = &self.w.paar; let (vo, dv) = (s(p, "vorlage").to_owned(), s(p, "druckversion").to_owned()); let modell = s(p, "zweck") == "modell";
        let hm = if vo.is_empty() { t!("Modellansicht: ohne Druckplatte, Filamente und Druckprüfung").to_owned() } else { f!("Zum ursprünglichen Modell „{vo}“") }; let hd = if !dv.is_empty() { f!("Zur Druckversion „{dv}“") } else if modell && !self.ist_code() { t!("Druckversion dieses Modells erstellen").into() } else { t!("Druckansicht: mit Druckplatte, Filamenten und Druckprüfung").into() };
        let mut l = [(t!("Modell"), sy::QUADER, false, hm), (t!("Druck"), sy::DRUCK, true, hd)]; if rl { l.reverse() } for (i, (t, sym, an, h)) in l.iter().enumerate() { ui.spacing_mut().item_spacing.x = if i == 0 { 2.0 } else { alt }; if knopf(*sym, t).an(self.druck == *an).titel(h).zeig(ui).clicked() { let an = *an; self.tu(move |st| st.zur_ansicht(an)) } } ui.spacing_mut().item_spacing.x = alt;
    }
    pub fn zur_ansicht(&mut self, druck: bool) {
        if druck == self.druck { return } let p = self.w.paar.clone();
        if druck && !s(&p, "druckversion").is_empty() { let i = s(&p, "druckversion").to_owned(); return self.oeffne(&i) } if druck && s(&p, "zweck") == "modell" && self.hat_doc() && !self.ist_code() { return self.druckversion() }
        if !druck && !s(&p, "vorlage").is_empty() { let i = s(&p, "vorlage").to_owned(); return self.oeffne_dann(&i, |st| st.setze_ansicht(false)) } self.setze_ansicht(druck)
    }
    pub fn setze_ansicht(&mut self, druck: bool) { self.druck = druck; self.a.ueberhang = false; if self.modus == Modus::Werkstatt || self.modus == Modus::Ansicht { self.zeige_koerper() } }
    /// Kopie zum Drucken anlegen, auf Wunsch kleiner und von Claude druckbar gemacht
    pub fn druckversion(&mut self) {
        let r = self.a.rahmen(); if r.leer() { return self.melde(t!("Es gibt noch keinen Körper.")) } let g = r.mass(); let gr = [g.x, g.y, g.z].map(|x| x as f64); let lang = gr.iter().cloned().fold(0.0, f64::max); let bett: Vec<f64> = [256.0, 256.0, 256.0].iter().enumerate().map(|(i, v)| self.bib["bett"][i].as_f64().unwrap_or(*v)).collect(); let name = s(&self.doc, "name").to_owned();
        let passt = move |f: f64| { let (mut a, mut b) = ([gr[0] * f, gr[1] * f, gr[2] * f], [bett[0] - 4.0, bett[1] - 4.0, bett[2]]); a.sort_by(f64::total_cmp); b.sort_by(f64::total_cmp); a.iter().zip(b).all(|(a, b)| *a <= b) }; let mut ziel = de(if passt(1.0) { lang } else { let mut f = 1.0; while !passt(f) { f *= 0.95 } (lang * f).floor().max(1.0) }, 1); let mut claude = self.claude["angemeldet"] == true; let kann = claude;
        self.dialog(t!("Druckversion erstellen"), 640.0, move |st, ui| {
            let f = farben(ui.ctx()); let t = |ui: &mut Ui, t: String, c: Color32| { stil::text(ui, t, stil::normal(14.0), c); }; t(ui, f!("„{name}“ ist nicht zum Drucken gedacht und bleibt, wie es ist. Für den Druck legt das Studio eine eigene Kopie an."), f.tinte);
            feld(ui, t!("Längste Seite"), |ui| { let r = ui.add(stil::eingabe(&mut ziel, "").char_limit(10).desired_width(90.0)); testzugang::merke(ui, t!("Längste Seite"), r.rect); stil::text(ui, "mm", stil::normal(14.0), f.leise); stil::leise(ui, f!("bisher {} mm", de(lang, 1))); }); let x = crate::zahl_aus(&ziel).filter(|x| *x > 0.0).map(|x| x / lang);
            if let Some(x) = x { t(ui, f!("Die Druckversion wird {} mm groß.", gr.map(|g| de(g * x, 1)).join(" × ")), f.leise); if !passt(x) { t(ui, t!("Das ist größer als der Druckraum. Das Modell müsste dann geteilt werden.").into(), f.gelb) } }
            if kann { ui.checkbox(&mut claude, t!("Claude soll es gleich druckbar machen (Wände, Überhänge, Teilung)")); }
            match fuss(ui, Some((t!("Druckversion erstellen"), false, x.is_none()))) { Fuss::Ja => { let x = x.unwrap(); let k: Vec<String> = st.a.koerper.iter().map(|k| k.id.clone()).collect(); let id = st.id.clone(); let mit = claude; let x = if (x - 1.0).abs() < 2e-3 { 1.0 } else { x };
                st.sichere_dann(move |st| st.api("druckversion", json!({"id": id, "faktor": x, "koerper": k, "neu": true}), move |st, r| { let i = s(&r, "id").to_owned(); st.oeffne_dann(&i, move |st| { st.setze_ansicht(true); if mit { st.chat_start(t!("Dies ist die Druckversion eines Modells, das bisher nicht zum Drucken gedacht war. Mach es druckbar: Prüfe Wandstärken, Überhänge, schwebende und lose Teile, Drucklage und Größe, und ändere, was nötig ist. Das Aussehen soll dabei so gut wie möglich erhalten bleiben. Sag mir am Ende kurz, was du geändert hast.")) } else { st.melde(t!("Druckversion angelegt. Das Modell selbst ist unverändert.")) } }) })); true } Fuss::Zu => true, _ => false }
        })
    }
    /// Modellansicht: Farben statt Filamente
    pub fn farben_block(&mut self, ui: &mut Ui) {
        let n = self.filamente().len(); if n == 0 { return } let doc = self.hat_doc(); let f = farben(ui.ctx());
        block(ui, |ui| { ui.horizontal(|ui| { stil::h2(ui, t!("Farben")); stil::rechts(ui, |ui| if stil::nur(sy::PLUS, t!("Farbe hinzufügen")).klein().zeig(ui).clicked() { self.tu(|st| st.farbe_dazu(None)) }) }); ui.spacing_mut().item_spacing.y = 0.0;
            for i in 0..n { let mut c = hex(s(&self.filamente()[i], "farbe")); let alt = c; let k = self.a.koerper.iter().filter(|k| self.fil_nr(k) == i + 1).count(); zeile(ui, &f!("Farbe {}", i + 1), false, 32.0, |ui| { stil::leise(ui, match k { 0 => t!("unbenutzt").into(), 1 => t!("1 Körper").into(), k => f!("{k} Körper") }); ui.with_layout(Layout::left_to_right(Align::Center), |ui| { punkt(ui, i + 1, c, false); let r = color_picker::color_edit_button_srgba(ui, &mut c, color_picker::Alpha::Opaque); testzugang::merke(ui, &f!("Farbe {} ändern", i + 1), r.rect); stil::kurz(ui, &crate::druck::hexa(c), stil::normal(12.5), f.leise) }); });
                if c != alt { let h = json!(crate::druck::hexa(c)); if doc { self.doc["filamente"][i]["farbe"] = h } else if let Some(l) = &mut self.w.datei.fil { l[i]["farbe"] = h; self.w.datei.fil_neu = true } self.zeige_koerper() } } })
    }
    pub fn farbe_dazu(&mut self, id: Option<String>) {
        let da: Vec<String> = self.filamente().iter().map(|f| s(f, "farbe").to_uppercase()).collect(); let c = PALETTE.iter().find(|p| !da.contains(&p.to_string())).unwrap_or(&"#8A949E"); let mut v = self.filamente().first().cloned().unwrap_or(json!({"profil": "Bambu PETG Basic"})); v["farbe"] = json!(c);
        let n = if self.hat_doc() { let Some(l) = self.doc["filamente"].as_array_mut() else { return }; l.push(v); l.len() } else { let l = self.w.datei.fil.get_or_insert_default(); l.push(v); self.w.datei.fil_neu = true; l.len() }; if let Some(i) = id { self.setze_filament(&i, n) } self.zeige_koerper()
    }

    // ---------- Exportieren ----------
    /// Womit dieses Projekt oder diese Datei das Studio verlassen kann: Kennung, Symbol, Knopf, Zeile im Menü, Erklärung
    fn export_wege(&self, pfad: Option<&str>) -> Vec<(&'static str, &'static str, String, String, &'static str)> {
        let mut l = vec![]; let typ = pfad.map(|p| p.rsplit('.').next().unwrap_or("").to_lowercase().replace("stp", "step"));
        if self.druck { l.push(if pfad.is_some() { ("bambu", sy::DRUCK, t!("In Bambu Studio öffnen").to_owned(), t!("In Bambu Studio öffnen").to_owned(), "") } else { ("bambu", sy::DRUCK, t!("Exportieren und drucken").to_owned(), t!("Für Bambu Studio vorbereiten …").to_owned(), t!("Drucklage, Platten, Stützen und Druckzeit")) }) }
        if pfad.is_some() { l.push(("wahl", sy::RAUS, t!("Öffnen mit …").into(), t!("Öffnen mit …").into(), t!("Windows fragt, mit welchem Programm"))); l.push(("explorer", sy::ORDNER, t!("Im Explorer zeigen").into(), t!("Im Explorer zeigen").into(), "")) }
        for (k, n, h) in FORMATE { if k == "step" && typ.as_ref().is_some_and(|t| t != "step") { continue } l.push((k, sy::QUADER, f!("Als {n} speichern"), if typ.as_deref() == Some(k) { f!("{n} (Kopie dieser Datei)") } else { n.to_owned() }, crate::worte::wort(h))) }
        if pfad.is_none() || self.datei["pfad"].as_str() == pfad { l.push(("png", sy::BILD, t!("Als Bild speichern").into(), t!("Bild dieser Ansicht (PNG)").into(), t!("In 1920 × 1440 Punkten"))) } l
    }
    /// Einen Weg gehen und ihn als Hauptknopf merken, getrennt für Projekte, Dateien und die Modellansicht
    fn export_tu(&mut self, weg: &'static str, pfad: Option<String>, ort: &'static str) {
        if self.bib["export_weg"][ort] != weg { if !self.bib["export_weg"].is_object() { self.bib["export_weg"] = json!({}) } self.bib["export_weg"][ort] = json!(weg); let w = self.bib["export_weg"].clone(); self.api("einstellungen", json!({"export_weg": w}), |_, _| {}) }
        match (weg, pfad) { ("bambu", Some(p)) => self.bambu(&p), ("bambu", None) => self.exportiere(), ("wahl", Some(p)) => self.api("oeffnen", json!({"pfad": p, "womit": "wahl"}), |_, _| {}), ("explorer", Some(p)) => self.explorer(&p), ("png", _) => self.bild_speichern(), (k, p) => self.speichere_als(k, p) }
    }
    /// Geteilter Knopf: links der zuletzt gewählte Weg, rechts der Pfeil zu allen anderen
    pub fn export_knopf(&mut self, ui: &mut Ui, pfad: Option<&str>, haupt: bool) {
        let ort = match (self.druck, pfad.is_some()) { (true, false) => "projekt", (true, true) => "datei", (false, false) => "modell", (false, true) => "modelldatei" }; let wege = self.export_wege(pfad);
        let jetzt = wege.iter().find(|w| self.bib["export_weg"][ort] == w.0).or(wege.first().filter(|_| self.druck)).cloned(); let art = |k: Knopf<'static>| if haupt { k.haupt() } else { k }; let f = farben(ui.ctx()); let mut tat = None;
        let menue = |ui: &mut Ui, tat: &mut Option<&'static str>| { ui.spacing_mut().item_spacing.y = 0.0; let mut kopf = true; for (k, sym, _, t, h) in &wege { if kopf && FORMATE.iter().any(|x| x.0 == *k) { kopf = false; ui.add_space(6.0); Frame::new().inner_margin(Margin::symmetric(11, 2)).show(ui, |ui| stil::leise(ui, t!("Speichern unter …"))); } if m(ui, sym, t, h, jetzt.as_ref().is_some_and(|j| j.0 == *k)) { *tat = Some(*k) } } };
        if let Some((k, sym, t, _, h)) = &jetzt {
            // Grund und Rand für beide Hälften zusammen, dazwischen ein feiner Strich
            let grund = ui.painter().add(Shape::Noop); let alt = ui.spacing().item_spacing.x; ui.spacing_mut().item_spacing.x = 0.0; let mut links = knopf(*sym, t).titel(h).teil(false); let mut rechts = knopf(sy::PFEIL, "").titel(t!("Andere Exportwege")).breit(30.0).teil(true); if haupt { links = links.haupt(); rechts = rechts.haupt() } if ui.layout().main_wrap() && ui.available_size_before_wrap().x < links.misst(ui) + 31.0 { ui.end_row() }
            let (l, r) = if ui.layout().prefer_right_to_left() { let r = rechts.zeig(ui); ui.spacing_mut().item_spacing.x = alt; (links.zeig(ui), r) } else { let l = links.zeig(ui); ui.spacing_mut().item_spacing.x = alt; (l, rechts.zeig(ui)) }; let ganz = l.rect.union(r.rect);
            ui.painter().set(grund, epaint::RectShape::new(ganz.shrink(0.5), 8.0, if haupt { f.akzent } else { f.feld }, Stroke::new(1.0, if haupt { f.akzent } else if l.hovered() || r.hovered() { f.leise } else { f.linie }), StrokeKind::Middle)); ui.painter().vline(r.rect.left(), ganz.shrink2(vec2(0.0, 8.0)).y_range(), Stroke::new(1.0, if haupt { f.auf.gamma_multiply(0.4) } else { f.linie }));
            if l.clicked() { tat = Some(*k) } Popup::menu(&r).anchor(ganz).align(RectAlign::BOTTOM_END).show(|ui| menue(ui, &mut tat));
        } else { let k = art(knopf(sy::PFEIL, t!("Exportieren")).dahinter()).zeig(ui); Popup::menu(&k).align(RectAlign::BOTTOM_END).show(|ui| menue(ui, &mut tat)); }
        if let Some(k) = tat { let p = pfad.map(str::to_owned); self.tu(move |st| st.export_tu(k, p, ort)) }
    }
    fn datei_name(&self, pfad: Option<&str>) -> String { let n = pfad.map(|p| { let n = p.rsplit('\\').next().unwrap_or(p); n.rsplit_once('.').map_or(n, |x| x.0).to_owned() }).unwrap_or_else(|| if self.hat_doc() { s(&self.doc, "name").to_owned() } else { s(&self.datei, "name").to_owned() }); n.chars().map(|c| if "<>:\"/\\|?*".contains(c) { '_' } else { c }).collect() }
    fn speichere_als(&mut self, art: &'static str, pfad: Option<String>) {
        if pfad.is_none() && self.a.koerper.is_empty() { return self.melde(if self.w.laeuft.is_some() { t!("Das Modell wird noch berechnet. Bitte gleich noch einmal.") } else { t!("Es gibt noch keinen Körper.") }) }
        self.waehle_ziel(&self.datei_name(pfad.as_deref()), art, move |st, z| { let q = match pfad { Some(p) => json!({"pfad": p, "art": art, "ziel": z}), None => { let k: Vec<Value> = st.a.koerper.iter().filter(|k| !st.w.aus.contains(&k.id)).map(|k| json!({"id": k.id, "farbe": crate::druck::hexa(k.farbe)})).collect(); json!({"id": st.id, "doc": st.doc, "koerper": k, "art": art, "ziel": z}) } };
            st.melde(t!("Wird gespeichert …")); st.api("speichern_als", q, |st, r| { st.gespeichert(s(&r, "pfad")); for h in liste(&r, "hinweise") { st.fehler(format!("{}.", h.as_str().unwrap_or(""))) } }) })
    }
    fn gespeichert(&mut self, p: &str) { let (o, n) = p.rsplit_once('\\').unwrap_or(("", p)); self.melde(f!("„{n}“ gespeichert in {o}")) }
    fn bild_speichern(&mut self) { let Some(b) = self.gl.clone().and_then(|g| self.a.foto(&g, 1920, 1440)) else { return self.fehler(t!("Das Bild ließ sich nicht erstellen.")) }; self.waehle_ziel(&self.datei_name(None), "png", move |st, z| match std::fs::write(&z, &b) { Ok(_) => st.gespeichert(&z), Err(e) => st.fehler(f!("Das Bild ließ sich nicht speichern: {e}")) }) }
}
