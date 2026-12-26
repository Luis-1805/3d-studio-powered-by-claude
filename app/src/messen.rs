//! Messen von Fläche zu Fläche wie in Bambu Studio: Flächen erkennen (auch in Netzen), Abstand und Winkel
use crate::{ansicht::{Treffer, Was}, de, netz::*};
use glam::{Mat3, Vec3};
use std::{collections::{HashMap, HashSet}, hash::{BuildHasherDefault, Hasher}, sync::Arc};
#[derive(Default)] pub struct Mische(u64);
impl Hasher for Mische { fn finish(&self) -> u64 { self.0 ^ self.0 >> 29 } fn write(&mut self, b: &[u8]) { for x in b { self.write_u64(*x as u64) } } fn write_u32(&mut self, x: u32) { self.write_u64(x as u64) } fn write_i32(&mut self, x: i32) { self.write_u64(x as u32 as u64) } fn write_u64(&mut self, x: u64) { self.0 = (self.0.rotate_left(5) ^ x).wrapping_mul(0x517c_c1b7_2722_0a95) } }
type Tafel<K, V> = HashMap<K, V, BuildHasherDefault<Mische>>;
/// Nachbardreiecke je Seite, einmal je Netz
pub struct Nachbarn { nach: Vec<u32>, n: Vec<Vec3> }
impl Nachbarn {
    pub fn neu(z: &Netz) -> Self {
        let anz = z.dreiecke(); let mut t: Tafel<[i32; 3], u32> = Tafel::with_capacity_and_hasher(anz / 2 + 8, Default::default()); let r = |x: f32| (x * 1e4).round() as i32; let w: Vec<u32> = z.ecken.iter().map(|e| { let l = t.len() as u32; *t.entry([r(e[0]), r(e[1]), r(e[2])]).or_insert(l) }).collect();
        let mut nach = vec![u32::MAX; anz * 3]; let mut k: Tafel<[u32; 2], u32> = Tafel::with_capacity_and_hasher(anz * 3 / 2 + 8, Default::default());
        for f in 0..anz { for j in 0..3 { let (p, q) = (w[f * 3 + j], w[f * 3 + (j + 1) % 3]); if p == q { continue } let s = [p.min(q), p.max(q)]; let i = (f * 3 + j) as u32; match k.get(&s) { None => { k.insert(s, i); } Some(&o) => if nach[o as usize] == u32::MAX && o / 3 != f as u32 { nach[i as usize] = o / 3; nach[o as usize] = f as u32 } } } }
        Self { nach, n: (0..anz).map(|i| z.normale(i)).collect() }
    }
    fn sammle(&self, start: usize, passt: impl Fn(usize, usize) -> bool, max: usize) -> HashSet<usize> { let mut da = HashSet::from([start]); let mut l = vec![start]; while let Some(f) = l.pop() { if da.len() > max { break } for j in 0..3 { let g = self.nach[f * 3 + j]; if g != u32::MAX && !da.contains(&(g as usize)) && passt(g as usize, f) { da.insert(g as usize); l.push(g as usize) } } } da }
}
#[derive(Clone)] pub enum Form { Eben { n: Vec3, schief: bool }, Rund { z: Vec3, r: f32 } }
#[derive(Clone)] pub struct Flaeche { pub form: Form, pub c: Vec3, pub p: Vec<Vec3>, pub punkt: Vec3 }
fn ecken(z: &Netz, f: impl IntoIterator<Item = usize>) -> Vec<Vec3> { f.into_iter().flat_map(|i| z.dreieck(i)).collect() }
/// Rundung in einem Netz: Alle Normalen stehen senkrecht auf einer Achse, alle Punkte liegen auf einem Kreis
fn zylinder(k: &Netz, w: &Nachbarn, f: usize) -> Option<(Flaeche, HashSet<usize>)> {
    let n0 = w.n[f]; let r = w.sammle(f, |g, h| w.n[g].dot(w.n[h]) > 0.9, 20000); if r.len() < 8 || r.len() > 20000 { return None } let (mut z, mut b) = (None, 0.3); for &g in &r { let c = n0.cross(w.n[g]); let l = c.length(); if l > b { b = l; z = Some(c / l) } } let z = z?;
    if r.iter().any(|&g| z.dot(w.n[g]).abs() > 0.02) { return None } let (x, y) = (n0, z.cross(n0)); let p = ecken(k, r.iter().copied()); let o = p[0]; let mut m = [0f64; 6]; let mut q3 = [0f64; 3]; let mut u: Vec<[f64; 3]> = vec![];
    for q in &p { let d = *q - o; let (a, b, t) = (d.dot(x) as f64, d.dot(y) as f64, d.dot(z) as f64); let s = a * a + b * b; u.push([a, b, t]); m[0] += a * a; m[1] += a * b; m[2] += a; m[3] += b * b; m[4] += b; m[5] += 1.0; q3[0] += a * s; q3[1] += b * s; q3[2] += s }
    let mm = glam::DMat3::from_cols_array(&[m[0], m[1], m[2], m[1], m[3], m[4], m[2], m[4], m[5]]); if mm.determinant().abs() < 1e-9 { return None } let s = mm.inverse() * glam::DVec3::from(q3); let (cu, cv) = (s.x / 2.0, s.y / 2.0); let rad = (s.z + cu * cu + cv * cv).max(0.0).sqrt();
    let (mut l, mut h) = (f64::MAX, f64::MIN); for [a, b, t] in u { if ((a - cu).hypot(b - cv) - rad).abs() > rad * 0.01 + 0.02 { return None } l = l.min(t); h = h.max(t) }
    Some((Flaeche { form: Form::Rund { z, r: rad as f32 }, c: o + x * cu as f32 + y * cv as f32 + z * ((l + h) / 2.0) as f32, p, punkt: Vec3::ZERO }, r))
}
/// Angeklickte Stelle zu Fläche
pub fn flaeche(k: &Arc<Netz>, w: &Treffer, nb: &mut HashMap<u64, Nachbarn>) -> Option<Flaeche> {
    if w.was != Was::Flaeche { return None }
    if w.i >= 0 { let p = k.flaeche(w.i as u32); if w.info["art"] == "PLANE" { return Some(Flaeche { form: Form::Eben { n: v3(&w.info["n"]), schief: false }, c: v3(&w.info["c"]), p, punkt: w.punkt }) }
        if w.info["achse"].is_array() { let (a, z) = (v3(&w.info["achse"][0]), v3(&w.info["achse"][1])); return Some(Flaeche { form: Form::Rund { z, r: w.info["r"].as_f64().unwrap_or(0.0) as f32 }, c: a + z * (v3(&w.info["c"]) - a).dot(z), p, punkt: w.punkt }) } return Some(Flaeche { form: Form::Eben { n: w.n, schief: true }, c: w.punkt, p, punkt: w.punkt }) }
    let f = w.dreieck; let q = nb.entry(k.nr).or_insert_with(|| Nachbarn::neu(k)); if let Some((z, _)) = zylinder(k, q, f) { return Some(Flaeche { punkt: w.punkt, ..z }) }
    let n = q.n[f]; let d = n.dot(w.punkt); let l = q.sammle(f, |g, _| q.n[g].dot(n) > 0.99996 && k.dreieck(g).iter().all(|p| (p.dot(n) - d).abs() <= 0.02), usize::MAX); let p = ecken(k, l); let r = p.iter().fold(Rahmen::LEER, |r, p| r.mit(*p)); let m = r.mitte(); Some(Flaeche { form: Form::Eben { n, schief: false }, c: m - n * (m.dot(n) - d), p, punkt: w.punkt })
}
fn naechster_punkt(p: Vec3, t: &[Vec3]) -> Vec3 {
    let (a, b, c) = (t[0], t[1], t[2]); let (ab, ac, ap) = (b - a, c - a, p - a); let (d1, d2) = (ab.dot(ap), ac.dot(ap)); if d1 <= 0.0 && d2 <= 0.0 { return a } let bp = p - b; let (d3, d4) = (ab.dot(bp), ac.dot(bp)); if d3 >= 0.0 && d4 <= d3 { return b }
    let vc = d1 * d4 - d3 * d2; if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 { return a + ab * (d1 / (d1 - d3)) } let cp = p - c; let (d5, d6) = (ab.dot(cp), ac.dot(cp)); if d6 >= 0.0 && d5 <= d6 { return c } let vb = d5 * d2 - d1 * d6; if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 { return a + ac * (d2 / (d2 - d6)) }
    let va = d3 * d6 - d5 * d4; if va <= 0.0 && d4 - d3 >= 0.0 && d5 - d6 >= 0.0 { return b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6))) } let q = 1.0 / (va + vb + vc); a + ab * vb * q + ac * vc * q
}
fn kanten(p1: Vec3, q1: Vec3, p2: Vec3, q2: Vec3) -> Option<(Vec3, Vec3)> { let (d1, d2, r) = (q1 - p1, q2 - p2, p1 - p2); let (a, e, f, c, b) = (d1.dot(d1), d2.dot(d2), d2.dot(r), d1.dot(r), d1.dot(d2)); let n = a * e - b * b; if a < 1e-12 || e < 1e-12 || n < 1e-9 { return None } let (u, v) = ((b * f - c * e) / n, (a * f - b * c) / n); ((0.0..=1.0).contains(&u) && (0.0..=1.0).contains(&v)).then(|| (p1 + d1 * u, p2 + d2 * v)) }
/// Kleinster Abstand zweier Flächen: Ecken gegen Dreiecke und Kanten gegen Kanten, bei sehr feinen Netzen nur Ecken
fn naechste(a: &[Vec3], b: &[Vec3]) -> Option<(f32, Vec3, Vec3)> {
    let (n, m) = (a.len() / 3, b.len() / 3); if n * m > 400_000 || n * m == 0 { return None } let mut best = (f32::MAX, Vec3::ZERO, Vec3::ZERO); let mut merk = |p: Vec3, q: Vec3| { let d = p.distance(q); if d < best.0 { best = (d, p, q) } };
    for t in b.chunks_exact(3) { for p in a { merk(*p, naechster_punkt(*p, t)) } } for t in a.chunks_exact(3) { for p in b { merk(naechster_punkt(*p, t), *p) } }
    if n * m <= 60_000 { for s in a.chunks_exact(3) { for t in b.chunks_exact(3) { for x in 0..3 { for y in 0..3 { if let Some((p, q)) = kanten(s[x], s[(x + 1) % 3], t[y], t[(y + 1) % 3]) { merk(p, q) } } } } } } Some(best)
}
fn mm(x: f32) -> String { format!("{} mm", de(if x.abs() < 5e-4 { 0.0 } else { x as f64 }, 2)) }
fn grad(x: f32) -> String { format!("{}°", de(x as f64, if (x - x.round()).abs() < 0.05 { 0 } else { 1 })) }
/// Linie von a nach b, Hilfslinie (falls die Flächen nicht übereinander liegen) und Textzeilen
#[derive(Default)] pub struct Mass { pub linie: Option<(Vec3, Vec3)>, pub hilf: Option<(Vec3, Vec3)>, pub t: Vec<String> }
pub fn vergleiche(a: &Flaeche, b: &Flaeche) -> Mass {
    let in_f = |p: Vec3, f: &Flaeche| f.p.chunks_exact(3).any(|t| naechster_punkt(p, t).distance(p) < 0.03); let winkel = |c: f32| c.abs().min(1.0).acos().to_degrees();
    match (&a.form, &b.form) {
        (Form::Rund { z: za, r: ra }, Form::Rund { z: zb, r: rb }) => {
            let w = winkel(za.dot(*zb)); if w < 0.3 { let q = b.c + *za * (a.c - b.c).dot(*za); let d = a.c.distance(q); return Mass { linie: Some((a.c, q)), hilf: None, t: vec![format!("Achsabstand {}", mm(d)), format!("Ø {} und Ø {}{}", mm(2.0 * ra), mm(2.0 * rb), if d < 0.005 { " · gleiche Mitte" } else { "" })] } }
            let n = naechste(&a.p, &b.p); let mut t = vec![format!("Achsen im Winkel von {}", grad(w))]; if let Some(n) = n { t.push(format!("kleinster Abstand {}", mm(n.0))) } Mass { linie: n.map(|n| (n.1, n.2)), hilf: None, t }
        }
        (Form::Rund { z, r }, Form::Eben { n, .. }) | (Form::Eben { n, .. }, Form::Rund { z, r }) => {
            let (ru, e) = if matches!(a.form, Form::Rund { .. }) { (a, b) } else { (b, a) }; let s = z.dot(*n).abs().min(1.0).asin().to_degrees();
            if s < 0.3 { let h = (ru.c - e.c).dot(*n); let q = ru.c - *n * h; return Mass { linie: Some((ru.c, q)), hilf: (!in_f(q, e)).then_some((q, e.punkt)), t: vec![format!("Mitte bis Fläche {}", mm(h.abs())), format!("Ø {} · Rand bis Fläche {}", mm(2.0 * r), mm((h.abs() - r).abs()))] } }
            Mass { linie: Some((ru.c, e.punkt)), hilf: None, t: vec![if s > 89.7 { "Achse steht senkrecht auf der Fläche".into() } else { format!("Achse und Fläche im Winkel von {}", grad(s)) }, format!("Ø {}", mm(2.0 * r))] }
        }
        (Form::Eben { n: na, schief: sa }, Form::Eben { n: nb, schief: sb }) => {
            let w = winkel(na.dot(*nb)); if w < 0.15 && !sa && !sb {
                let h = (b.c - a.c).dot(*na); if h.abs() < 0.005 { return Mass { linie: Some((a.punkt, b.punkt)), hilf: None, t: vec!["Beide Flächen liegen in einer Ebene".into(), format!("Abstand {}", mm(naechste(&a.p, &b.p).map_or(a.punkt.distance(b.punkt), |n| n.0)))] } }
                let (mut p, mut q, mut hilf) = (a.punkt, a.punkt + *na * h, None); if !in_f(q, b) { let x = b.punkt - *na * h; if in_f(x, a) { p = x; q = b.punkt } else { hilf = Some((q, b.punkt)) } }
                let n = hilf.and_then(|_| naechste(&a.p, &b.p)).filter(|n| n.0 > h.abs() + 0.005); return Mass { linie: Some((p, q)), hilf, t: vec![mm(h.abs()), n.map_or("parallel".into(), |n| format!("parallel · kürzester Weg {}", mm(n.0)))] }
            }
            let n = naechste(&a.p, &b.p); let mut t = vec![format!("Winkel {}{}", grad(w), if w < 89.95 { format!(" ({})", grad(180.0 - w)) } else { String::new() })]; if let Some(n) = n { t.push(if n.0 > 0.005 { format!("kleinster Abstand {}", mm(n.0)) } else { "Flächen berühren sich".into() }) } Mass { linie: Some(n.map_or((a.punkt, b.punkt), |n| (n.1, n.2))), hilf: None, t }
        }
    }
}
pub fn einzeln(f: &Flaeche) -> String { match f.form { Form::Rund { r, .. } => format!("Ø {}", mm(2.0 * r)), Form::Eben { schief: true, .. } => "Gekrümmte Fläche, es zählt die Richtung an dieser Stelle".into(), _ => "Fläche 1 gewählt".into() } }

