#![cfg_attr(not(test), windows_subsystem = "windows")]
//! 3D Studio als Desktop-App. Oberfläche und 3D-Ansicht sind Rust, gerechnet wird im Python-Dienst (dienst.py) mit build123d.
#![allow(dead_code)]
mod akte; mod ansicht; mod aufsatz; mod ausgabe; mod bibliothek; mod bilder; mod chat; mod dialoge; mod dienst; mod druck; mod filament; mod formel; mod greifer; mod markt; mod messen; mod netz; mod schritte; mod skizze; mod sprache; mod stil; mod symbole; mod testzugang; mod update; mod vorschau; mod werkstatt; mod worte; mod zeichner; mod zwischen;
use ansicht::Ansicht;
use dialoge::{Dialog, Meldung};
use eframe::egui::{self, *};
use serde_json::{json, Value};
use std::{collections::{HashMap, HashSet}, rc::Rc, sync::mpsc::Receiver, time::{Duration, Instant}};
use sprache::en;
use stil::{farben, knopf, nur};
use texte::{f, t};
use symbole as sy;

#[derive(Clone, Copy, PartialEq, Debug)] pub enum Modus { Bibliothek, Werkstatt, Ansicht, Markt }
type Dateiwahl = (Receiver<Vec<String>>, Box<dyn FnOnce(&mut Studio, Vec<String>)>);
pub struct Studio {
    pub ctx: Context, pub d: dienst::Dienst, pub bilder: bilder::Bilder, pub a: Ansicht, pub modus: Modus, pub dialoge: Vec<Dialog>, pub meldungen: Vec<Meldung>, test: Option<testzugang::Testzugang>, pub test_an: Option<u16>,
    pub bib: Value, pub filter: String, pub suche: String, pub kopien: bool, pub wahl: Option<HashSet<String>>, pub neu_text: String, pub vorlagen: Vec<Value>, pub vorschau: HashMap<String, Option<String>>, pub malen: Vec<String>, pub malt: bool,
    pub id: Option<String>, pub datei: Value, pub claude: Value, pub laedt: Option<String>, schliesst: bool, schliesst_dann: bool, ohne_ui: bool, verlangt: bool, pub gl: Option<std::sync::Arc<eframe::glow::Context>>,
    pub doc: Value, /** Stand am Anfang des Bildes, daran erkennt das Studio Änderungen */ pub basis: Value, pub w: werkstatt::Werk, pub skizze: Option<skizze::Skizze>, pub chat: chat::Chat, pub gross: Option<chat::Gross>, pub bchat: bool, pub taten: Vec<werkstatt::Tat>, pub nach_sichern: Vec<werkstatt::Tat>, spaeter: Vec<(Instant, werkstatt::Tat)>, pub gewaehlt: Option<Dateiwahl>, pub mehrzeilig: bool,
    pub kat: (String, Rc<Value>), pub drucker: Value, pub export_warte: Option<(String, String)>, /** Druckansicht, sonst Modellansicht */ pub druck: bool, pub neu_modell: bool, pub spulen: Value, pub akte_merk: Option<(String, String)>, pub name_merk: Option<(String, String)>, neu_starten: Option<bool>, daten: Option<String>, fenster: Option<[f32; 5]>, gestartet: Instant, pub markt: markt::Markt, pub upd: update::Upd,
}
/// Kurze Zugriffe auf JSON-Felder
pub fn s<'a>(v: &'a Value, k: &str) -> &'a str { v[k].as_str().unwrap_or("") }
pub fn z(v: &Value, k: &str) -> f64 { v[k].as_f64().unwrap_or(0.0) }
pub fn liste<'a>(v: &'a Value, k: &str) -> &'a [Value] { v[k].as_array().map_or(&[], |a| a.as_slice()) }

