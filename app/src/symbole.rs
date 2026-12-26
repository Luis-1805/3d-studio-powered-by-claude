//! Symbole: SVG-Pfade auf einem Feld von 24 × 24, als Linienzüge gezeichnet
use eframe::egui::*;
use std::{cell::RefCell, collections::HashMap, f32::consts::PI, rc::Rc};

macro_rules! sym { ($($n:ident = $d:literal;)*) => { $(pub const $n: &str = $d;)* } }
sym! {
    ZURUECK = "M15 5l-7 7 7 7"; RUECK = "M9 8H4V3M4 8c4-5 16-4 16 5s-10 9-13 5"; VOR = "M15 8h5V3M20 8c-4-5-16-4-16 5s10 9 13 5"; PLUS = "M12 5v14M5 12h14";
    AUGE = "M2 12c5-9 15-9 20 0-5 9-15 9-20 0M12 9a3 3 0 100 6 3 3 0 000-6"; ZU = "M3 12c5 6 13 6 18 0M6 16l-2 2M18 16l2 2M12 17v3"; X = "M6 6l12 12M18 6L6 18";
    STERN = "M12 3l2.7 6 6.3.700-4.7 4.3 1.3 6.5L12 17l-5.6 3.5 1.3-6.5L3 9.7 9.3 9z"; MEHR = "M5 12h.01M12 12h.01M19 12h.01"; PRUEFEN = "M4 12l5 5L20 6";
    DRUCK = "M4 20h16M7 20V9h10v11M12 9V5M9 5h6"; LUPE = "M11 4a7 7 0 100 14 7 7 0 000-14M16 16l5 5"; ORDNER = "M3 6h6l2 3h10v10H3z"; UHR = "M12 3a9 9 0 100 18 9 9 0 000-18M12 7v5l3 2";
    MASS = "M3 15L15 3l6 6L9 21zM7 11l2 2M10 8l3 3M13 5l2 2"; SCHNITT = "M3 12h18M6 9V4h12v5M6 15v5h12v-5"; GANZ = "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5";
    KOPIE = "M8 8h12v12H8zM16 8V4H4v12h4"; WEG = "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"; PFEIL = "M8 10l4 4 4-4"; STIFT = "M4 20l3-1L19 7l-2-2L5 17zM14 8l2 2";
    DOKU = "M6 3h9l4 4v14H6zM9 12h7M9 16h7"; BILD = "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4"; SPULE = "M12 3a9 9 0 100 18 9 9 0 000-18M12 9a3 3 0 100 6 3 3 0 000-6";
    QUADER = "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9";
    NEU = "M20 12a8 8 0 11-2.3-5.7M20 4v5h-5"; WEITER = "M5 12h14M13 6l6 6-6 6"; HAUS = "M4 11l8-7 8 7M6 10v10h12V10"; RAUS = "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"; PFEIL_LINKS = "M19 12H5M11 6l-6 6 6 6";
    NETZ = "M12 3a9 9 0 100 18 9 9 0 000-18M3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18"; FUNKEL = "M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z"; REGLER = "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4";
}

