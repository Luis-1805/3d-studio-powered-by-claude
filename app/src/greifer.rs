//! Greifer im 3D-Bild: Pfeile zum Schieben (1 mm), Ringe zum Drehen (15°), dazu der halb durchsichtige Körper des gewählten Schritts
use texte::f;
use crate::{ansicht::Ansicht, messen, netz, stil::WAHL};
use eframe::egui::*;
use glam::{vec3, Mat3, Vec3};
use serde_json::Value;
const FARBE: [Color32; 3] = [Color32::from_rgb(0xe5, 0x48, 0x3a), Color32::from_rgb(0x4c, 0xa8, 0x4c), Color32::from_rgb(0x3f, 0x7f, 0xe0)];
#[derive(Clone, Copy, PartialEq, Debug)] pub enum Teil { Achse(usize), Ebene(usize), Ring(usize) }
struct Zug { teil: Teil, start: Vec3, start_dreh: Mat3, griff: Vec3 }
pub struct Greifer { pub lage: Vec3, pub dreh: Mat3, dreiecke: Vec<Vec3>, minus: bool, zug: Option<Zug>, ueber: Option<Teil> }
const RAUM: [Vec3; 3] = [Vec3::X, Vec3::Y, Vec3::Z];
impl Greifer {
    pub fn aus(g: &Value) -> Option<Self> { if !g["lage"].is_array() { return None } let r = &g["rot"]; Some(Self { lage: netz::v3(&g["lage"]), dreh: messen::drehung([0, 1, 2].map(|i| r[i].as_f64().unwrap_or(0.0))), dreiecke: if g["pos"].is_string() { netz::f32s(&g["pos"]).chunks_exact(3).map(|p| vec3(p[0], p[1], p[2])).collect() } else { vec![] }, minus: g["op"] == "minus", zug: None, ueber: None }) }
    pub fn zieht(&self) -> bool { self.zug.is_some() }
    pub fn hervor(&self) -> Option<(Vec<Vec3>, Color32, f32, bool)> { (!self.dreiecke.is_empty()).then(|| (self.dreiecke.iter().map(|p| self.lage + self.dreh * *p).collect(), if self.minus { Color32::from_rgb(0xd0, 0x45, 0x2c) } else { WAHL }, if self.minus { 0.35 } else { 0.16 }, self.minus)) }
    fn ring(&self, i: usize, l: f32) -> Vec<Vec3> { let (u, v) = (RAUM[(i + 1) % 3], RAUM[(i + 2) % 3]); (0..=64).map(|k| { let t = k as f32 / 64.0 * std::f32::consts::TAU; self.lage + (u * t.cos() + v * t.sin()) * l }).collect() }
    fn ecken(&self, i: usize, l: f32) -> [Vec3; 4] { let (u, v) = (RAUM[(i + 1) % 3] * l, RAUM[(i + 2) % 3] * l); [u * 0.28 + v * 0.28, u * 0.5 + v * 0.28, u * 0.5 + v * 0.5, u * 0.28 + v * 0.5].map(|p| self.lage + p) }
}
fn auf_achse(o: Vec3, d: Vec3, p: Vec3, a: Vec3) -> Option<Vec3> { let b = a.dot(d); let n = 1.0 - b * b; if n < 1e-4 { return None } let r = o - p; Some(p + a * ((r.dot(a) - b * r.dot(d)) / n)) }
fn auf_ebene(o: Vec3, d: Vec3, p: Vec3, n: Vec3) -> Option<Vec3> { let q = d.dot(n); if q.abs() < 1e-3 { return None } let t = (p - o).dot(n) / q; Some(o + d * t) }
fn abstand(p: Pos2, l: &[Pos2]) -> f32 { l.windows(2).map(|w| { let b = w[1] - w[0]; let t = ((p - w[0]).dot(b) / b.length_sq().max(1e-6)).clamp(0.0, 1.0); p.distance(w[0] + b * t) }).fold(f32::MAX, f32::min) }
/// Bedienen und zeichnen. Liefert beim Loslassen (Verschiebung, neue Winkel)
pub fn bediene(a: &Ansicht, g: &mut Greifer, ui: &Ui, r: &Response, dreh: bool) -> Option<(Vec3, Option<[f64; 3]>)> {
    let l = a.pro_pixel(g.lage) * 92.0; let schirm = |v: &[Vec3]| -> Vec<Pos2> { v.iter().filter_map(|p| a.auf_schirm(*p)).collect() };
    let punkt = |g: &Greifer, t: Teil, p: Pos2| { let (o, d) = a.strahl(p); match t { Teil::Achse(i) => auf_achse(o, d, g.lage, RAUM[i]), Teil::Ebene(i) | Teil::Ring(i) => auf_ebene(o, d, g.lage, RAUM[i]) } };
    let finde = |g: &Greifer, p: Pos2| -> Option<Teil> { let mut b: Option<(f32, Teil)> = None; for i in 0..3 { let mut pruef = |d: f32, t: Teil| if d < 9.0 && b.is_none_or(|b| d < b.0) { b = Some((d, t)) }; if dreh { pruef(abstand(p, &schirm(&g.ring(i, l))), Teil::Ring(i)) } else { pruef(abstand(p, &schirm(&[g.lage + RAUM[i] * l * 0.12, g.lage + RAUM[i] * l * 1.08])), Teil::Achse(i)); let q = schirm(&g.ecken(i, l)); if q.len() == 4 { let m = pos2(q.iter().map(|p| p.x).sum::<f32>() / 4.0, q.iter().map(|p| p.y).sum::<f32>() / 4.0); let w = q.iter().map(|q| q.distance(m)).fold(0.0, f32::max); if w > 5.0 && p.distance(m) < w * 0.8 { pruef(4.0, Teil::Ebene(i)) } } } } b.map(|b| b.1) };
    let mut fertig = None; let (maus, ab, druck) = ui.input(|i| (i.pointer.latest_pos(), i.pointer.press_origin(), i.pointer.primary_down()));
    if g.zug.is_none() { g.ueber = maus.filter(|p| r.contains_pointer() && a.flaeche.contains(*p)).and_then(|p| finde(g, p)); if r.drag_started_by(PointerButton::Primary) { if let Some((t, p)) = ab.and_then(|p| finde(g, p).and_then(|t| punkt(g, t, p).map(|q| (t, q)))) { g.zug = Some(Zug { teil: t, start: g.lage, start_dreh: g.dreh, griff: p }) } } }
    if let Some(z) = &g.zug {
        g.ueber = Some(z.teil); let (start, sd, griff, teil) = (z.start, z.start_dreh, z.griff, z.teil); let jetzt = Greifer { lage: start, dreh: sd, dreiecke: vec![], minus: false, zug: None, ueber: None };
        if let Some(q) = maus.and_then(|p| punkt(&jetzt, teil, p)) { match teil {
            Teil::Achse(i) => { let mut n = start; n[i] = (start[i] + (q - griff)[i]).round(); g.lage = n }
            Teil::Ebene(i) => { let mut n = start; for k in [(i + 1) % 3, (i + 2) % 3] { n[k] = (start[k] + (q - griff)[k]).round() } g.lage = n }
            Teil::Ring(i) => { let (u, v) = (griff - start, q - start); if u.length() > 1e-4 && v.length() > 1e-4 { let w = u.cross(v).dot(RAUM[i]).atan2(u.dot(v)); let s = (w.to_degrees() / 15.0).round() * 15.0; g.dreh = Mat3::from_axis_angle(RAUM[i], s.to_radians()) * sd } }
        } }
        if !druck { fertig = Some((g.lage - start, matches!(teil, Teil::Ring(_)).then(|| messen::aus_matrix(g.dreh)))); g.zug = None } ui.ctx().request_repaint();
    }
    let p = ui.painter().with_clip_rect(a.flaeche); let zeigt = |t: Teil| g.zug.as_ref().is_none_or(|z| z.teil == t); let farbe = |t: Teil, i: usize| if g.ueber == Some(t) { Color32::from_rgb(0xff, 0xd2, 0x3e) } else { FARBE[i] };
    if dreh { for i in 0..3 { let t = Teil::Ring(i); if zeigt(t) { p.add(Shape::line(schirm(&g.ring(i, l)), Stroke::new(3.0, farbe(t, i)))); } } } else { for i in 0..3 {
        let t = Teil::Ebene(i); if zeigt(t) { let q = schirm(&g.ecken(i, l)); if q.len() == 4 { p.add(Shape::convex_polygon(q, farbe(t, i).gamma_multiply(0.45), Stroke::NONE)); } }
        let t = Teil::Achse(i); if zeigt(t) { if let (Some(o), Some(e)) = (a.auf_schirm(g.lage), a.auf_schirm(g.lage + RAUM[i] * l)) { let v = e - o; if v.length() > 8.0 { let u = v.normalized(); let q = vec2(-u.y, u.x); let c = farbe(t, i); p.line_segment([o, e - u * 8.0], Stroke::new(3.0, c)); p.add(Shape::convex_polygon(vec![e + u * 6.0, e - u * 9.0 + q * 6.0, e - u * 9.0 - q * 6.0], c, Stroke::NONE)); } } }
    } if let Some(o) = a.auf_schirm(g.lage) { p.circle_filled(o, 4.0, Color32::WHITE); } }
    if let (Some(z), Some(m)) = (&g.zug, maus) { let d = g.lage - z.start; let t = match z.teil { Teil::Ring(_) => { let w = messen::aus_matrix(g.dreh); format!("{}° {}° {}°", crate::de(w[0], 1), crate::de(w[1], 1), crate::de(w[2], 1)) } _ => ["x", "y", "z"].iter().enumerate().filter(|(i, _)| d[*i].abs() > 1e-6).map(|(i, n)| f!("{n} {}{} mm", if d[i] > 0.0 { "+" } else { "" }, crate::de(d[i] as f64, 2))).collect::<Vec<_>>().join("  ") }; if !t.is_empty() { a.schild(ui, m - vec2(0.0, 18.0), &t) } }
    fertig
}
