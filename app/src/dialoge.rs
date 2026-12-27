//! Dialoge, Rückfragen und kurze Meldungen
use texte::t;
use crate::{stil::{self, farben, knopf}, Studio};
use eframe::egui::*;
use std::time::{Duration, Instant};
/// Inhalt zeichnet sich selbst und gibt true zurück, wenn der Dialog zugehen soll
pub struct Dialog { pub titel: String, pub breit: f32, pub inhalt: Box<dyn FnMut(&mut Studio, &mut Ui) -> bool>, pub nr: u64 }
pub struct Meldung { text: String, rot: bool, bis: Instant }
pub enum Fuss { Nichts, Ja, Zu }
/// Fußzeile: rechts der Hauptknopf, daneben Abbrechen
pub fn fuss(ui: &mut Ui, ja: Option<(&str, bool, bool)>) -> Fuss {
    ui.add_space(8.0); let mut r = Fuss::Nichts;
    ui.with_layout(Layout::right_to_left(Align::Min), |ui| { if knopf(None, if ja.is_some() { t!("Abbrechen") } else { t!("Schließen") }).zeig(ui).clicked() { r = Fuss::Zu } if let Some((t, rot, aus)) = ja { let k = knopf(None, t).aus(aus); if (if rot { k.weg() } else { k.haupt() }).zeig(ui).clicked() { r = Fuss::Ja } } });
    r
}
impl Studio {
    pub fn melde(&mut self, t: impl Into<String>) { self.meldungen.push(Meldung { text: crate::worte::satz(&t.into()), rot: false, bis: Instant::now() + Duration::from_millis(3500) }) }
    pub fn fehler(&mut self, t: impl Into<String>) { self.meldungen.push(Meldung { text: crate::worte::satz(&t.into()), rot: true, bis: Instant::now() + Duration::from_secs(8) }) }
    pub fn dialog(&mut self, titel: impl Into<String>, breit: f32, inhalt: impl FnMut(&mut Studio, &mut Ui) -> bool + 'static) { static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); self.dialoge.push(Dialog { titel: titel.into(), breit, inhalt: Box::new(inhalt), nr: N.fetch_add(1, std::sync::atomic::Ordering::Relaxed) }) }
    pub fn frage(&mut self, titel: impl Into<String>, text: impl Into<String>, ja: &'static str, rot: bool, f: impl FnOnce(&mut Studio) + 'static) {
        let (t, mut f) = (text.into(), Some(f)); self.dialog(titel, 640.0, move |s, ui| { stil::text(ui, &t, stil::normal(14.0), farben(ui.ctx()).tinte); match fuss(ui, Some((ja, rot, false))) { Fuss::Ja => { if let Some(f) = f.take() { f(s) } true } Fuss::Zu => true, Fuss::Nichts => false } })
    }
    pub fn eingabe(&mut self, titel: impl Into<String>, wert: &str, ja: &'static str, max: usize, f: impl FnOnce(&mut Studio, String) + 'static) {
        let (mut w, mut f, mut erst) = (wert.to_owned(), Some(f), true);
        self.dialog(titel, 640.0, move |s, ui| {
            let mut a = stil::eingabe(&mut w, "").char_limit(max).desired_width(f32::INFINITY).show(ui); if erst { erst = false; a.response.request_focus(); a.state.cursor.set_char_range(Some(text::CCursorRange::two(text::CCursor::new(0), text::CCursor::new(w.chars().count())))); a.state.clone().store(ui.ctx(), a.response.id); }
            let enter = a.response.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter)); let k = fuss(ui, Some((ja, false, false)));
            if (enter || matches!(k, Fuss::Ja)) && !w.trim().is_empty() { if let Some(f) = f.take() { f(s, w.trim().to_owned()) } return true } matches!(k, Fuss::Zu)
        })
    }
    pub fn zeig_dialoge(&mut self, ctx: &Context) {
        let Some(mut d) = self.dialoge.pop() else { return }; let f = farben(ctx); let vorher = std::mem::take(&mut self.dialoge); let mut zu = false; let platz = ctx.content_rect();
        let m = Modal::new(Id::unique(("dialog", d.nr))).backdrop_color(Color32::from_black_alpha(136)).frame(Frame::new().fill(f.flaeche).stroke(Stroke::new(1.0, f.linie)).corner_radius(10.0).inner_margin(18.0)).show(ctx, |ui| {
            ui.set_width(d.breit.min(platz.width() * 0.94) - 36.0); ui.spacing_mut().item_spacing = vec2(6.0, 10.0); if !d.titel.is_empty() { stil::h1(ui, &d.titel); }
            let h = platz.height() * 0.86 - 60.0; ScrollArea::vertical().max_height(h).min_scrolled_height(h).show(ui, |ui| { ui.set_width(ui.available_width()); zu = (d.inhalt)(self, ui) });
        });
        let neu = std::mem::replace(&mut self.dialoge, vorher); if !(zu || ctx.input(|i| i.key_pressed(Key::Escape)) && m.is_top_modal) { self.dialoge.push(d) } self.dialoge.extend(neu); ctx.request_repaint_after(Duration::from_millis(500));
    }
    pub fn zeig_meldungen(&mut self, ctx: &Context) {
        self.meldungen.retain(|m| m.bis > Instant::now()); if self.meldungen.is_empty() { return } let f = farben(ctx); ctx.request_repaint_after(Duration::from_millis(200));
        Area::new(Id::unique("meldungen")).anchor(Align2::RIGHT_BOTTOM, vec2(-16.0, -16.0)).order(Order::Tooltip).interactable(false).show(ctx, |ui| for m in &self.meldungen { ui.set_max_width(420.0); let (g, t) = if m.rot { (Color32::from_rgb(0xb9, 0x34, 0x1f), Color32::WHITE) } else { (f.tinte, f.flaeche) }; Frame::new().fill(g).corner_radius(8.0).inner_margin(Margin::symmetric(14, 10)).show(ui, |ui| stil::text(ui, &m.text, stil::normal(14.0), t)); });
    }
}
