//! Die Rakete auf dem Druckbett: Der Installer zeichnet Schicht für Schicht das echte Netz aus `modell/rakete.py`, ganz ohne Grafikkarten-Code
use crate::fenster::{GRUND, SEITEN};
use eframe::egui::*;

pub const HOCH: f32 = 92.0; const SCHICHTEN: f32 = 46.0; const FEIN: usize = 2;
/// Blickrichtung zur Kamera, passend zur Schrägansicht in `fenster::druck`
const BLICK: [f32; 3] = [1.0, 1.0, 1.0 / 1.12];
pub struct Druckbild { p: Vec<[f32; 3]>, d: Vec<[u16; 3]>, n: Vec<[[f32; 3]; 3]>, bild: Option<(TextureHandle, (usize, usize, i32))> }
fn kreuz(a: [f32; 3], b: [f32; 3]) -> [f32; 3] { [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }
fn mal(a: [f32; 3], b: [f32; 3]) -> f32 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
fn eins(a: [f32; 3]) -> [f32; 3] { let l = mal(a, a).sqrt().max(1e-9); a.map(|x| x / l) }
fn minus(a: [f32; 3], b: [f32; 3]) -> [f32; 3] { [a[0] - b[0], a[1] - b[1], a[2] - b[2]] }
fn misch(a: Color32, b: Color32, t: f32) -> Color32 { let t = t.clamp(0.0, 1.0); let m = |x: u8, y: u8| (x as f32 + (y as f32 - x as f32) * t).round() as u8; Color32::from_rgb(m(a.r(), b.r()), m(a.g(), b.g()), m(a.b(), b.b())) }

impl Druckbild {
    pub fn neu() -> Self {
        let b = include_bytes!("../modell/rakete.netz"); let w = |i: usize| u16::from_le_bytes([b[i * 2], b[i * 2 + 1]]); let (np, nd) = (w(0) as usize, w(1) as usize);
        let p: Vec<[f32; 3]> = (0..np).map(|i| [0, 1, 2].map(|k| w(2 + i * 3 + k) as i16 as f32 / 200.0)).collect(); let d: Vec<[u16; 3]> = (0..nd).map(|i| [0, 1, 2].map(|k| w(2 + np * 3 + i * 3 + k))).collect();
        // Weiche Flächen: Normalen benachbarter Dreiecke mitteln, an echten Kanten nicht
        let fl: Vec<[f32; 3]> = d.iter().map(|t| { let [a, b, c] = t.map(|i| p[i as usize]); kreuz(minus(b, a), minus(c, a)) }).collect(); let mut an = vec![vec![]; np]; for (i, t) in d.iter().enumerate() { for &e in t { an[e as usize].push(i) } }
        let n = d.iter().enumerate().map(|(i, t)| { let ich = eins(fl[i]); t.map(|e| { let mut s = [0.0; 3]; for &j in &an[e as usize] { if mal(ich, eins(fl[j])) > 0.8 { for k in 0..3 { s[k] += fl[j][k] } } } eins(s) }) }).collect();
        Druckbild { p, d, n, bild: None }
    }
    /// Höhe der obersten fertigen Schicht in mm
    pub fn schicht(p: f32) -> f32 { (p * SCHICHTEN + 1e-3).floor() / SCHICHTEN * HOCH }
    /// Wo die Düse in dieser Schicht gerade ist: Anfang der Bahn und Düse, `u` läuft von 0 bis 1 über die ganze Schicht
    pub fn bahn(&self, z: f32, u: f32) -> Option<([f32; 2], [f32; 2])> {
        let z = z.clamp(0.05, HOCH - 0.6); let mut l = vec![];
        for t in &self.d { let q = t.map(|i| self.p[i as usize]); let mut s = vec![]; for i in 0..3 { let (a, b) = (q[i], q[(i + 1) % 3]); if (a[2] > z) != (b[2] > z) { let k = (z - a[2]) / (b[2] - a[2]); s.push([a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k]) } } if s.len() == 2 { l.push([s[0], s[1]]) } }
        let (lo, hi) = l.iter().flatten().fold((f32::MAX, f32::MIN), |a, q| (a.0.min(q[1]), a.1.max(q[1]))); if lo >= hi { return None }
        // Bahnen hin und her, nur dort, wo Material ist: (Anfang, Ende, y)
        const B: usize = 9; let mut st: Vec<(f32, f32, f32)> = vec![];
        for i in 0..B { let y = lo + (hi - lo) * (i as f32 + 0.47) / B as f32; let mut x: Vec<f32> = l.iter().filter(|s| (s[0][1] > y) != (s[1][1] > y)).map(|s| s[0][0] + (s[1][0] - s[0][0]) * (y - s[0][1]) / (s[1][1] - s[0][1])).collect(); x.sort_by(f32::total_cmp); if i % 2 == 1 { x.reverse() } st.extend(x.chunks_exact(2).map(|c| (c[0], c[1], y))) }
        let mut r = u.clamp(0.0, 1.0) * st.iter().map(|s| (s.1 - s.0).abs()).sum::<f32>();
        for (a, b, y) in &st { let w = (b - a).abs(); if r <= w { return Some(([*a, *y], [a + (b - a) * r / w.max(1e-6), *y])) } r -= w } st.last().map(|(a, b, y)| ([*a, *y], [*b, *y]))
    }
    /// Bild bis zur Höhe `z` gedruckt, der Rest als zarter Schatten. `k`: Bildpunkte je mm, `mitte`: Nullpunkt des Betts im Bild
    fn male(&self, b: usize, h: usize, k: f32, mitte: [f32; 2], z: f32) -> ColorImage {
        let mut tief = [vec![f32::MIN; b * h], vec![f32::MIN; b * h]]; let mut farbe = [vec![Color32::TRANSPARENT; b * h], vec![Color32::TRANSPARENT; b * h]]; let licht = eins([0.25, 0.75, 0.75]); let tinte = misch(SEITEN[2], GRUND, 0.35);
        for (t, n) in self.d.iter().zip(&self.n) {
            let q = t.map(|i| self.p[i as usize]); let s = q.map(|a| [mitte[0] + (a[0] - a[1]) * 0.866 * k, mitte[1] + ((a[0] + a[1]) * 0.5 - a[2] * 1.12) * k]); let fl = (s[1][0] - s[0][0]) * (s[2][1] - s[0][1]) - (s[1][1] - s[0][1]) * (s[2][0] - s[0][0]); if fl.abs() < 1e-6 { continue }
            let vorn = mal(kreuz(minus(q[1], q[0]), minus(q[2], q[0])), BLICK) > 0.0; let g = |i: usize, max: usize| { let (lo, hi) = s.iter().fold((f32::MAX, f32::MIN), |a, p| (a.0.min(p[i]), a.1.max(p[i]))); (lo.floor().max(0.0) as usize, (hi.ceil().max(0.0) as usize).min(max)) }; let ((x0, x1), (y0, y1)) = (g(0, b), g(1, h));
            for y in y0..y1 { for x in x0..x1 {
                let (px, py) = (x as f32 + 0.5, y as f32 + 0.5); let e = |a: [f32; 2], c: [f32; 2]| ((c[0] - a[0]) * (py - a[1]) - (c[1] - a[1]) * (px - a[0])) / fl; let w = [e(s[1], s[2]), e(s[2], s[0]), e(s[0], s[1])]; if w.iter().any(|v| *v < 0.0) { continue }
                let m = |f: &dyn Fn(usize) -> f32| w[0] * f(0) + w[1] * f(1) + w[2] * f(2); let hoehe = m(&|i| q[i][2]); let d = m(&|i| mal(q[i], BLICK)); let o = y * b + x;
                for lage in 0..2 { if lage == 1 && hoehe > z - 1e-3 || d <= tief[lage][o] { continue } tief[lage][o] = d;
                    // Sieht man nach dem Abschneiden eine Innenseite, blickt man auf die oberste Schicht
                    farbe[lage][o] = if !vorn { SEITEN[0] } else { let nn = eins([0, 1, 2].map(|c| m(&|i| n[i][c]))); let l = mal(nn, licht); let f = if l > 0.45 { misch(SEITEN[1], SEITEN[0], (l - 0.45) / 0.5) } else { misch(tinte, SEITEN[1], (l + 0.35) / 0.8) }; let (vor, quer) = { let (x, y) = (m(&|i| q[i][0]), m(&|i| q[i][1])); ((x + y) * 0.7071, (x - y) * 0.7071) };
                        // Das Glas im Bullauge (Maße wie in rakete.py: Höhe 53, Radius 7)
                        let glas = vor > 10.0 && vor < 18.6 && quer.hypot(hoehe - 53.0) < 7.05; let f = if glas { misch(GRUND, Color32::BLACK, if nn[0] + nn[1] > 1.2 { 0.28 } else { 0.5 }) } else { f }; let r = (hoehe * SCHICHTEN / HOCH).fract(); if r < 0.16 && !glas && nn[2] < 0.8 { misch(f, GRUND, 0.17) } else { f } };
                }
            } }
        }
        let mut aus = vec![Color32::TRANSPARENT; (b / FEIN) * (h / FEIN)];
        for (i, p) in aus.iter_mut().enumerate() { let (x, y) = (i % (b / FEIN), i / (b / FEIN)); let mut s = [0u32; 4]; for j in 0..FEIN * FEIN { let o = (y * FEIN + j / FEIN) * b + x * FEIN + j % FEIN; let c = if farbe[1][o].a() > 0 { farbe[1][o] } else if farbe[0][o].a() > 0 { farbe[0][o].gamma_multiply(0.2) } else { continue }; for (a, v) in s.iter_mut().zip(c.to_array()) { *a += v as u32 } } let t = (FEIN * FEIN) as u32; *p = Color32::from_rgba_premultiplied((s[0] / t) as u8, (s[1] / t) as u8, (s[2] / t) as u8, (s[3] / t) as u8) }
        ColorImage::new([b / FEIN, h / FEIN], aus)
    }
    /// `r`: Feld für das Bild, `mitte`: Nullpunkt des Betts, `k`: Punkte je mm
    pub fn zeig(&mut self, pa: &Painter, r: Rect, mitte: Pos2, k: f32, z: f32) {
        let s = pa.ctx().pixels_per_point(); let (b, h) = ((r.width() * s) as usize, (r.height() * s) as usize); let merk = (b, h, (z * 100.0) as i32);
        if self.bild.as_ref().is_none_or(|x| x.1 != merk) { let f = s * FEIN as f32; let i = self.male(b * FEIN, h * FEIN, k * f, [(mitte.x - r.left()) * f, (mitte.y - r.top()) * f], z); match &mut self.bild { Some(x) => { x.0.set(i, TextureOptions::LINEAR); x.1 = merk } None => self.bild = Some((pa.ctx().load_texture("rakete", i, TextureOptions::LINEAR), merk)) } }
        if let Some((t, _)) = &self.bild { pa.image(t.id(), Rect::from_min_size(r.min, vec2(b as f32 / s, h as f32 / s)), Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)), Color32::WHITE); }
    }
}
#[cfg(test)] mod test {
    use super::*;
    #[test] fn netz_und_bahn() { let d = Druckbild::neu(); assert!(d.p.iter().all(|p| p[2] >= 0.0 && p[2] <= HOCH)); assert!((d.p.iter().map(|p| p[2]).fold(0.0, f32::max) - HOCH).abs() < 0.1); for i in 0..200 { let (_, q) = d.bahn(Druckbild::schicht(i as f32 / 200.0), (i as f32 * 0.37).fract()).expect("Bahn"); assert!(q[0].abs() < 38.0 && q[1].abs() < 38.0) } }
    #[test] fn bild_waechst() { let d = Druckbild::neu(); let voll = |z| d.male(300, 400, 2.4, [150.0, 280.0], z).pixels().iter().filter(|c| c.a() == 255).count(); let n: Vec<usize> = [0.0, 20.0, 50.0, HOCH].map(voll).into(); assert!(n[0] == 0 && n[1] > n[0] && n[2] > n[1] && n[3] > n[2], "{n:?}") }
}
