//! MakerWorld-Reiter: die echte Webseite in Chromium, das als eigenes Programm (markt/) läuft und nur startet, wenn der Reiter offen ist.
//! Das Studio liest dort nichts aus und klickt nichts an. Es übernimmt nur Dateien, die der Nutzer selbst heruntergeladen hat.
use texte::{f, t};
use crate::{s, testzugang, stil::{self, farben, knopf, nur}, symbole as sy, Modus, Studio};
use eframe::egui::*;
use serde_json::{json, Value};
use std::{io::{BufRead, BufReader, Write}, path::PathBuf, process::{Child, ChildStdin, Command, Stdio}, sync::mpsc::{channel, Receiver}};
pub const START: &str = "https://makerworld.com/";
pub struct Lauf { kind: Child, ein: Option<ChildStdin>, aus: Receiver<Value> }
#[derive(Default)] pub struct Markt { pub lauf: Option<Lauf>, pub lage: Option<[i32; 6]>, pub url: String, pub stand: (bool, bool, bool), pub infos: Vec<(String, Option<String>)>, /** de oder en: In dieser Sprache öffnet sich die Webseite */ pub sprache: String, /** Projekt, aus dem der Nutzer kam */ pub von: Option<(String, String, Option<String>)>, pub hwnd: isize, pub probe: Option<String>, pub test: bool, pub fehler: String, pub gestartet: u32 }
impl Markt {
    fn programm() -> Option<PathBuf> { let p = std::env::var_os("STUDIO_MARKT").map(PathBuf::from).or_else(|| Some(std::env::current_exe().ok()?.parent()?.join("markt").join("markt.exe")))?; p.exists().then_some(p) }
    fn sende(&mut self, v: Value) { if let Some(e) = self.lauf.as_mut().and_then(|l| l.ein.as_mut()) { let _ = writeln!(e, "{v}").and_then(|_| e.flush()); } }
    pub fn start(&self) -> String { self.probe.clone().unwrap_or_else(|| in_sprache(START, &self.sprache)) }
    fn beginne(&mut self, ctx: &Context, l: [i32; 6]) {
        let Some(p) = Self::programm() else { return }; let profil = crate::eigen().join(if self.test { "chromium-test" } else { "chromium" }); let _ = std::fs::create_dir_all(&profil);
        let Ok(mut k) = Command::new(&p).current_dir(p.parent().unwrap()).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() else { self.fehler = t!("Chromium lässt sich nicht starten.").into(); return };
        let (tx, rx) = channel(); let (aus, c) = (k.stdout.take().unwrap(), ctx.clone()); std::thread::spawn(move || { for z in BufReader::new(aus).lines().map_while(Result::ok) { if let Ok(v) = serde_json::from_str::<Value>(&z) { if tx.send(v).is_err() { break } c.request_repaint() } } let _ = tx.send(json!({"art": "tot"})); c.request_repaint() });
        let ein = k.stdin.take(); self.gestartet += 1; self.lauf = Some(Lauf { kind: k, ein, aus: rx }); if self.url.is_empty() { self.url = self.start() }
        self.sende(json!({"hwnd": self.hwnd, "x": l[0], "y": l[1], "b": l[2], "h": l[3], "url": self.url, "profil": profil, "probe": self.probe})); self.lage = Some(l);
    }
    pub fn auf(&mut self, u: String) { let u = in_sprache(&u, &self.sprache); self.url = u.clone(); self.sende(json!({"tu": "url", "url": u})) }
    /// Ansicht wegnehmen, solange etwas darüber liegt oder ein anderer Bereich offen ist
    pub fn weg(&mut self) { if self.lage.take().is_some() { self.sende(json!({"tu": "weg"})); fokus(self.hwnd) } }
    /// Seite schließen und kurz warten, damit die Anmeldung gesichert wird
    pub fn ende(&mut self) { if let Some(mut l) = self.lauf.take() { drop(l.ein.take()); for _ in 0..120 { if !matches!(l.kind.try_wait(), Ok(None)) { return } std::thread::sleep(std::time::Duration::from_millis(50)) } let _ = l.kind.kill(); } }
}
/// Tastatur zurück an die App: das Fenster von Chromium gehört einem anderen Programm
fn fokus(h: isize) { #[link(name = "user32")] extern "system" { fn SetFocus(h: isize) -> isize; } if h != 0 { unsafe { SetFocus(h); } } }
fn oeffne_programm(u: &str) { let _ = Command::new("rundll32.exe").args(["url.dll,FileProtocolHandler", u]).spawn(); }
/// MakerWorld übersetzt Modelltexte in die Sprache, die in der Adresse steht
fn in_sprache(u: &str, sprache: &str) -> String {
    let h = "https://makerworld.com/"; let Some(r) = u.strip_prefix(h).filter(|_| !sprache.is_empty()) else { return u.into() }; let (a, rest) = r.split_once('/').unwrap_or((r, "")); let kurz = a.len() == 2 && a.bytes().all(|b| b.is_ascii_lowercase()) || a.len() == 5 && a.as_bytes()[2] == b'-'; format!("{h}{sprache}/{}", if kurz { rest } else { r })
}
impl Studio {
    /// Sprachen, in denen es die Webseite gibt
    pub fn web_sprachen(auto: bool) -> Vec<(String, String)> { let mut l: Vec<(String, String)> = [("de", t!("Deutsch")), ("en", t!("Englisch")), ("fr", t!("Französisch")), ("it", t!("Italienisch")), ("es", t!("Spanisch")), ("zh", t!("Chinesisch"))].iter().map(|(k, t)| (k.to_string(), crate::worte::wort(t).to_owned())).collect(); if auto { l.insert(0, ("auto".into(), t!("Wie die App").into())) } l }
    /// Eingestellte Sprache der Webseite, „auto“ ist die der App
    pub fn web_sprache(&self) -> String { match s(&self.bib, "web_sprache") { "" | "auto" => crate::sprache::kuerzel().into(), x => x.into() } }
    pub fn web_sprache_setzen(&mut self, v: &str) { self.bib["web_sprache"] = json!(v); self.web_sprache_neu(); self.api("einstellungen", json!({"web_sprache": v}), |_, _| {}) }
    /// Offene Seite in der jetzt gültigen Sprache zeigen
    pub fn web_sprache_neu(&mut self) { let n = self.web_sprache(); if self.markt.sprache == n { return } self.markt.sprache = n; if !self.markt.url.is_empty() && self.markt.probe.is_none() { let u = self.markt.url.clone(); self.markt.auf(u) } }
    pub fn web_einstellung(&mut self, ui: &mut Ui) {
        let mut w = json!(if s(&self.bib, "web_sprache").is_empty() { "auto" } else { s(&self.bib, "web_sprache") }); crate::werkstatt::feld(ui, t!("Webseite"), |ui| if crate::werkstatt::auswahl(ui, t!("Webseite"), &mut w, &Self::web_sprachen(true)) { self.web_sprache_setzen(w.as_str().unwrap_or("auto")) });
        stil::leise(ui, t!("Die Webseite übersetzt Modelltexte selbst in ihre Sprache. Auf Englisch bleiben englische Texte im Original. Wechseln kannst du auch über der Webseite."));
    }
    /// Zu einer Modellseite: aus einem Projekt heraus merkt sich das Studio den Rückweg
    pub fn markt_auf(&mut self, link: String) {
        self.markt.sprache = self.web_sprache();
        self.verwerfen(move |st| st.sichere_dann(move |st| { let von = st.id.clone().map(|i| { let n = if st.ist_code() { s(&st.w.code, "name") } else { s(&st.doc, "name") }; let n = if n.is_empty() { i.clone() } else { n.to_owned() }; let d = Some(s(&st.datei, "pfad").to_owned()); (i, n, d) });
            if st.id.is_some() || st.datei.is_object() { st.schliesse_projekt() } 
            if !link.is_empty() { st.markt.auf(link) } st.markt.von = von; st.modus = Modus::Markt }))
    }
    /// Zurück dorthin, von wo aus MakerWorld geöffnet wurde: zum Projekt mit derselben Datei oder (ohne Datei) zu seiner Modellseite
    pub fn markt_zurueck(&mut self) {
        let Some((i, _, _d)) = self.markt.von.take() else { return };
        self.oeffne(&i)
    }
    fn markt_da(&mut self, t: String, projekt: Option<String>) { if self.modus != Modus::Markt { if projekt.is_some() { self.melde(t.clone()) } else { self.fehler(t.clone()) } } self.markt.infos.insert(0, (t, projekt)); self.markt.infos.truncate(4) }
    pub fn markt_meldungen(&mut self) {
        let Some(l) = &self.markt.lauf else { return }; let neu: Vec<Value> = l.aus.try_iter().collect();
        for m in neu { match s(&m, "art") {
            "seite" => { self.markt.url = s(&m, "url").into(); self.markt.fehler.clear() } "stand" => self.markt.stand = (m["laedt"] == true, m["zurueck"] == true, m["vor"] == true), "laedt" => self.melde(f!("„{}“ wird heruntergeladen …", s(&m, "name"))), "fehler" => self.markt.fehler = s(&m, "text").into(),
            "tot" => { self.markt.lauf = None; self.markt.lage = None; if self.markt.gestartet > 3 { self.markt.fehler = t!("Chromium wurde mehrmals beendet.").into() } }
            "extern" => { let u = s(&m, "url").to_owned(); if u.starts_with("bambustudio:") { self.frage(t!("In Bambu Studio öffnen?"), t!("Die Seite möchte dieses Modell direkt an Bambu Studio übergeben. Es landet dann nicht im Studio."), t!("Öffnen"), false, move |_| oeffne_programm(&u)) } else if u.starts_with("https://") || u.starts_with("http://") { self.ctx.open_url(OpenUrl::new_tab(u)) } }
            "datei" => { let p = s(&m, "pfad").to_owned(); let name = p.rsplit('\\').next().unwrap_or("").to_owned(); if m["gut"] != true { self.markt_da(f!("„{name}“ wurde nicht heruntergeladen."), None); continue }
                self.d.ruf("download", json!({"pfad": p, "link": m["link"]}), |st, r| match r { Ok(r) if r["fehler"].is_string() => { let t = format!("{}.", s(&r, "fehler").trim_end_matches('.')); st.markt_da(t, None) } Ok(r) => { let p = s(&r, "projekt").to_owned(); let t = if r["neu"] == true { f!("„{p}“ liegt jetzt in „Meine Modelle“.") } else { f!("Zu „{p}“ hinzugefügt.") }; st.markt_da(t, Some(p)) } Err(e) => st.markt_da(e, None) }) }
            _ => {} } }
    }
    pub fn markt_knoepfe(&mut self, ui: &mut Ui) {
        // von rechts nach links
        if nur(sy::RAUS, t!("Im Browser öffnen")).zeig(ui).clicked() { let u = if self.markt.url.is_empty() { self.markt.start() } else { self.markt.url.clone() }; self.ctx.open_url(OpenUrl::new_tab(u)); self.api("markt_warten", json!({}), |st, _| st.melde(t!("Downloads aus dem Browser übernimmt das Studio auch."))) }
        if self.markt.lauf.is_none() { return } let (_, z, v) = self.markt.stand;
        let k = self.web_sprache(); let r = knopf(None, &k.to_uppercase()).still().titel(t!("Sprache der Webseite")).zeig(ui); testzugang::merke(ui, t!("Sprache der Webseite"), r.rect); let mut neu = None; Popup::menu(&r).show(|ui| { ui.spacing_mut().item_spacing.y = 0.0; for (x, n) in Self::web_sprachen(false) { if knopf(None, &n).still().links().an(x == k).breit(160.0).zeig(ui).clicked() { neu = Some(x); ui.close() } } }); if let Some(x) = neu { self.web_sprache_setzen(&x) }
        if nur(sy::HAUS, t!("Startseite von MakerWorld")).zeig(ui).clicked() { let u = self.markt.start(); self.markt.auf(u) } if nur(sy::NEU, t!("Neu laden")).zeig(ui).clicked() { self.markt.sende(json!({"tu": "neu"})) } if nur(sy::WEITER, t!("Seite vor")).aus(!v).zeig(ui).clicked() { self.markt.sende(json!({"tu": "vor"})) } if nur(sy::PFEIL_LINKS, t!("Seite zurück")).aus(!z).zeig(ui).clicked() { self.markt.sende(json!({"tu": "zurueck"})) }
    }
    pub fn zeig_markt(&mut self, ui: &mut Ui, verdeckt: bool) {
        let f = farben(ui.ctx()); let mut weg = None; let mut auf = None; let fehler = self.markt.fehler.clone();
        if !fehler.is_empty() { Frame::new().fill(f.hauch).inner_margin(Margin::symmetric(14, 8)).show(ui, |ui| ui.horizontal(|ui| { stil::text(ui, &fehler, stil::normal(14.0), f.rot); stil::rechts(ui, |ui| if knopf(None, t!("Nochmal versuchen")).zeig(ui).clicked() { self.markt.fehler.clear(); self.markt.gestartet = 0; if self.markt.lauf.is_some() { self.markt.sende(json!({"tu": "neu"})) } }) })); }
        for (i, (t, p)) in self.markt.infos.iter().enumerate() { Frame::new().fill(f.hauch).inner_margin(Margin::symmetric(14, 8)).show(ui, |ui| ui.horizontal(|ui| stil::rechts(ui, |ui| { if knopf(None, t!("Ausblenden")).still().zeig(ui).clicked() { weg = Some(i) } if let Some(p) = p { if knopf(None, t!("Öffnen")).haupt().zeig(ui).clicked() { auf = Some(p.clone()) } } ui.with_layout(Layout::left_to_right(Align::Center), |ui| stil::kurz(ui, t, stil::normal(14.0), if p.is_some() { f.tinte } else { f.rot })); }))); }
        if let Some(i) = weg { self.markt.infos.remove(i); } if let Some(p) = auf { self.markt.von = None; self.oeffne(&p); return }
        if Markt::programm().is_none() { ui.vertical_centered(|ui| { ui.add_space(ui.available_height() * 0.3); stil::h1(ui, t!("MakerWorld im Browser")); stil::text(ui, t!("Der eingebaute Browser fehlt in dieser Installation. Such dir das Modell im Browser aus und lade es herunter. Es erscheint dann von selbst hier als Projekt."), stil::normal(14.0), f.tinte); ui.add_space(8.0); if knopf(None, t!("MakerWorld öffnen")).haupt().zeig(ui).clicked() { let u = if self.markt.url.is_empty() { START.into() } else { self.markt.url.clone() }; self.ctx.open_url(OpenUrl::new_tab(u)); self.api("markt_warten", json!({}), |st, _| st.melde(t!("Das Studio wartet eine Stunde lang auf neue Downloads."))) } }); return }
        let r = ui.available_rect_before_wrap(); if self.markt.lauf.is_none() { ui.painter().text(r.center(), Align2::CENTER_CENTER, if self.markt.fehler.is_empty() { t!("MakerWorld wird geladen …") } else { "" }, stil::normal(14.0), f.leise); }
        let q = ui.ctx().pixels_per_point(); let o = ui.ctx().input(|i| i.viewport().inner_rect).map_or(pos2(0.0, 0.0), |r| r.min); let l = [r.left() * q, r.top() * q, r.width() * q, r.height() * q, o.x * q, o.y * q].map(|x| x.round() as i32);
        if verdeckt { return self.markt.weg() } if l[2] < 2 || l[3] < 2 { return } if self.markt.lauf.is_none() { if self.markt.fehler.is_empty() && self.markt.hwnd != 0 { let c = ui.ctx().clone(); self.markt.beginne(&c, l) } return }
        if self.markt.lage != Some(l) { let neu = self.markt.lage.is_none(); self.markt.lage = Some(l); self.markt.sende(json!({"tu": "lage", "x": l[0], "y": l[1], "b": l[2], "h": l[3], "fokus": neu})) }
    }
}
#[cfg(test)] mod test { use super::*; #[test] fn sprache() { for (u, l, z) in [(START, "en", "https://makerworld.com/en/"), ("https://makerworld.com/de/models/1#profileId-2", "en", "https://makerworld.com/en/models/1#profileId-2"), ("https://makerworld.com/models/1", "de", "https://makerworld.com/de/models/1"), ("https://makerworld.com/zh-CN/x", "de", "https://makerworld.com/de/x"), ("http://127.0.0.1:1/de/", "en", "http://127.0.0.1:1/de/"), (START, "", START)] { assert_eq!(in_sprache(u, l), z) } } }
