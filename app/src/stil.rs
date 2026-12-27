//! Farben, Schriften und Bedienelemente. Maße und Farben entsprechen der bisherigen Oberfläche.
use crate::symbole;
use eframe::egui::*;

#[derive(Clone, Copy)]
pub struct Farben {
    pub flaeche: Color32, pub feld: Color32, pub buehne: Color32, pub tinte: Color32, pub leise: Color32, pub linie: Color32,
    pub akzent: Color32, pub auf: Color32, pub hauch: Color32, pub rot: Color32, pub gelb: Color32, pub gruen: Color32, pub du: Color32,
}
const fn c(h: u32) -> Color32 { Color32::from_rgb((h >> 16) as u8, (h >> 8) as u8, h as u8) }
pub const HELL: Farben = Farben { flaeche: c(0xfaf9f5), feld: c(0xffffff), buehne: c(0xecebe3), tinte: c(0x141413), leise: c(0x6b6a64), linie: c(0xdddbd0), akzent: c(0x1f6f74), auf: c(0xffffff), hauch: c(0xdcebea), rot: c(0xa8321f), gelb: c(0x855700), gruen: c(0x2f6b3e), du: c(0xefede4) };
pub const DUNKEL: Farben = Farben { flaeche: c(0x262624), feld: c(0x30302e), buehne: c(0x4a4843), tinte: c(0xfaf9f5), leise: c(0xb0aea5), linie: c(0x44433f), akzent: c(0x6fc0c2), auf: c(0x1f1e1d), hauch: c(0x2b3d3e), rot: c(0xff9a85), gelb: c(0xe6b65c), gruen: c(0x8fcf9d), du: c(0x3a3936) };
pub const WAHL: Color32 = c(0xf08a24);

pub fn farben(ctx: &Context) -> Farben { if ctx.theme() == Theme::Dark { DUNKEL } else { HELL } }
/// „#RRGGBB“ zu Farbe
pub fn hex(s: &str) -> Color32 { u32::from_str_radix(s.trim_start_matches('#').get(..6).unwrap_or(""), 16).map(c).unwrap_or(c(0x8a949e)) }

pub fn fett() -> FontFamily { FontFamily::Name("fett".into()) }
pub fn serif() -> FontFamily { FontFamily::Name("serif".into()) }
pub fn normal(g: f32) -> FontId { FontId::proportional(g) }
pub fn dick(g: f32) -> FontId { FontId::new(g, fett()) }
pub fn serifen_fett(g: f32) -> FontId { FontId::new(g, FontFamily::Name("seriffett".into())) }
pub fn serifen(g: f32) -> FontId { FontId::new(g, serif()) }

