//! Das Fenster des Installers: links ein Würfel, der beim Installieren Schicht für Schicht gedruckt wird, rechts die Schritte
use texte::{f, t};
use crate::{*, stil::{self, farben, knopf}, symbole as sy};
use eframe::egui::{self, *};
use std::{path::PathBuf, sync::mpsc::{channel, Receiver}, time::{Duration, Instant}};

pub const GRUND: Color32 = Color32::from_rgb(0x1f, 0x6f, 0x74);
const SEITEN: [Color32; 3] = [Color32::WHITE, Color32::from_rgb(0xc9, 0xe2, 0xe2), Color32::from_rgb(0x8f, 0xc0, 0xc1)];
fn tipps() -> [(&'static str, &'static str, &'static str); 7] { [
    (sy::STIFT, t!("Zeigen statt beschreiben"), t!("Klick im Modell eine Fläche oder Kante an und schreib dazu, was sich ändern soll. Claude weiß dann genau, welche Stelle du meinst.")),
    (sy::BILD, t!("Ein Foto hilft"), t!("Häng im Chat ein Foto oder eine Skizze an. Mit einem Zollstock im Bild kann Claude die Maße abschätzen.")),
    (sy::AUGE, t!("Eingebaut ansehen"), t!("Im Reiter „Vorschauen“ zeigt dir Claude das Teil an seinem Platz, auf Wunsch mit Wand, Gerät und Kabeln drumherum.")),
    (sy::RUECK, t!("Trau dich ruhig"), t!("Das Studio hebt frühere Stände als Versionen auf. Wenn etwas schiefgeht, holst du den alten Stand einfach zurück.")),
    (sy::MASS, t!("Passt es wirklich?"), t!("Bei kniffligen Passungen erst ein kleines Teststück drucken. Claude baut dir auf Wunsch mehrere Größen auf eine Platte.")),
    (sy::GANZ, t!("Schnell den Überblick"), t!("F holt alles ins Bild, die Tasten 1 bis 4 wechseln zwischen schräg, vorne, rechts und oben.")),
    (sy::SCHNITT, t!("Ins Innere schauen"), t!("„Schnitt“ unter dem Modell schneidet es auf. So siehst du Wandstärken und Hohlräume, bevor du druckst.")),
] }
#[derive(Clone, Copy, PartialEq)] pub enum Art { Neu, Update, Fragen, Entfernen }
#[derive(PartialEq)] enum Seite { Start, Arbeit, Fertig, Fehler(String) }
pub struct Plan { pub art: Art, pub ich: PathBuf, pub ziel: PathBuf, pub da: bool, pub starten: bool }
struct Fenster { p: Plan, seite: Seite, tisch: bool, rx: Option<Receiver<Result<(), String>>>, t0: Instant, wahl: Option<Receiver<Option<PathBuf>>>, hilfe: Vec<(&'static str, &'static str, bool, &'static str)>, fertig: Option<Instant>, tipp: usize, tipp_um: Instant }

fn titel(p: &Plan) -> String { match p.art { Art::Neu if p.da => f!("{NAME} aktualisieren"), Art::Neu => f!("{NAME} installieren"), Art::Update => f!("{NAME} wird aktualisiert"), _ => f!("{NAME} entfernen") } }
pub fn zeig(p: Plan) -> Result<(), String> {
    let titel = titel(&p); let klein = p.art != Art::Neu; let g = if klein { [720.0, 420.0] } else { [900.0, 580.0] };
    let v = ViewportBuilder::default().with_title(titel).with_inner_size(g).with_resizable(false).with_maximize_button(false).with_icon(symbol());
    // Für Tests: außerhalb des Bildschirms, ohne Fokus und ohne Eintrag in der Taskleiste
    let v = if std::env::var_os("STUDIO_ABSEITS").is_some() { v.with_position([-20000.0, 0.0]).with_active(false).with_taskbar(false) } else { v };
    eframe::run_native(NAME, eframe::NativeOptions { viewport: v, centered: std::env::var_os("STUDIO_ABSEITS").is_none(), multisampling: 4, ..Default::default() }, Box::new(move |cc| { stil::richte_ein(&cc.egui_ctx); let sofort = matches!(p.art, Art::Update | Art::Entfernen); let mut f = Fenster { p, seite: Seite::Start, tisch: false, rx: None, t0: Instant::now(), wahl: None, hilfe: vec![], fertig: None, tipp: std::process::id() as usize % 7, tipp_um: Instant::now() }; if sofort { f.los(&cc.egui_ctx) } Ok(Box::new(f)) })).map_err(|e| e.to_string())
}
fn symbol() -> IconData {
    let n = 64; let mut b = vec![0u8; n * n * 4]; let q = |l: &[(f32, f32); 4], x: f32, y: f32| (0..4).all(|i| { let (a, b) = (l[i], l[(i + 1) % 4]); (b.0 - a.0) * (y - a.1) - (b.1 - a.1) * (x - a.0) >= 0.0 });
    let f = [([(0.5, 0.17), (0.8, 0.335), (0.5, 0.5), (0.2, 0.335)], SEITEN[0]), ([(0.2, 0.335), (0.5, 0.5), (0.5, 0.84), (0.2, 0.675)], SEITEN[1]), ([(0.5, 0.5), (0.8, 0.335), (0.8, 0.675), (0.5, 0.84)], SEITEN[2])];
    for i in 0..n * n { let (x, y) = (((i % n) as f32 + 0.5) / n as f32, ((i / n) as f32 + 0.5) / n as f32); let d = |v: f32| (0.2 - v.min(1.0 - v)).max(0.0); if d(x).hypot(d(y)) > 0.2 { continue } let c = f.iter().find(|(l, _)| q(l, x, y)).map_or(GRUND, |x| x.1); b[i * 4..i * 4 + 4].copy_from_slice(&c.to_array()) }
    IconData { rgba: b, width: n as u32, height: n as u32 }
}
/// Würfel auf dem Druckbett, bis zur Höhe `p` (0 bis 1) gedruckt, mit Düse darüber
fn wuerfel(pa: &Painter, r: Rect, p: f32, zeit: f32, druckt: bool) {
    let k = (r.width() * 0.29).min(r.height() * 0.2); let m = pos2(r.center().x, r.top() + r.height() * 0.60); let iso = |x: f32, y: f32, z: f32| pos2(m.x + (x - y) * k * 0.866, m.y + (x + y) * k * 0.5 - z * k * 1.12);
    let hell = |a: u8| Color32::from_white_alpha(a); let viereck = |l: [Pos2; 4], c: Color32| { pa.add(Shape::convex_polygon(l.to_vec(), c, Stroke::NONE)); };
    // Druckbett mit Raster
    let b = 1.62; viereck([iso(-b, -b, 0.0), iso(b, -b, 0.0), iso(b, b, 0.0), iso(-b, b, 0.0)], Color32::from_black_alpha(46)); for i in 0..=8 { let v = -b + 2.0 * b * i as f32 / 8.0; let s = Stroke::new(1.0, hell(if i % 4 == 0 { 60 } else { 26 })); pa.line_segment([iso(v, -b, 0.0), iso(v, b, 0.0)], s); pa.line_segment([iso(-b, v, 0.0), iso(b, v, 0.0)], s); }
    // Umriss des fertigen Würfels
    let h = 1.72; for (a, c) in [((-0.86, 0.86), (0.86, 0.86)), ((0.86, 0.86), (0.86, -0.86)), ((0.86, -0.86), (-0.86, -0.86)), ((-0.86, -0.86), (-0.86, 0.86))] { pa.extend(Shape::dashed_line(&[iso(a.0, a.1, h), iso(c.0, c.1, h)], Stroke::new(1.0, hell(90)), 5.0, 5.0)); pa.extend(Shape::dashed_line(&[iso(a.0, a.1, 0.0), iso(a.0, a.1, h)], Stroke::new(1.0, hell(60)), 5.0, 5.0)); }
    let n = 26.0; let schicht = (p * n).floor() / n; let z = h * schicht; let e = 0.86;
    if schicht > 0.0 {
        viereck([iso(-e, e, z), iso(e, e, z), iso(e, e, 0.0), iso(-e, e, 0.0)], SEITEN[1]); viereck([iso(e, e, z), iso(e, -e, z), iso(e, -e, 0.0), iso(e, e, 0.0)], SEITEN[2]); viereck([iso(-e, -e, z), iso(e, -e, z), iso(e, e, z), iso(-e, e, z)], SEITEN[0]);
        for i in 1..(schicht * n) as i32 { let z = h * i as f32 / n; pa.line(vec![iso(-e, e, z), iso(e, e, z), iso(e, -e, z)], Stroke::new(0.8, GRUND.gamma_multiply(0.16))); }
    }
    if druckt && p < 0.999 {
        // Die Düse fährt Bahnen über die oberste Schicht
        let u = (zeit * 0.8).fract() * 2.0; let x = if u < 1.0 { -e + 2.0 * e * u } else { e - 2.0 * e * (u - 1.0) }; let y = -e + 2.0 * e * (p * n).fract(); let q = iso(x, y, z); if schicht < 1.0 { let a = iso(-e, y, z); pa.line_segment([a, iso(e, y, z)], Stroke::new(2.5, SEITEN[1])); }
        let g = k * 0.17; viereck([q + vec2(-g * 0.28, 0.0) - vec2(0.0, 2.0), q + vec2(-g, -g * 1.1), q + vec2(g, -g * 1.1), q + vec2(g * 0.28, -2.0)], Color32::from_rgb(0xe8, 0xc4, 0x6a)); pa.rect_filled(Rect::from_min_max(q + vec2(-g * 1.15, -g * 3.0), q + vec2(g * 1.15, -g * 1.1)), 3.0, Color32::from_rgb(0x2b, 0x2a, 0x28)); pa.circle_filled(q - vec2(0.0, g * 2.05), g * 0.3, SEITEN[1]);
    }
}
impl Fenster {
    fn los(&mut self, ctx: &Context) {
        self.seite = Seite::Arbeit; self.t0 = Instant::now(); let (tx, rx) = channel(); self.rx = Some(rx); let (ich, ziel, tisch, art, ctx) = (self.p.ich.clone(), self.p.ziel.clone(), self.tisch, self.p.art, ctx.clone());
        std::thread::spawn(move || { let r = std::panic::catch_unwind(|| if art == Art::Entfernen { entferne(&ziel) } else { installiere(&ich, &ziel, tisch) }).unwrap_or(Err(t!("Unerwarteter Fehler").into())); let _ = tx.send(r); ctx.request_repaint() });
    }
    /// Vor dem Auspacken ist am alten Studio noch nichts verändert. Nach einem abgebrochenen oder gescheiterten Update soll es wieder da sein
    fn abbruch(&self, ctx: &Context) { frei(); if self.p.art == Art::Update && !BAUT.load(Relaxed) && (self.p.starten || soll_starten()) { self.starte_app() } ctx.send_viewport_cmd(ViewportCommand::Close) }
    fn starte_app(&self) { let _ = Command::new(self.p.ziel.join(EXE)).current_dir(&self.p.ziel).spawn(); }
    fn links(&self, ui: &mut Ui, t: f32) {
        let r = ui.max_rect(); let p = ui.painter().clone(); p.rect_filled(r, 0.0, GRUND); let anteil = anteil();
        let (stand, druckt) = match (&self.seite, self.p.art) { (Seite::Fertig, Art::Entfernen) => (0.0, false), (Seite::Fertig, _) => (1.0, false), (_, Art::Fragen | Art::Entfernen) => (1.0 - (t * 0.25).min(1.0) * if self.seite == Seite::Arbeit { 1.0 } else { 0.0 }, false), (Seite::Arbeit, _) => (anteil.clamp(0.0, 1.0), true), (Seite::Fehler(_), _) => (0.35, false), _ => { let u = (t / 9.0).fract(); ((u * 1.25).min(1.0), true) } };
        let hoch = r.height() - 96.0; wuerfel(&p, Rect::from_min_size(r.min + vec2(0.0, 6.0), vec2(r.width(), hoch)), stand, t, druckt); let y = r.bottom() - 74.0; p.text(pos2(r.left() + 28.0, y), Align2::LEFT_CENTER, "3D Studio", stil::serifen(27.0), Color32::WHITE); p.text(pos2(r.left() + 28.0, y + 27.0), Align2::LEFT_CENTER, NAME.trim_start_matches("3D Studio "), stil::normal(14.0), Color32::from_white_alpha(225)); p.text(pos2(r.right() - 24.0, y + 27.0), Align2::RIGHT_CENTER, f!("Version {VERSION}"), stil::normal(12.5), Color32::from_white_alpha(190));
        // Sprache wählen, gilt danach auch für das Studio
        if self.seite != Seite::Start { return } let mut x = r.left() + 28.0;
        for (en, n) in [(false, "Deutsch"), (true, "English")] {
            let an = crate::sprache::en() == en; let g = p.layout_no_wrap(n.into(), stil::normal(13.0), Color32::from_white_alpha(if an { 255 } else { 170 })); let b = g.size().x; let e = ui.interact(Rect::from_min_size(pos2(x - 6.0, r.top() + 14.0), vec2(b + 12.0, 26.0)), Id::unique(n), Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
            p.galley(pos2(x, r.top() + 27.0 - g.size().y / 2.0), g, Color32::WHITE); if an || e.hovered() { p.hline(x..=x + b, r.top() + 38.0, Stroke::new(1.0, Color32::from_white_alpha(if an { 230 } else { 110 }))); }
            if e.clicked() && !an { crate::sprache::setze(&laden::eigen(), en); ui.ctx().send_viewport_cmd(ViewportCommand::Title(titel(&self.p))) } x += b + 20.0;
        }
    }
    fn start(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); let da = self.p.da; let mut los = false; let ctx = ui.ctx().clone();
        if self.p.art == Art::Fragen { stil::text(ui, t!("Möchtest du dich trennen?"), stil::serifen(25.0), f.tinte); ui.add_space(6.0); stil::text(ui, t!("Das Programm wird von diesem PC entfernt. Deine Projekte und Modelle bleiben unangetastet, du findest sie weiter unter:"), stil::normal(15.0), f.tinte); stil::text(ui, &crate::projekte(), stil::dick(14.0), f.tinte); stil::leise(ui, t!("Du kannst das Studio jederzeit wieder installieren und machst dann genau dort weiter.")); }
        else {
            stil::text(ui, if da { t!("Zeit für eine neue Version") } else { t!("Schön, dass du da bist!") }, stil::serifen(27.0), f.tinte); ui.add_space(4.0); stil::text(ui, if da { t!("Das Studio ist schon auf deinem PC und wird jetzt auf den neuesten Stand gebracht. Deine Projekte und Einstellungen bleiben, wie sie sind.") } else { t!("Beschreib Claude, was du brauchst, und sieh zu, wie daraus ein druckfertiges 3D-Modell wird. Die Einrichtung lädt alles Nötige aus dem Internet und dauert ein paar Minuten.") }, stil::normal(15.0), f.tinte); ui.add_space(10.0);
            for (s, t, x) in [(sy::FUNKEL, t!("Claude baut mit dir"), t!("Vom ersten Satz bis zum passenden Teil. Du änderst alles auch selbst.")), (sy::AUGE, t!("Alles vorher ansehen"), t!("Drehen, messen, aufschneiden und eingebaut anschauen.")), (sy::DRUCK, t!("Bereit für den Drucker"), t!("Prüfen, slicen und direkt in Bambu Studio öffnen."))] { punkt(ui, s, t, x) }
            ui.add_space(8.0); if !da { ui.horizontal(|ui| { let (a, _) = ui.allocate_exact_size(vec2(ui.available_width() - 90.0, 32.0), Sense::hover()); ui.painter().rect(a, 8.0, f.feld, Stroke::new(1.0, f.linie), StrokeKind::Inside); let mut j = text::LayoutJob::simple_singleline(self.p.ziel.display().to_string(), stil::normal(13.0), f.leise); j.wrap = text::TextWrapping::truncate_at_width(a.width() - 20.0); let g = ui.painter().layout_job(j); ui.painter().galley(pos2(a.left() + 10.0, a.center().y - g.size().y / 2.0), g, f.leise); if knopf(None, t!("Ändern")).zeig(ui).clicked() && self.wahl.is_none() { let (tx, rx) = channel(); self.wahl = Some(rx); let c = ctx.clone(); std::thread::spawn(move || { let _ = tx.send(rfd::FileDialog::new().set_title(t!("Wohin soll das Studio?")).pick_folder()); c.request_repaint() }); } }); ui.checkbox(&mut self.tisch, t!("Auch ein Symbol auf den Desktop legen")); }
        }
        let frei = platz(&self.p.ziel); let eng = self.p.art == Art::Neu && frei < BEDARF; if eng { stil::text(ui, f!("Auf diesem Laufwerk sind nur noch {} GB frei. Das Studio braucht etwa 1 GB.", (frei as f64 / 1e9).to_string().get(..3).unwrap_or("0").replace('.', crate::sprache::komma().encode_utf8(&mut [0; 4]))), stil::normal(14.0), f.rot); }
        fuss(ui, |ui| { let k = knopf(None, match self.p.art { Art::Fragen => t!("Entfernen"), _ if da => t!("Aktualisieren"), _ => t!("Installieren") }).aus(eng); los = if self.p.art == Art::Fragen { k.weg() } else { k.haupt() }.zeig(ui).clicked(); if knopf(None, if self.p.art == Art::Fragen { t!("Doch behalten") } else { t!("Abbrechen") }).zeig(ui).clicked() { ctx.send_viewport_cmd(ViewportCommand::Close) }
            if self.p.art == Art::Neu { ui.with_layout(Layout::left_to_right(Align::Center), |ui| { ui.add(Label::new(RichText::new(if da { t!("Ein offenes Studio wird dafür geschlossen.") } else { t!("Etwa 800 MB, ohne Adminrechte. Kein Produkt von Anthropic oder Bambu Lab.") }).font(stil::normal(12.0)).color(f.leise)).wrap()); }); } });
        if los { if self.p.art == Art::Fragen { match kopie_entfernen(&self.p.ich, false) { Ok(()) => ctx.send_viewport_cmd(ViewportCommand::Close), Err(e) => self.seite = Seite::Fehler(e) } } else { self.los(&ctx) } }
    }
    fn arbeit(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); if self.p.art == Art::Entfernen { stil::text(ui, t!("Wird aufgeräumt …"), stil::serifen(25.0), f.tinte); stil::text(ui, t!("Einen Moment noch, das Programm wird entfernt."), stil::normal(15.0), f.tinte); return }
        let p = anteil(); let laedt = laden::LAEDT.load(Relaxed); let mb = |a: &std::sync::atomic::AtomicU64| a.load(Relaxed) / 1_000_000; stil::text(ui, if self.p.art == Art::Update || self.p.da { t!("Dein Studio wird erneuert") } else { t!("Dein Studio wird eingerichtet") }, stil::serifen(25.0), f.tinte); stil::text(ui, if laedt { f!("Wird heruntergeladen: {} von {} MB", mb(&laden::IST), mb(&laden::GESAMT)) } else if p < 0.01 { t!("Es geht los …").into() } else if p < 0.999 { t!("Die Dateien werden ausgepackt. Links siehst du, wie weit es ist.").into() } else { t!("Noch die letzten Handgriffe …").into() }, stil::normal(15.0), f.tinte); ui.add_space(8.0);
        let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), 10.0), Sense::hover()); ui.painter().rect_filled(r, 5.0, f.hauch); ui.painter().rect_filled(Rect::from_min_size(r.min, vec2((r.width() * p).max(10.0), 10.0)), 5.0, f.akzent); let t = self.t0.elapsed().as_secs_f32(); let rest = if p > 0.08 && p < 0.999 { t / p * (1.0 - p) } else { 0.0 }; stil::leise(ui, match rest { 0.0 => format!("{:.0} %", p * 100.0), x if x > 50.0 => f!("{:.0} %, noch etwa {:.0} Minuten", p * 100.0, (x / 60.0).ceil().max(2.0)), x => f!("{:.0} %, noch etwa {:.0} Sekunden", p * 100.0, (x / 5.0).ceil() * 5.0) }.replace(t!("etwa 2 Minuten"), t!("ein bis zwei Minuten")));
        ui.add_space(14.0); if self.tipp_um.elapsed() > Duration::from_secs(8) { self.tipp += 1; self.tipp_um = Instant::now() } let (s, a, b) = tipps()[self.tipp % 7]; let klein = self.p.art == Art::Update; let mut weiter = 0i32;
        Frame::new().fill(f.feld).stroke(Stroke::new(1.0, f.linie)).corner_radius(10.0).inner_margin(Margin::same(if klein { 12 } else { 18 })).show(ui, |ui| { ui.set_width(ui.available_width()); ui.horizontal(|ui| { let (r, _) = ui.allocate_exact_size(Vec2::splat(18.0), Sense::hover()); sy::male(ui.painter(), s, r, f.akzent); ui.label(RichText::new(f!("Tipp: {a}")).font(stil::dick(15.0)).color(f.tinte)); if !klein { stil::rechts(ui, |ui| { if stil::nur(sy::WEITER, t!("Nächster Tipp")).klein().zeig(ui).clicked() { weiter = 1 } if stil::nur(sy::PFEIL_LINKS, t!("Voriger Tipp")).klein().zeig(ui).clicked() { weiter = 6 } }) } }); stil::text(ui, b, stil::normal(14.0), f.tinte); });
        if !BAUT.load(Relaxed) { let ctx = ui.ctx().clone(); fuss(ui, |ui| if knopf(None, t!("Abbrechen")).titel(t!("Was schon geladen ist, bleibt für den nächsten Versuch liegen")).zeig(ui).clicked() { self.abbruch(&ctx) }) }
        if weiter != 0 { self.tipp += weiter as usize; self.tipp_um = Instant::now() }
    }
    fn ende(&mut self, ui: &mut Ui) {
        let f = farben(ui.ctx()); let ctx = ui.ctx().clone();
        if self.p.art == Art::Entfernen { stil::text(ui, t!("Alles aufgeräumt"), stil::serifen(25.0), f.tinte); stil::text(ui, t!("Das Programm ist entfernt. Deine Projekte liegen weiterhin hier:"), stil::normal(15.0), f.tinte); stil::text(ui, &crate::projekte(), stil::dick(14.0), f.tinte); stil::text(ui, t!("Danke fürs Ausprobieren!"), stil::normal(15.0), f.tinte); fuss(ui, |ui| if knopf(None, t!("Schließen")).haupt().zeig(ui).clicked() { ctx.send_viewport_cmd(ViewportCommand::Close) }); return }
        if self.hilfe.is_empty() { self.hilfe = helfer() }
        stil::text(ui, if self.p.da { t!("Fertig, alles auf dem neuesten Stand") } else { t!("Fertig, viel Spaß beim Bauen!") }, stil::serifen(25.0), f.tinte); stil::text(ui, t!("Du findest das Studio ab jetzt im Startmenü."), stil::normal(15.0), f.tinte); ui.add_space(8.0); let alle = self.hilfe.iter().all(|h| h.2); stil::text(ui, if alle { t!("Alles, was das Studio braucht, ist schon da:") } else { t!("Diese Programme gehören dazu. Was fehlt, kannst du auch später noch holen:") }, stil::normal(14.0), f.tinte); 
        for (name, wozu, da, link) in &self.hilfe { Frame::new().fill(f.feld).stroke(Stroke::new(1.0, f.linie)).corner_radius(8.0).inner_margin(10.0).show(ui, |ui| ui.horizontal(|ui| { let (r, _) = ui.allocate_exact_size(Vec2::splat(18.0), Sense::hover()); sy::male(ui.painter(), if *da { sy::PRUEFEN } else { sy::X }, r, if *da { f.gruen } else { f.gelb }); stil::rechts(ui, |ui| { if !da && knopf(sy::NETZ, t!("Webseite")).zeig(ui).clicked() { let _ = Command::new("explorer.exe").arg(link).spawn(); } ui.with_layout(Layout::left_to_right(Align::Center), |ui| ui.vertical(|ui| { ui.spacing_mut().item_spacing.y = 1.0; stil::text(ui, format!("{name}{}", if *da { "" } else { t!(" fehlt noch") }), stil::dick(14.0), f.tinte); stil::leise(ui, *wozu); })) }) })); }
        if ctx.input(|i| i.focused) && self.fertig.is_some_and(|t| t.elapsed() > Duration::from_secs(3)) && !alle { self.hilfe = helfer(); self.fertig = Some(Instant::now()) }
        fuss(ui, |ui| { if knopf(None, t!("Studio starten")).haupt().zeig(ui).clicked() { self.starte_app(); ctx.send_viewport_cmd(ViewportCommand::Close) } if knopf(None, t!("Schließen")).zeig(ui).clicked() { ctx.send_viewport_cmd(ViewportCommand::Close) } });
    }
}
fn punkt(ui: &mut Ui, s: &str, t: &str, x: &str) { let f = farben(ui.ctx()); ui.horizontal(|ui| { let (r, _) = ui.allocate_exact_size(Vec2::splat(38.0), Sense::hover()); ui.painter().rect_filled(r, 10.0, f.hauch); sy::male(ui.painter(), s, r.shrink(9.0), f.akzent); ui.add_space(6.0); ui.vertical(|ui| { ui.spacing_mut().item_spacing.y = 1.0; stil::text(ui, t, stil::dick(14.5), f.tinte); stil::text(ui, x, stil::normal(13.5), f.leise); }); }); ui.add_space(4.0); }
fn fuss(ui: &mut Ui, f: impl FnOnce(&mut Ui)) { let r = ui.max_rect(); let mut c = ui.new_child(UiBuilder::new().id_salt("fuss").max_rect(Rect::from_min_max(pos2(r.left(), r.bottom() - 34.0), r.max)).layout(Layout::right_to_left(Align::Center))); f(&mut c) }
impl eframe::App for Fenster {
    fn ui(&mut self, ui: &mut Ui, _: &mut eframe::Frame) {
        let ctx = ui.ctx().clone(); let t = self.t0.elapsed().as_secs_f32(); if self.seite == Seite::Arbeit && ctx.input(|i| i.viewport().close_requested()) && (BAUT.load(Relaxed) || self.p.art == Art::Entfernen) { ctx.send_viewport_cmd(ViewportCommand::CancelClose) }
        if let Some(r) = self.rx.as_ref().and_then(|r| r.try_recv().ok()) { self.rx = None; frei(); self.fertig = Some(Instant::now()); match r { Ok(()) => { self.seite = Seite::Fertig; if self.p.art == Art::Update { if self.p.starten || soll_starten() { self.starte_app() } ctx.send_viewport_cmd(ViewportCommand::Close) } } Err(e) => self.seite = Seite::Fehler(e) } }
        if let Some(r) = self.wahl.as_ref().and_then(|r| r.try_recv().ok()) { self.wahl = None; if let Some(p) = r { self.p.ziel = if p.file_name().is_some_and(|n| n.eq_ignore_ascii_case(NAME)) { p } else { p.join(NAME) }; self.p.da = self.p.ziel.join("dateien.txt").is_file() } }
        let f = farben(&ctx); let klein = self.p.art != Art::Neu;
        egui::Panel::left("bild").exact_size(if klein { 250.0 } else { 330.0 }).resizable(false).show_separator_line(false).frame(Frame::new()).show(ui, |ui| self.links(ui, t));
        CentralPanel::default().frame(Frame::new().fill(f.flaeche).inner_margin(Margin { left: 32, right: 28, top: if klein { 26 } else { 34 }, bottom: 22 })).show(ui, |ui| match &self.seite {
            Seite::Start => self.start(ui), Seite::Arbeit => self.arbeit(ui), Seite::Fertig => self.ende(ui),
            Seite::Fehler(e) => { let e = e.clone(); let zu = laden::ZUGANG.load(Relaxed); stil::text(ui, if zu { t!("Es fehlt nur noch der Schlüssel") } else { t!("Das hat leider nicht geklappt") }, stil::serifen(25.0), f.tinte); stil::text(ui, &e, stil::normal(14.0), if zu { f.tinte } else { f.rot }); let mut noch = false;
                let bereit = true;
                { stil::text(ui, if BAUT.load(Relaxed) { t!("Oft hilft es, das Studio und Bambu Studio zu schließen und es noch einmal zu versuchen. Deine Projekte sind davon nicht betroffen.") } else { t!("Was schon geladen ist, bleibt liegen. An deinem PC wurde sonst noch nichts verändert.") }, stil::normal(14.0), f.tinte); } fuss(ui, |ui| { noch |= knopf(None, if zu { t!("Weiter") } else { t!("Noch einmal") }).haupt().aus(!bereit).zeig(ui).clicked(); if knopf(None, t!("Schließen")).zeig(ui).clicked() { self.abbruch(&ctx) } }); if noch { let _ = sperre(); BAUT.store(false, Relaxed); self.los(&ctx) } }
        });
        ctx.request_repaint_after(Duration::from_millis(33));
    }
}