/// Winkel (Grad, Reihenfolge XYZ wie im Kern), damit die lokale z-Achse entlang n zeigt und y möglichst nach oben
pub fn winkel(n: Vec3) -> [f64; 3] { let z = n.normalize_or(Vec3::Z); let x = if z.z.abs() > 0.999 { Vec3::X } else { Vec3::Z.cross(z).normalize() }; aus_matrix(Mat3::from_cols(x, z.cross(x), z)) }
pub fn aus_matrix(m: Mat3) -> [f64; 3] { let m = m.as_dmat3(); let s = m.z_axis.x.clamp(-1.0, 1.0); let y = s.asin(); let (x, z) = if s.abs() < 0.999_999_9 { ((-m.z_axis.y).atan2(m.z_axis.z), (-m.y_axis.x).atan2(m.x_axis.x)) } else { (m.y_axis.z.atan2(m.y_axis.y), 0.0) }; [x, y, z].map(|w| (w.to_degrees() * 1e4).round() / 1e4 + 0.0) }
pub fn drehung(r: [f64; 3]) -> Mat3 { let r = r.map(|x| x.to_radians() as f32); Mat3::from_rotation_x(r[0]) * Mat3::from_rotation_y(r[1]) * Mat3::from_rotation_z(r[2]) }
#[cfg(test)]
mod test {
    use super::*; use glam::vec3;
    fn quad(o: Vec3, u: Vec3, v: Vec3) -> Vec<Vec3> { vec![o, o + u, o + u + v, o, o + u + v, o + v] }
    fn eben(o: Vec3, u: Vec3, v: Vec3) -> Flaeche { let c = o + (u + v) / 2.0; Flaeche { form: Form::Eben { n: u.cross(v).normalize(), schief: false }, c, p: quad(o, u, v), punkt: c } }
    #[test] fn abstaende() {
        let (x, y, z) = (Vec3::X * 10.0, Vec3::Y * 10.0, Vec3::Z * 10.0); let a = eben(Vec3::ZERO, x, y); let b = eben(vec3(0.0, 0.0, 7.5), x, y); assert_eq!(vergleiche(&a, &b).t[0], "7,5 mm"); let s = eben(vec3(30.0, 0.0, 4.0), x, y); assert!(vergleiche(&a, &s).t[1].contains("20,4 mm"), "{:?}", vergleiche(&a, &s).t); assert_eq!(vergleiche(&a, &eben(vec3(12.0, 0.0, 0.0), y, z)).t, ["Winkel 90°", "kleinster Abstand 2 mm"]);
        let r = |c: Vec3, r: f32| Flaeche { form: Form::Rund { z: Vec3::Z, r }, c, p: vec![], punkt: c }; assert_eq!(vergleiche(&r(Vec3::ZERO, 2.0), &r(vec3(3.0, 4.0, 9.0), 1.0)).t[0], "Achsabstand 5 mm"); let w = eben(vec3(8.0, -5.0, -5.0), y, z); assert_eq!(vergleiche(&w, &r(Vec3::ZERO, 2.0)).t[0], "Mitte bis Fläche 8 mm");
    }
    #[test] fn rohr_erkannt() {
        let n = 48; let p = |i: usize, h: f32| { let t = i as f32 / n as f32 * std::f32::consts::TAU; vec3(20.0 + 6.0 * t.cos(), 5.0 + 6.0 * t.sin(), h) }; let mut e = vec![]; for i in 0..n { let (a, b, c, d) = (p(i, 0.0), p(i + 1, 0.0), p(i + 1, 9.0), p(i, 9.0)); for q in [a, b, c, a, c, d] { e.push([q.x, q.y, q.z, 0.0, 0.0, 0.0]) } }
        let mut k = Netz::aus(&serde_json::Value::Null); k.ecken = e; let k = Arc::new(k); let t = Treffer { was: Was::Flaeche, koerper: "0".into(), i: -1, punkt: k.dreieck(3)[0], n: k.normale(3), dreieck: 3, info: serde_json::Value::Null }; let f = flaeche(&k, &t, &mut HashMap::new()).unwrap(); let Form::Rund { r, .. } = f.form else { panic!("nicht rund") }; assert!((r - 6.0).abs() < 0.02 && f.c.distance(vec3(20.0, 5.0, 4.5)) < 0.02);
    }
    #[test] fn winkel_hin_und_her() { for n in [Vec3::X, -Vec3::X, Vec3::Y, -Vec3::Y, Vec3::Z, -Vec3::Z, vec3(1.0, 2.0, -0.5).normalize()] { assert!((drehung(winkel(n)) * Vec3::Z).distance(n) < 1e-4, "{n}") } }
}