pub fn richte_ein(ctx: &Context) {
    let mut f = FontDefinitions::default();
    let ort = std::path::PathBuf::from(std::env::var_os("WINDIR").unwrap_or("C:\\Windows".into())).join("Fonts");
    // Schriften kommen aus Windows, die App bringt keine mit
    let ersatz: Vec<String> = f.families[&FontFamily::Proportional].clone();
    let mut lade = |name: &str, datei: &str| std::fs::read(ort.join(datei)).ok().map(|d| { f.font_data.insert(name.into(), FontData::from_owned(d).into()); name.to_string() });
    let sf = lade("sf", "georgiab.ttf"); let (n, d, s, m, z) = (lade("n", "segoeui.ttf"), lade("d", "seguisb.ttf"), lade("s", "georgia.ttf"), lade("m", "consola.ttf"), lade("z", "seguisym.ttf"));
    let mut reihe = |fam: FontFamily, l: Vec<Option<String>>| { let mut v: Vec<String> = l.into_iter().flatten().collect(); v.extend(ersatz.clone()); f.families.insert(fam, v); };
    reihe(FontFamily::Proportional, vec![n.clone(), z.clone()]);
    reihe(fett(), vec![d, n.clone(), z.clone()]);
    reihe(serif(), vec![s.clone(), n.clone(), z.clone()]); reihe(FontFamily::Name("seriffett".into()), vec![sf, s, n.clone(), z.clone()]);
    reihe(FontFamily::Monospace, vec![m, n, z]);
    ctx.set_fonts(f);
    ctx.set_theme(ThemePreference::System);
    for (thema, f) in [(Theme::Light, HELL), (Theme::Dark, DUNKEL)] {
        ctx.style_mut_of(thema, |s| {
            for (a, g) in [(TextStyle::Body, 14.0), (TextStyle::Button, 14.0), (TextStyle::Small, 12.5), (TextStyle::Heading, 17.0)] { s.text_styles.insert(a, normal(g)); }
            s.text_styles.insert(TextStyle::Monospace, FontId::monospace(13.0));
            s.spacing.item_spacing = vec2(6.0, 6.0); s.spacing.button_padding = vec2(11.0, 6.0); s.spacing.interact_size.y = 32.0;
            s.spacing.scroll = style::ScrollStyle { bar_width: 8.0, ..style::ScrollStyle::solid() };
            s.interaction.selectable_labels = false; s.interaction.tooltip_delay = 0.4;
            let v = &mut s.visuals;
            v.panel_fill = f.flaeche; v.window_fill = f.flaeche; v.extreme_bg_color = f.feld; v.faint_bg_color = f.hauch; v.override_text_color = Some(f.tinte);
            v.window_stroke = Stroke::new(1.0, f.linie); v.window_corner_radius = CornerRadius::same(10); v.menu_corner_radius = CornerRadius::same(8);
            v.hyperlink_color = f.akzent; v.selection.bg_fill = f.akzent.gamma_multiply(0.35); v.selection.stroke = Stroke::new(1.0, f.akzent); v.text_cursor.stroke = Stroke::new(1.5, f.tinte);
            v.handle_shape = style::HandleShape::Circle; v.slider_trailing_fill = true;
            for w in [&mut v.widgets.noninteractive, &mut v.widgets.inactive, &mut v.widgets.hovered, &mut v.widgets.active, &mut v.widgets.open] {
                w.corner_radius = CornerRadius::same(8); w.bg_fill = f.feld; w.weak_bg_fill = f.feld; w.bg_stroke = Stroke::new(1.0, f.linie); w.fg_stroke = Stroke::new(1.0, f.tinte); w.expansion = 0.0;
            }
            v.widgets.hovered.bg_stroke.color = f.leise; v.widgets.active.bg_stroke.color = f.akzent;
        });
    }
}