pub const NAME: &str = "3D Studio Powered by Claude";
const ORDNER: &str = "3D-Studio-PbC";
/// Fensterlage, Chromium-Profil: alles, was zum Programm gehört und nicht zu den Projekten
pub fn eigen() -> std::path::PathBuf { let p = std::path::PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap_or_default()).join(ORDNER); let _ = std::fs::create_dir_all(&p); p }
#[link(name = "user32")] extern "system" { fn FindWindowW(k: *const u16, t: *const u16) -> isize; fn SetForegroundWindow(h: isize) -> i32; fn ShowWindow(h: isize, n: i32) -> i32; fn IsIconic(h: isize) -> i32; }
#[link(name = "kernel32")] extern "system" { fn CreateMutexW(a: *const u8, b: i32, n: *const u16) -> isize; fn GetLastError() -> u32; }
/// Nur ein Fenster je Projektordner: ein zweiter Start holt das offene nach vorn
fn schon_offen(titel: &str, daten: &str) -> bool {
    let w = |t: &str| t.encode_utf16().chain([0]).collect::<Vec<u16>>(); let k: String = daten.to_lowercase().chars().map(|c| if c.is_alphanumeric() { c } else { '_' }).collect();
    unsafe { for i in 0..40 { let h = CreateMutexW(std::ptr::null(), 0, w(&format!("{ORDNER}_{k}")).as_ptr()); if GetLastError() != 183 { return false } let _ = h; #[link(name = "kernel32")] extern "system" { fn CloseHandle(h: isize) -> i32; } CloseHandle(h); let f = FindWindowW(std::ptr::null(), w(titel).as_ptr()); if f != 0 && i > 3 { if IsIconic(f) != 0 { ShowWindow(f, 9); } SetForegroundWindow(f); return true } std::thread::sleep(Duration::from_millis(250)) } } true
}
const KENN: &str = "3DStudioPoweredByClaude";
/// Läuft gerade der Installer, startet er das Studio gleich selbst: Mutex und Ereignis stehen in installer/src/main.rs
fn wird_aktualisiert() -> bool {
    #[link(name = "kernel32")] extern "system" { fn OpenMutexW(z: u32, b: i32, n: *const u16) -> isize; fn OpenEventW(z: u32, b: i32, n: *const u16) -> isize; fn SetEvent(h: isize) -> i32; }
    let w = |t: &str| format!("{KENN}-{t}").encode_utf16().chain([0]).collect::<Vec<u16>>(); unsafe { if OpenMutexW(0x100000, 0, w("Setup").as_ptr()) == 0 { return false } let e = OpenEventW(2, 0, w("Start").as_ptr()); if e != 0 { SetEvent(e); } }
    rfd::MessageDialog::new().set_title(NAME).set_description(t!("Das Studio wird gerade aktualisiert und öffnet sich gleich von selbst.")).show(); true
}
fn fenster_datei(test: bool) -> std::path::PathBuf { eigen().join(if test { "fenster-test.txt" } else { "fenster.txt" }) }
fn main() -> eframe::Result {
    sprache::lade(&eigen());
    // Stürzt die App ab, steht der Grund in absturz.txt neben den Fensterdaten
    let alt = std::panic::take_hook(); std::panic::set_hook(Box::new(move |i| { let _ = std::fs::write(eigen().join("absturz.txt"), format!("{} Version {}\n{i}\n{}", chrono::Local::now().format("%d.%m.%Y %H:%M:%S"), update::VERSION, if cfg!(debug_assertions) { std::backtrace::Backtrace::force_capture().to_string() } else { String::new() })); alt(i) }));
    let arg: Vec<String> = std::env::args().collect(); let wert = |n: &str| arg.iter().position(|a| a == n).and_then(|i| arg.get(i + 1)).filter(|w| !w.starts_with("--")).cloned();
    let test = arg.iter().any(|a| a == "--testzugang").then(|| wert("--testzugang").and_then(|p| p.parse().ok()).unwrap_or(9387)); let daten = wert("--daten").or_else(|| std::env::var("STUDIO_DATEN").ok()); // die Variable überlebt den Neustart nach einem Update
    let titel = if test.is_some() { f!("{NAME} (Testzugang offen)") } else { NAME.to_owned() }; if test.is_none() && wird_aktualisiert() { return Ok(()) } if schon_offen(&titel, daten.as_deref().unwrap_or("")) { return Ok(()) }
    let icon = image::load_from_memory(include_bytes!("../symbol.png")).map(|i| i.to_rgba8()).ok().map(|i| egui::IconData { width: i.width(), height: i.height(), rgba: i.into_raw() });
    let mut fenster = ViewportBuilder::default().with_title(titel.clone()).with_inner_size([1500.0, 950.0]).with_min_inner_size([820.0, 560.0]); if let Some(i) = icon { fenster = fenster.with_icon(i) }
    // Letzte Größe und Lage; passt sie nicht mehr auf einen Bildschirm, schiebt Windows das Fenster zurück ins Bild
    let lage: Option<Vec<f32>> = std::fs::read_to_string(fenster_datei(test.is_some())).ok().map(|t| t.split_whitespace().filter_map(|x| x.parse().ok()).collect::<Vec<f32>>()).filter(|l| l.len() == 5 && l[2] >= 400.0 && l[3] >= 300.0 && l[2] < 9000.0);
    if let Some(l) = &lage { fenster = fenster.with_position([l[0], l[1]]).with_inner_size([l[2], l[3]]).with_maximized(l[4] != 0.0).with_clamp_size_to_monitor_size(true) }
    // Für Tests: außerhalb des Bildschirms, ohne Fokus und ohne Eintrag in der Taskleiste
    let abseits = std::env::var_os("STUDIO_ABSEITS").is_some(); if abseits { fenster = fenster.with_position([-20000.0, 0.0]).with_maximized(false).with_clamp_size_to_monitor_size(false).with_active(false).with_taskbar(false) }
    let opt = eframe::NativeOptions { viewport: fenster, depth_buffer: 24, multisampling: 4, centered: lage.is_none() && !abseits, event_loop_builder: Some(Box::new(|b| { use winit::platform::windows::EventLoopBuilderExtWindows; b.with_msg_hook(zwischen::mithoeren); })), ..Default::default() };
    let r = eframe::run_native(NAME, opt, Box::new(move |cc| Ok(Box::new(Studio::neu(cc, daten.as_deref(), test)?))));
    if let Err(e) = &r { rfd::MessageDialog::new().set_level(rfd::MessageLevel::Error).set_title(NAME).set_description(f!("Das Studio konnte nicht starten.\n\n{e}")).show(); } r
}
impl Studio {
    fn neu(cc: &eframe::CreationContext, daten: Option<&str>, test: Option<u16>) -> Result<Self, String> {
        stil::richte_ein(&cc.egui_ctx); match std::env::args().skip_while(|a| a != "--thema").nth(1).as_deref() { Some("hell") => cc.egui_ctx.set_theme(Theme::Light), Some("dunkel") => cc.egui_ctx.set_theme(Theme::Dark), _ => {} } let ctx = cc.egui_ctx.clone(); let vorlagen = std::fs::read_to_string(dienst::heim().join("daten").join("vorlagen.json")).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default();
        let mut st = Self { d: dienst::Dienst::starte(ctx.clone(), daten)?, bilder: bilder::Bilder::neu(ctx.clone()), a: Ansicht::default(), modus: Modus::Bibliothek, dialoge: vec![], meldungen: vec![], test: test.and_then(|p| testzugang::Testzugang::neu(ctx.clone(), p)), test_an: test, bib: Value::Null, filter: "alle".into(), suche: String::new(), kopien: false, wahl: None, neu_text: String::new(), vorlagen, vorschau: HashMap::new(), malen: vec![], malt: false, id: None, datei: Value::Null, claude: json!({"da": true, "angemeldet": true}), laedt: None, schliesst: false, schliesst_dann: false, ohne_ui: false, verlangt: false, gl: cc.gl.clone(), doc: Value::Null, basis: Value::Null, w: Default::default(), skizze: None, chat: Default::default(), gross: None, bchat: false, taten: vec![], nach_sichern: vec![], spaeter: vec![], gewaehlt: None, mehrzeilig: false, kat: ("\0".into(), Rc::new(Value::Null)), drucker: Value::Null, export_warte: None, druck: true, neu_modell: false, spulen: Value::Null, akte_merk: None, name_merk: None, neu_starten: None, daten: daten.map(str::to_owned), fenster: None, gestartet: Instant::now(), upd: Default::default(), markt: markt::Markt { test: test.is_some(), probe: std::env::args().skip_while(|a| a != "--marktseite").nth(1).filter(|u| u.starts_with("http://127.0.0.1:")), ..Default::default() },
            ctx };
        st.lade_bibliothek(); st.d.ruf("claude_status", json!({}), |s, r| if let Ok(r) = r { s.claude = r }); Ok(st)
    }
    /// Anfrage, deren Fehler als Meldung erscheint
    pub fn api(&mut self, was: &str, q: Value, f: impl FnOnce(&mut Studio, Value) + 'static) { self.d.ruf(was, q, move |s, r| match r { Ok(v) => f(s, v), Err(e) => s.fehler(e) }) }
    pub fn lade_bibliothek(&mut self) { self.api("bibliothek", json!({}), |s, b| s.bib = b) }
    /// Projekt oder Datei zumachen, ohne zu sichern (das macht der Aufrufer vorher)
    pub fn schliesse_projekt(&mut self) { let lauf = self.w.lauf + 1; self.w = werkstatt::Werk { lauf, ..Default::default() }; self.id = None; self.druck = true; self.doc = Value::Null; self.datei = Value::Null; self.laedt = None; self.wahl = None; self.a.greifer = None; self.a.miss(None); self.a.setze(vec![]); self.chat_wechsel() }
    pub fn zur_bibliothek(&mut self) {
        self.modus = Modus::Bibliothek; self.lade_bibliothek()
    }
    pub fn bibliothek(&mut self) { self.verwerfen(|st| st.sichere_dann(|st| { st.schliesse_projekt(); st.zur_bibliothek() })) }
    /// Modell einer Datei als neues, bearbeitbares Projekt
    pub fn bearbeite(&mut self, d: Value) { self.verwerfen(move |st| { let (n, p) = (s(&d, "name").to_owned(), d["pfad"].clone()); st.melde(t!("Projekt wird angelegt …")); st.api("neu", json!({"name": n}), move |st, r| { let id = s(&r, "id").to_owned(); st.api("import", json!({"id": id, "pfad": p}), move |st, i| st.oeffne_dann(&id, move |st| st.import_schritte(i))) }) }) }
    pub fn nachher(&mut self, ms: u64, f: impl FnOnce(&mut Studio) + 'static) { self.spaeter.push((Instant::now() + Duration::from_millis(ms), Box::new(f))); self.ctx.request_repaint_after(Duration::from_millis(ms + 5)) }
    pub fn ereignis(&mut self, e: &Value) {
        let da = s(e, "id") == self.chat_id(); let bib = self.modus == Modus::Bibliothek;
        match s(e, "art") {
            "druck" => self.druck_gemeldet(), "chat" if da => self.chat_hole(), "akte" if da && self.id.is_some() => self.lade_akte(), "projekt" if da && self.ist_code() => { if self.hat_auf() { self.auf_neu() } else { self.code_neu() } self.vor_neu() } "projekt" if da && self.hat_doc() => self.neuer_stand(false),
            "update" => self.upd_ereignis(e),
            "vorschau" if da && self.id.is_some() => self.vor_ereignis(s(e, "vorschau")),
            "zeigen" if da && self.ist_code() => { self.w.vor.an = false; let p = s(e, "pfad").to_owned(); self.lade_dateien(move |st| if let Some(d) = liste(&st.w.code, "dateien").iter().find(|d| s(d, "pfad") == p).cloned() { st.zeige_datei(d) }) }
            "ablage" | "projekt" | "akte" if bib => self.lade_bibliothek(),
            "download" => { if let Some(f) = e["fehler"].as_str() { self.fehler(f.to_owned()) } else { self.melde(f!("„{}“ heruntergeladen und als Projekt angelegt.", s(e, "projekt"))); if bib { self.lade_bibliothek() } } } _ => {}
        }
    }
    fn marke(&self, ui: &mut Ui) { let f = farben(ui.ctx()); ui.vertical(|ui| { ui.spacing_mut().item_spacing.y = 0.0; ui.add(Label::new(RichText::new("3D Studio").font(stil::serifen(20.0)).color(f.tinte)).extend()); ui.add(Label::new(RichText::new(NAME.trim_start_matches("3D Studio ")).font(stil::normal(11.0)).color(f.leise)).extend()); }); }
    fn kopf(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx());
        Panel::top("kopf").show_separator_line(false).frame(Frame::new().fill(f.flaeche).inner_margin(Margin::symmetric(12, 8))).show(ui, |ui| ui.horizontal(|ui| { ui.spacing_mut().item_spacing.x = 8.0; ui.set_min_height(34.0); match self.modus {
            Modus::Bibliothek | Modus::Markt => {
                let markt = self.modus == Modus::Markt; match self.markt.von.clone().filter(|_| markt) { Some((_, n, _)) => { let kurz: String = if n.chars().count() > 28 { n.chars().take(27).chain(['…']).collect() } else { n }; if knopf(sy::ZURUECK, &kurz).titel(t!("Zurück zum Projekt")).zeig(ui).clicked() { return self.markt_zurueck() } } None => self.marke(ui) } ui.add_space(6.0);
                if knopf(None, t!("Meine Modelle")).still().an(!markt).fett().zeig(ui).clicked() && markt { self.bibliothek() }
                if knopf(None, "MakerWorld").still().an(markt).fett().zeig(ui).clicked() { self.markt_auf(String::new()); self.markt.von = None }
                stil::rechts(ui, |ui| { if markt { if nur(sy::REGLER, t!("Einstellungen")).zeig(ui).clicked() { self.einstellungen() } 
                    self.markt_knoepfe(ui); return }
                    if knopf(sy::PLUS, t!("Neues Projekt")).haupt().zeig(ui).clicked() { self.neues_projekt(None) }
                    if knopf(sy::PRUEFEN, t!("Auswählen")).an(self.wahl.is_some()).zeig(ui).clicked() { self.wahl = if self.wahl.is_some() { None } else { Some(HashSet::new()) } }
                    if knopf(sy::SPULE, t!("Filamente")).titel(t!("Deine Filamentsammlung, abgeglichen mit Bambu Studio")).zeig(ui).clicked() { self.filament_sammlung() }
                    if nur(sy::REGLER, t!("Einstellungen")).zeig(ui).clicked() { self.einstellungen() } self.claude_knopf(ui); self.upd_knopf(ui);
                    let b = ui.available_width().min(340.0); let e = ui.add(stil::eingabe(&mut self.suche, t!("Modelle suchen")).desired_width(b)); testzugang::merke(ui, t!("Modelle suchen"), e.rect);
                });
            }
            Modus::Werkstatt => {
                if knopf(sy::ZURUECK, t!("Modelle")).zeig(ui).clicked() { self.bibliothek() } self.name_feld(ui); let mut k = nur(sy::RUECK, t!("Rückgängig (Strg+Z)")).aus(self.w.undo.is_empty()); if k.zeig(ui).clicked() { self.rueckgaengig(false) } k = nur(sy::VOR, t!("Wiederholen (Strg+Y)")).aus(self.w.redo.is_empty()); if k.zeig(ui).clicked() { self.rueckgaengig(true) } self.ansicht_wahl(ui); if ui.available_width() > 640.0 { stil::leise(ui, self.w.status.clone()); }
                stil::rechts(ui, |ui| { self.export_knopf(ui, None, true); if self.druck && knopf(sy::PRUEFEN, t!("Prüfen")).zeig(ui).clicked() { self.pruefe() } self.projekt_knopf(ui); self.version_knopf(ui); self.claude_knopf(ui); self.mw_knopf(ui) });
            }
            Modus::Ansicht => {
                let pfad = s(&self.datei, "pfad").to_owned();
                if self.w.zurueck.is_some() { if knopf(sy::ZURUECK, t!("Zurück zum Modell")).zeig(ui).clicked() { self.zurueck_zum_modell() } stil::rechts(ui, |ui| { self.export_knopf(ui, Some(&pfad), true); ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::kurz(ui, t!("Druckplatten"), stil::serifen(20.0), f.tinte)); }); return }
                if knopf(sy::ZURUECK, t!("Modelle")).zeig(ui).clicked() { self.bibliothek() } if self.ist_code() { self.name_feld(ui) } if !pfad.is_empty() { self.ansicht_wahl(ui) }
                stil::rechts(ui, |ui| { if self.ist_code() { if !pfad.is_empty() { self.export_knopf(ui, Some(&pfad), true) } self.auf_knopf(ui); self.projekt_knopf(ui); self.version_knopf(ui); self.claude_knopf(ui); self.mw_knopf(ui); ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::kurz(ui, s(&self.datei, "rel"), stil::normal(12.5), f.leise)); return }
                    if !pfad.is_empty() { if knopf(sy::STIFT, t!("Als Projekt bearbeiten")).haupt().zeig(ui).clicked() { let d = self.datei.clone(); self.bearbeite(d) } self.export_knopf(ui, Some(&pfad), false) } ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::kurz(ui, s(&self.datei, "name"), stil::serifen(20.0), f.tinte)); });
            }
        } }));
        let r = ui.available_rect_before_wrap(); ui.painter().hline(r.x_range(), r.top(), Stroke::new(1.0, f.linie));
    }
    pub fn bambu(&mut self, pfad: &str) { self.melde(t!("Bambu Studio wird geöffnet …")); self.api("oeffnen", json!({"pfad": pfad, "womit": "bambu"}), |st, r| { let h = &r["hinweis"]; if let Some(t) = h["text"].as_str() { st.melde(t) } else if let Some(t) = h["warnung"].as_str() { st.fehler(format!("{t}.")) } if h["text"].is_string() && st.ist_code() { st.lade_dateien(|_| {}) } }) }
    pub fn explorer(&mut self, pfad: &str) { self.api("oeffnen", json!({"pfad": pfad, "womit": "explorer"}), |_, _| {}) }
    /// Leiste unter der 3D-Ansicht
    fn ansichten(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx());
        Panel::bottom("ansichten").show_separator_line(false).frame(Frame::new().fill(f.flaeche).inner_margin(Margin::symmetric(8, 6)).stroke(Stroke::new(1.0, f.linie))).show(ui, |ui| ui.horizontal_wrapped(|ui| { ui.spacing_mut().item_spacing = vec2(4.0, 4.0);
            for (n, r) in [(t!("Schräg"), [1.0, -1.4, 0.9]), (t!("Vorne"), [0.0, -1.0, 1e-4]), (t!("Rechts"), [1.0, 0.0, 1e-4]), (t!("Oben"), [0.0, -1e-4, 1.0])] { if knopf(None, n).still().zeig(ui).clicked() { self.a.zeig_alles(Some(r)) } }
            if nur(sy::GANZ, t!("Alles zeigen (F)")).zeig(ui).clicked() { self.a.zeig_alles(None) } let r = self.a.rahmen();
            if knopf(sy::SCHNITT, t!("Schnitt")).an(self.a.schnitt.is_some()).zeig(ui).clicked() { self.a.schnitt = if self.a.schnitt.is_some() || r.leer() { None } else { Some((1, r.mitte().y)) } }
            if let Some((a, mut w)) = self.a.schnitt { let mut n = a; ComboBox::from_id_salt("achse").selected_text([t!("von rechts"), t!("von vorne"), t!("von oben")][a]).width(100.0).show_ui(ui, |ui| for (i, t) in [(1, t!("von vorne")), (0, t!("von rechts")), (2, t!("von oben"))] { ui.selectable_value(&mut n, i, t); }); if n != a { w = r.mitte()[n] } if !r.leer() { ui.spacing_mut().slider_width = 140.0; ui.add(Slider::new(&mut w, r.min[n]..=r.max[n]).show_value(false)); } self.a.schnitt = Some((n, w)) }
            let mi = self.a.messen.as_ref().map(|m| m.flaechen); if knopf(sy::MASS, t!("Messen")).an(mi.is_some()).zeig(ui).clicked() { self.a.miss(if mi.is_some() { None } else { Some(self.a.mess_art) }) }
            if let Some(fl) = mi { for (k, t) in [(false, t!("Punkt zu Punkt")), (true, t!("Fläche zu Fläche"))] { if knopf(None, t).an(fl == k).zeig(ui).clicked() { self.a.mess_art = k; self.a.miss(Some(k)) } } }
            if knopf(sy::AUGE, t!("Durchsichtig")).an(self.a.glas).zeig(ui).clicked() { self.a.glas = !self.a.glas }
            if self.druck && knopf("M3 19h13l5-4V6L16 9zM16 9v10", t!("Überhänge")).an(self.a.ueberhang).zeig(ui).clicked() { self.a.ueberhang = !self.a.ueberhang }
            if knopf(sy::QUADER, t!("Ohne Perspektive")).an(self.a.parallel).titel(t!("Gleich große Teile erscheinen gleich groß, egal wie weit sie weg sind. Gut zum Vergleichen und Ausrichten.")).zeig(ui).clicked() { self.a.parallel = !self.a.parallel }
            if !r.leer() && !self.a.mit_bett { let m = r.mass(); let g = ui.painter().layout_no_wrap(f!("{} × {} × {} mm", de(m.x as f64, 1), de(m.y as f64, 1), de(m.z as f64, 1)), stil::normal(12.5), f.leise); if ui.available_size_before_wrap().x < g.size().x + 8.0 { ui.end_row() } let (q, _) = ui.allocate_exact_size(vec2(ui.available_size_before_wrap().x, 32.0), Sense::hover()); ui.painter().galley(pos2(q.right() - g.size().x - 4.0, q.center().y - g.size().y / 2.0), g, f.leise); }
        }));
    }
}
impl Studio {
    /// Dateien, die der Nutzer ins Fenster gezogen hat
    fn abgelegt(&mut self, ctx: &Context) {
        let l: Vec<String> = ctx.input(|i| i.raw.dropped_files.iter().map(|f| f.path().to_string_lossy().into_owned()).collect()); if l.is_empty() || !self.dialoge.is_empty() || self.modus == Modus::Markt { return }
       
        let (b, m): (Vec<String>, Vec<String>) = l.into_iter().partition(|p| [".png", ".jpg", ".jpeg", ".webp"].iter().any(|e| p.to_lowercase().ends_with(e))); let (m, d): (Vec<String>, Vec<String>) = m.into_iter().partition(|p| [".stl", ".3mf", ".step", ".stp"].iter().any(|e| p.to_lowercase().ends_with(e))); let b = [b, d].concat(); if !b.is_empty() && self.id.is_some() { self.reiter(werkstatt::Reiter::Claude); self.chat_dazu(b) } if !m.is_empty() { self.verwerfen(move |st| st.import(m)) }
    }
    /// Einstellungen: Testzugang öffnen oder schließen, die App startet dafür neu
    pub fn test_block(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); let an = self.test_an; stil::h2(ui, t!("Testzugang für Claude")); stil::text(ui, an.map_or(t!("Geschlossen. Zum Testen kann Claude Code die App sehen und bedienen, wenn du ihn öffnest.").into(), |p| f!("Offen auf Port {p}, nur von diesem PC aus. Claude Code kann die App sehen und bedienen.")), stil::normal(14.0), f.tinte);
        if knopf(None, if an.is_some() { t!("Schließen") } else { t!("Öffnen") }).titel(t!("Testzugang umschalten")).zeig(ui).clicked() { if an.is_some() { self.neustart(false) } else { self.frage(t!("Testzugang öffnen?"), t!("Die App startet neu. Solange der Zugang offen ist, kann jedes Programm auf diesem PC das Studio fernsteuern. Im Fenstertitel steht dann „Testzugang offen“. Beim nächsten normalen Start ist er wieder zu."), t!("Öffnen"), false, |st| st.neustart(true)) } }
    }
    pub fn schliesse_fenster(&mut self) { self.schliesst = true; self.ctx.send_viewport_cmd(ViewportCommand::Close) }
    /// Zeit seit dem Start des Rechenteils
    pub fn seit(&self) -> Duration { self.gestartet.elapsed() }
    fn neustart(&mut self, test: bool) { self.verwerfen(move |st| st.sichere_dann(move |st| { st.neu_starten = Some(test); st.schliesst = true; st.ctx.send_viewport_cmd(ViewportCommand::Close) })) }
}
/// Fensterlage merken, solange es weder minimiert noch maximiert ist
fn ctx_lage(ctx: &Context, l: &mut Option<[f32; 5]>) { ctx.input(|i| { let v = i.viewport(); if v.minimized == Some(true) { return } let m = v.maximized == Some(true); if m { if let Some(l) = l { l[4] = 1.0 } else { *l = Some([80.0, 80.0, 1500.0, 950.0, 1.0]) } } else if let (Some(o), Some(r)) = (v.outer_rect, v.inner_rect) { if r.width() > 100.0 { *l = Some([o.min.x, o.min.y, r.width(), r.height(), 0.0]) } } }) }
/// Zahl in der Schreibweise der gewählten Sprache mit höchstens n Nachkommastellen
pub fn de(x: f64, n: usize) -> String {
    let t = format!("{:.n$}", x.abs()); let (g, r) = t.split_once('.').unwrap_or((&t, "")); let r = r.trim_end_matches('0'); let mut a = String::new(); for (i, c) in g.chars().enumerate() { if i > 0 && (g.len() - i) % 3 == 0 { a.push(if en() { ',' } else { '.' }) } a.push(c) }
    let null = a.chars().all(|c| c == '0') && r.is_empty(); format!("{}{a}{}{r}", if x < 0.0 && !null { "-" } else { "" }, if r.is_empty() { String::new() } else { sprache::komma().into() })
}
/// Eingetippte Zahl: Punkt und Komma gehen beide. Ein einzelnes Trennzeichen vor genau drei Ziffern gilt als Tausenderzeichen, wenn es das in der gewählten Sprache ist
pub fn zahl_aus(t: &str) -> Option<f64> {
    let t = t.trim().replace([' ', '\u{a0}'], ""); let k = match (t.rfind('.'), t.rfind(',')) { (Some(a), Some(b)) => Some(a.max(b)), (a, b) => a.or(b).filter(|i| { let c = t.as_bytes()[*i] as char; t.matches(c).count() == 1 && (c == sprache::komma() || t.len() - i != 4) }) };
    t.char_indices().filter_map(|(i, c)| if Some(i) == k { Some('.') } else if c == '.' || c == ',' { None } else { Some(c) }).collect::<String>().parse().ok()
}
impl eframe::App for Studio {
    fn raw_input_hook(&mut self, ctx: &Context, roh: &mut RawInput) { if let Some(t) = &mut self.test { t.eingaben(ctx, roh) } }
    /// Ist das Fenster minimiert oder verdeckt, ruft eframe nur noch dies auf und nicht ui. Antworten des Rechenteils, Sichern und Schließen laufen aber in ui, deshalb wird es dann ausdrücklich verlangt
    fn logic(&mut self, ctx: &Context, _: &mut eframe::Frame) {
        let (weg, zu) = ctx.input(|i| (i.viewport().visible() == Some(false), i.viewport().close_requested())); let ohne = std::mem::replace(&mut self.ohne_ui, true);
        if std::mem::take(&mut self.verlangt) {} else if weg || ohne { self.verlangt = true; ctx.send_viewport_cmd(ViewportCommand::RequestPaintWhileHidden); if zu && !self.schliesst && !self.d.tot { self.schliesst_dann = true; ctx.send_viewport_cmd(ViewportCommand::CancelClose) } }
        if self.d.offen() > 0 || self.schliesst || self.schliesst_dann { ctx.request_repaint_after(Duration::from_millis(400)) }
    }
    fn ui(&mut self, ui: &mut Ui, rahmen: &mut eframe::Frame) {
        self.ohne_ui = false;
        if self.markt.hwnd == 0 { use raw_window_handle::{HasWindowHandle, RawWindowHandle}; if let Ok(RawWindowHandle::Win32(h)) = rahmen.window_handle().map(|h| h.as_raw()) { self.markt.hwnd = h.hwnd.get() } }
        ctx_lage(ui.ctx(), &mut self.fenster);
        // Rechenteil abgestürzt: neu starten, die offenen Änderungen gehen beim nächsten Sichern mit
        if self.d.tot && !self.schliesst && self.gestartet.elapsed() > Duration::from_secs(8) { self.gestartet = Instant::now(); match dienst::Dienst::starte(ui.ctx().clone(), self.daten.as_deref()) { Ok(d) => { self.d = d; self.w.sichert = false; self.w.laeuft = None; self.chat.wartet = false; if self.hat_doc() { self.w.dreckig = true; self.w.sichern_um = Some(Instant::now()); self.rechne_neu() } else { self.lade_bibliothek() } self.melde(t!("Der Rechenteil lief nicht mehr und ist neu gestartet.")); } Err(e) => self.fehler(e) } }
        self.markt_meldungen(); if self.modus != Modus::Markt { self.markt.weg() }
        let ctx = ui.ctx().clone(); self.basis = self.doc.clone(); self.verarbeite(); self.bilder.hole(&ctx); let j = Instant::now(); let (jetzt, rest): (Vec<_>, Vec<_>) = std::mem::take(&mut self.spaeter).into_iter().partition(|x| x.0 <= j); self.spaeter = rest; for (_, f) in jetzt { f(self) }
        if let Some((rx, f)) = self.gewaehlt.take() { match rx.try_recv() { Ok(l) => if !l.is_empty() { f(self, l) }, Err(std::sync::mpsc::TryRecvError::Empty) => self.gewaehlt = Some((rx, f)), Err(_) => {} } }
        for k in std::mem::take(&mut self.a.fehlt) { self.d.ruf("platte", json!({"b": k.0, "t": k.1}), move |s, r| if let Ok(r) = r { s.a.form(k, &r) }) }
        // Schließen: erst sichern, bei offenen Änderungen an Dateien nachfragen
        if (ctx.input(|i| i.viewport().close_requested()) || std::mem::take(&mut self.schliesst_dann)) && !self.schliesst && !self.d.tot { if self.dialoge.is_empty() || !self.offen() { self.verwerfen(|st| st.sichere_dann(|st| { st.schliesst = true; st.ctx.send_viewport_cmd(ViewportCommand::Close) })) } if !self.schliesst { ctx.send_viewport_cmd(ViewportCommand::CancelClose) } }
        self.tasten(&ctx); self.mehrzeilig = false; self.abgelegt(&ctx); let gesperrt = !self.dialoge.is_empty() || self.skizze.is_some() || self.gross.is_some();
        CentralPanel::default().frame(Frame::new().fill(farben(&ctx).flaeche)).show(ui, |ui| { ui.spacing_mut().item_spacing.y = 0.0; self.kopf(ui); ui.add_space(1.0); let fa = farben(&ctx); match self.modus {
            Modus::Bibliothek => { if self.bchat { Panel::right("bchat").exact_size(360.0).resizable(false).frame(Frame::new().fill(fa.flaeche)).show(ui, |ui| self.zeig_chat(ui)); } self.zeig_bibliothek(ui) }
            Modus::Markt => self.zeig_markt(ui, gesperrt || Popup::is_any_open(&ctx)),
            _ => {
                let schmal = ui.available_width() < 1000.0; let doc = self.hat_doc(); if doc || self.datei.is_object() || self.ist_code() { Panel::left("links").exact_size(if schmal { 210.0 } else { 250.0 }).resizable(false).frame(Frame::new().fill(fa.flaeche)).show(ui, |ui| ScrollArea::vertical().id_salt("links").auto_shrink(false).show(ui, |ui| self.links(ui))); }
                Panel::right("seite").exact_size(if schmal { 290.0 } else { 340.0 }).resizable(false).frame(Frame::new().fill(fa.flaeche)).show(ui, |ui| if self.id.is_some() && self.w.zurueck.is_none() { self.seite(ui) } else { ScrollArea::vertical().id_salt("werte").auto_shrink(false).show(ui, |ui| Frame::new().inner_margin(12.0).show(ui, |ui| self.werte_spalte(ui))); });
                let vor = self.vor_aktiv(); if vor { self.vor_tausch() } else if doc && self.selbst() { self.werkzeuge(ui) } self.ansichten(ui); let (r, g) = self.a.zeig(ui, doc || vor, gesperrt); let hin = if let Some(m) = &self.a.messen { if m.flaechen { t!("Zwei Flächen anklicken. Das Studio misst Abstand und Winkel, bei Bohrungen von der Mitte aus.") } else { t!("Zwei Punkte anklicken. Ecken, Kantenmitten und Kreismitten rasten ein.") } } else if self.w.laeuft.is_some_and(|t| t.elapsed() > Duration::from_millis(350)) { t!("Rechnet …") } else { "" };
                if !hin.is_empty() { ui.painter().text(r.rect.left_top() + vec2(12.0, 10.0), Align2::LEFT_TOP, hin, stil::normal(12.5), fa.leise); } if let Some(t) = &self.laedt { ui.painter().text(r.rect.center(), Align2::CENTER_CENTER, t, stil::normal(14.0), fa.leise); }
                if vor { if self.a.messen.is_some() { self.a.wahl.clear() } self.vor_bedient(ui, r.rect, g); self.vor_tausch(); return }
                if g.klick.is_some() || g.zug.is_some() || r.is_pointer_button_down_on() { if let Some(i) = ctx.memory(|m| m.focused()) { ctx.memory_mut(|m| m.surrender_focus(i)) } }
                if let Some((t, _, m)) = g.klick { if doc { self.a.klicke(t.clone(), m); self.w.aktiv = None; self.a.greifer = None } else { self.a.wahl = t.iter().cloned().collect() } self.w.koerper = self.a.wahl.first().map(|w| w.koerper.clone()) } if let Some(p) = g.doppelt { if let Some(i) = self.platte_bei(p) { self.waehle_platte(if self.w.datei.platte == Some(i) { None } else { Some(i) }) } else { let d = self.a.auge - self.a.ziel; self.a.ziel = p; self.a.auge = p + d } } if let Some((d, rot)) = g.zug { self.gezogen(d, rot) }
                self.kontext(ui, r.rect)
            }
        } });
        for t in std::mem::take(&mut self.taten) { t(self) } if let Some(gl) = self.gl.clone() { self.male_vorschau(&gl) }
        self.zeig_skizze(&ctx); self.zeig_dialoge(&ctx); self.zeig_gross(&ctx); self.zeig_meldungen(&ctx); self.nach_aenderung(&ctx); self.takt(&ctx); self.vor_takt(); self.upd_takt(); zwischen::gedrueckt();
    }
    fn on_exit(&mut self, _: Option<&eframe::glow::Context>) { if let Some(l) = self.fenster { let _ = std::fs::write(fenster_datei(self.test_an.is_some()), l.map(|x| x.to_string()).join(" ")); } self.markt.ende(); self.d.schliesse(); if self.neu_starten.is_none() { self.upd_ende() } if let Some(t) = self.neu_starten { let mut a: Vec<String> = std::env::args().skip(1).collect(); if let Some(i) = a.iter().position(|x| x == "--testzugang") { a.remove(i); if a.get(i).is_some_and(|x| !x.starts_with("--")) { a.remove(i); } } if t { a.push("--testzugang".into()) } if let Ok(e) = std::env::current_exe() { let _ = std::process::Command::new(e).args(a).spawn(); } } }
}
#[cfg(test)] mod test { #[test] fn zahlen() { for (x, n, t) in [(1234.5, 1, "1.234,5"), (2.0, 2, "2"), (-0.25, 2, "-0,25"), (-0.001, 2, "0"), (999.96, 1, "1.000")] { assert_eq!(super::de(x, n), t) } } #[test] fn eingaben() { for (t, x) in [("12,5", 12.5), ("12.5", 12.5), ("1.234,5", 1234.5), ("1,234.5", 1234.5), ("1.234", 1234.0), ("0,125", 0.125), ("1.000.000", 1e6), (" 80 ", 80.0)] { assert_eq!(super::zahl_aus(t), Some(x), "{t}") } assert_eq!(super::zahl_aus("abc"), None) } }