/// Zahlen eines Pfades; Bogen-Schalter (0/1) dürfen direkt aneinander stehen
struct Leser<'a> { s: &'a [u8], i: usize }
impl Leser<'_> {
    fn weiter(&mut self) { while self.s.get(self.i).is_some_and(|c| matches!(c, b' ' | b',' | b'\n')) { self.i += 1 } }
    fn zahl(&mut self) -> Option<f32> {
        self.weiter(); let a = self.i; let mut punkt = false;
        if matches!(self.s.get(self.i), Some(b'-' | b'+')) { self.i += 1 }
        while let Some(c) = self.s.get(self.i) { match c { b'0'..=b'9' => {} b'.' if !punkt => punkt = true, _ => break } self.i += 1 }
        std::str::from_utf8(&self.s[a..self.i]).ok()?.parse().ok()
    }
    fn schalter(&mut self) -> Option<bool> { self.weiter(); let c = *self.s.get(self.i)?; self.i += 1; Some(c == b'1') }
}
fn bogen(o: &mut Vec<Pos2>, a: Pos2, (rx, ry): (f32, f32), gross: bool, rum: bool, b: Pos2) {
    let (dx, dy) = ((a.x - b.x) / 2.0, (a.y - b.y) / 2.0); if dx == 0.0 && dy == 0.0 { return }
    let l = (dx * dx / (rx * rx) + dy * dy / (ry * ry)).sqrt().max(1.0); let (rx, ry) = (rx * l, ry * l);
    let q = ((rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx) / (rx * rx * dy * dy + ry * ry * dx * dx)).max(0.0).sqrt() * if gross == rum { -1.0 } else { 1.0 };
    let (cx, cy) = (q * rx * dy / ry, -q * ry * dx / rx); let m = pos2(cx + (a.x + b.x) / 2.0, cy + (a.y + b.y) / 2.0);
    let w = |x: f32, y: f32| (y / ry).atan2(x / rx); let w0 = w(dx - cx, dy - cy); let mut d = w(-dx - cx, -dy - cy) - w0;
    if rum && d < 0.0 { d += 2.0 * PI } if !rum && d > 0.0 { d -= 2.0 * PI }
    let n = (d.abs() * 6.0).ceil().max(2.0) as usize; for i in 1..=n { let t = w0 + d * i as f32 / n as f32; o.push(pos2(m.x + rx * t.cos(), m.y + ry * t.sin())) }
}
/// Pfad zu Linienzügen
pub fn zerlege(d: &str) -> Vec<Vec<Pos2>> {
    let mut l = Leser { s: d.as_bytes(), i: 0 }; let (mut zuege, mut z): (Vec<Vec<Pos2>>, Vec<Pos2>) = (vec![], vec![]);
    let (mut p, mut start, mut griff, mut b) = (Pos2::ZERO, Pos2::ZERO, Pos2::ZERO, b'M');
    loop {
        l.weiter(); let Some(&c) = l.s.get(l.i) else { break };
        if c.is_ascii_alphabetic() { b = c; l.i += 1 }
        let rel = b.is_ascii_lowercase(); let von = if rel { p.to_vec2() } else { Vec2::ZERO };
        macro_rules! pt { () => { match (l.zahl(), l.zahl()) { (Some(x), Some(y)) => pos2(x, y) + von, _ => break } } }
        let mut gz = false;
        match b.to_ascii_uppercase() {
            b'M' => { if z.len() > 1 { zuege.push(std::mem::take(&mut z)) } z.clear(); p = pt!(); start = p; z.push(p); b = if rel { b'l' } else { b'L' } }
            b'L' => { p = pt!(); z.push(p) }
            b'H' => { let Some(x) = l.zahl() else { break }; p.x = x + von.x; z.push(p) }
            b'V' => { let Some(y) = l.zahl() else { break }; p.y = y + von.y; z.push(p) }
            k @ (b'C' | b'S') => {
                let g1 = if k == b'C' { pt!() } else { p + (p - griff) }; let (g2, e) = (pt!(), pt!());
                for i in 1..=12 { let t = i as f32 / 12.0; let u = 1.0 - t; z.push((p.to_vec2() * u * u * u + g1.to_vec2() * 3.0 * u * u * t + g2.to_vec2() * 3.0 * u * t * t + e.to_vec2() * t * t * t).to_pos2()) }
                p = e; griff = g2; gz = true
            }
            b'A' => { let (Some(rx), Some(ry), Some(_), Some(g), Some(r)) = (l.zahl(), l.zahl(), l.zahl(), l.schalter(), l.schalter()) else { break }; let e = pt!(); bogen(&mut z, p, (rx, ry), g, r, e); p = e }
            b'Z' => { p = start; z.push(p); zuege.push(std::mem::take(&mut z)); z.push(p); }
            _ => break,
        }
        if !gz { griff = p }
    }
    if z.len() > 1 { zuege.push(z) }
    zuege
}
thread_local!(static MERK: RefCell<HashMap<String, Rc<Vec<Vec<Pos2>>>>> = RefCell::default());
/// Das Claude-Logo ist eine Fläche statt einer Linie. Die App zeichnet es selbst (logo.rs), der Installer braucht es nicht
pub const CLAUDE: &str = FUNKEL;
pub fn male(p: &Painter, d: &str, r: Rect, farbe: Color32) { male_dick(p, d, r, farbe, 1.7) }
pub fn male_dick(p: &Painter, d: &str, r: Rect, farbe: Color32, dick: f32) {
    let z = MERK.with(|m| m.borrow_mut().entry(d.to_owned()).or_insert_with(|| Rc::new(zerlege(d))).clone());
    let (s, b) = (r.width() / 24.0, dick * r.width() / 24.0);
    for l in z.iter() {
        let v: Vec<Pos2> = l.iter().map(|q| r.min + q.to_vec2() * s).collect();
        let lang: f32 = v.windows(2).map(|w| w[0].distance(w[1])).sum();
        if lang < b { p.circle_filled(v[0], b * 0.75, farbe); continue }        // „…“ besteht aus Punkten
        for e in [v[0], v[v.len() - 1]] { p.circle_filled(e, b / 2.0, farbe); }
        p.add(Shape::line(v, Stroke::new(b, farbe)));
    }
}
#[cfg(test)]
mod test {
    #[test] fn pfade() {
        let k = super::zerlege(super::UHR); assert_eq!(k.len(), 2);
        assert!(k[0].iter().all(|p| ((p.x - 12.0).hypot(p.y - 12.0) - 9.0).abs() < 0.05), "Kreis"); assert!(k[0].iter().any(|p| p.x > 20.9) && k[0].iter().any(|p| p.x < 3.1));
        let s = super::zerlege(super::STERN); assert_eq!(s.len(), 1); assert_eq!(s[0].first(), s[0].last());
    }
}