// ---------- Bedienelemente ----------
#[derive(Clone, Copy, PartialEq, Default)]
pub enum Art { #[default] Normal, Haupt, Still, Weg }

/// Knopf im Aussehen der bisherigen Oberfläche: Symbol und Text, 32 hoch, Radius 8
#[derive(Clone, Copy, Default)]
pub struct Knopf<'a> { pub sym: Option<&'a str>, pub text: &'a str, pub titel: &'a str, pub art: Art, pub an: bool, pub aus: bool, pub breit: Option<f32>, pub links: bool, pub hoch: f32, pub g: f32, pub zahl: Option<usize>, pub sym_akzent: bool, pub fett: bool, pub dahinter: bool, /** Hälfte eines geteilten Knopfs: false links, true rechts */ pub teil: Option<bool> }
pub fn knopf<'a>(sym: impl Into<Option<&'a str>>, text: &'a str) -> Knopf<'a> { Knopf { sym: sym.into(), text, hoch: 32.0, g: 14.0, ..Default::default() } }
pub fn nur<'a>(sym: &'a str, titel: &'a str) -> Knopf<'a> { Knopf { titel, art: Art::Still, breit: Some(32.0), ..knopf(sym, "") } }
impl<'a> Knopf<'a> {
    pub fn haupt(mut self) -> Self { self.art = Art::Haupt; self }
    pub fn still(mut self) -> Self { self.art = Art::Still; self }
    pub fn weg(mut self) -> Self { self.art = Art::Weg; self }
    pub fn an(mut self, an: bool) -> Self { self.an = an; self }
    pub fn aus(mut self, aus: bool) -> Self { self.aus = aus; self }
    pub fn titel(mut self, t: &'a str) -> Self { self.titel = t; self }
    pub fn breit(mut self, b: f32) -> Self { self.breit = Some(b); self }
    pub fn links(mut self) -> Self { self.links = true; self }
    pub fn klein(mut self) -> Self { self.hoch = 26.0; self.g = 12.5; if self.text.is_empty() { self.breit = Some(26.0) } self }
    pub fn zahl(mut self, n: usize) -> Self { self.zahl = Some(n); self }
    pub fn claude(mut self) -> Self { self.sym_akzent = true; self }
    pub fn dahinter(mut self) -> Self { self.dahinter = true; self }
    pub fn teil(mut self, rechts: bool) -> Self { self.teil = Some(rechts); self }
    pub fn fett(mut self) -> Self { self.fett = true; self }
    /// Breite eines Knopfs mit Symbol und Text, bevor er gezeigt wird
    pub fn misst(&self, ui: &Ui) -> f32 { let s = if self.art == Art::Haupt || self.fett { dick(self.g) } else { normal(self.g) }; ui.painter().layout_no_wrap(self.text.to_owned(), s, Color32::WHITE).size().x + 22.0 + if self.sym.is_some() { 24.0 } else { 0.0 } }
    pub fn zeig(self, ui: &mut Ui) -> Response {
        let f = farben(ui.ctx());
        let schrift = if self.art == Art::Haupt || self.fett { dick(self.g) } else { normal(self.g) };
        let farbe = match self.art { Art::Haupt => f.auf, Art::Weg => f.rot, _ => f.tinte };
        let sg = if self.hoch < 30.0 { 15.0 } else { 18.0 };
        let (sb, rand) = (if self.sym.is_some() { sg } else { 0.0 }, 11.0);
        let luecke = if self.sym.is_some() && !self.text.is_empty() { 6.0 } else { 0.0 };
        let zahl = self.zahl.map(|n| ui.painter().layout_no_wrap(n.to_string(), normal(12.5), f.leise));
        let zb = zahl.as_ref().map_or(0.0, |z| z.size().x + 8.0);
        let platz = self.breit.unwrap_or(f32::INFINITY) - 2.0 * rand - sb - luecke - zb;
        let mut job = text::LayoutJob::simple_singleline(self.text.to_owned(), schrift, farbe);
        job.wrap = text::TextWrapping::truncate_at_width(platz.max(0.0));
        let gal = ui.painter().layout_job(job);
        let b = self.breit.unwrap_or(gal.size().x + 2.0 * rand + sb + luecke + zb);
        let (r, antwort) = ui.allocate_exact_size(vec2(b, self.hoch), if self.aus { Sense::hover() } else { Sense::click() });
        if ui.is_rect_visible(r) {
            let ueber = antwort.hovered() && !self.aus;
            let (mut grund, mut kante) = match self.art { Art::Haupt => (f.akzent, f.akzent), Art::Still => (Color32::TRANSPARENT, Color32::TRANSPARENT), _ => (f.feld, f.linie) };
            if ueber { if self.art == Art::Still { grund = f.hauch } else if self.art != Art::Haupt { kante = f.leise } }
            if self.an { grund = f.hauch; kante = f.akzent }
            let r2 = if antwort.is_pointer_button_down_on() { r.translate(vec2(0.0, 1.0)) } else { r };
            let p = if self.aus { ui.painter().clone().with_clip_rect(ui.clip_rect()) } else { ui.painter().clone() };
            let mut p = p; if self.aus { p.set_opacity(0.4) }
            // Hälften eines geteilten Knopfs malen nur den Schimmer unter der Maus, Grund und Rand kommen vom Ganzen
            if let Some(rechts) = self.teil { if ueber { let e = if rechts { CornerRadius { nw: 0, sw: 0, ne: 8, se: 8 } } else { CornerRadius { nw: 8, sw: 8, ne: 0, se: 0 } }; p.rect_filled(r, e, farbe.gamma_multiply(0.13)); } } else { p.rect(r2.shrink(0.5), 8.0, grund, Stroke::new(1.0, kante), StrokeKind::Middle); }
            if antwort.has_focus() { p.rect_stroke(r2.expand(1.0), 9.0, Stroke::new(2.0, f.akzent), StrokeKind::Outside); }
            let inhalt = sb + luecke + gal.size().x;
            let mut x = if self.links || self.zahl.is_some() { r2.left() + rand } else { r2.center().x - inhalt / 2.0 };
            if let (Some(s), true) = (self.sym, self.dahinter) { symbole::male(&p, s, Rect::from_center_size(pos2(x + gal.size().x + luecke + sg / 2.0, r2.center().y), Vec2::splat(sg)), farbe) } else if let Some(s) = self.sym { symbole::male(&p, s, Rect::from_center_size(pos2(x + sg / 2.0, r2.center().y), Vec2::splat(sg)), if self.sym_akzent && self.art != Art::Haupt { f.akzent } else { farbe }); x += sb + luecke }
            p.galley(pos2(x, r2.center().y - gal.size().y / 2.0), gal, farbe);
            if let Some(z) = zahl { p.galley(pos2(r2.right() - rand - z.size().x, r2.center().y - z.size().y / 2.0), z, f.leise); }
        }
        let name = if self.text.is_empty() { self.titel } else { self.text };
        crate::testzugang::merke(ui, name, r);
        antwort.widget_info(|| WidgetInfo::labeled(Role::Button, !self.aus, name));
        let antwort = if self.aus { antwort } else { antwort.on_hover_cursor(CursorIcon::PointingHand) };
        if self.titel.is_empty() { antwort } else { antwort.on_hover_text(self.titel) }
    }
}

pub fn text(ui: &mut Ui, t: impl Into<String>, schrift: FontId, farbe: Color32) -> Response { ui.add(Label::new(RichText::new(t).font(schrift).color(farbe)).wrap()) }
pub fn leise(ui: &mut Ui, t: impl Into<String>) -> Response { let f = farben(ui.ctx()); text(ui, t, normal(12.5), f.leise) }
pub fn h1(ui: &mut Ui, t: impl Into<String>) -> Response { let f = farben(ui.ctx()); text(ui, t, serifen(20.0), f.tinte) }
pub fn h2(ui: &mut Ui, t: impl Into<String>) -> Response { let f = farben(ui.ctx()); text(ui, t, serifen(17.0), f.tinte) }
pub fn h3(ui: &mut Ui, t: impl Into<String>) -> Response { let f = farben(ui.ctx()); text(ui, t, dick(13.0), f.leise) }
/// Text in einer Zeile, am Ende mit … gekürzt
pub fn kurz(ui: &mut Ui, t: &str, schrift: FontId, farbe: Color32) -> Response { ui.add(Label::new(RichText::new(t).font(schrift).color(farbe)).truncate()) }
pub fn chip(ui: &mut Ui, t: &str) {
    let f = farben(ui.ctx());
    Frame::new().fill(f.hauch).corner_radius(20.0).inner_margin(Margin::symmetric(8, 1)).show(ui, |ui| kurz(ui, t, normal(12.0), f.tinte));
}
pub fn strich(ui: &mut Ui) { let f = farben(ui.ctx()); let (r, _) = ui.allocate_exact_size(vec2(ui.available_width(), 1.0), Sense::hover()); ui.painter().rect_filled(r, 0.0, f.linie); }
pub fn eingabe<'t>(wert: &'t mut String, hinweis: &str) -> TextEdit<'t> { TextEdit::singleline(wert).hint_text(hinweis.to_owned()).margin(Margin::symmetric(8, 6)) }
/// Zeile, deren Inhalt rechts beginnt
pub fn rechts<R>(ui: &mut Ui, f: impl FnOnce(&mut Ui) -> R) -> R { ui.with_layout(Layout::right_to_left(Align::Center), f).inner }
pub fn rechts_oben<R>(ui: &mut Ui, f: impl FnOnce(&mut Ui) -> R) -> R { ui.with_layout(Layout::right_to_left(Align::Min), f).inner }
pub fn kasten(f: &Farben) -> Frame { Frame::new().fill(f.feld).stroke(Stroke::new(1.0, f.linie)).corner_radius(8.0).inner_margin(12.0) }
