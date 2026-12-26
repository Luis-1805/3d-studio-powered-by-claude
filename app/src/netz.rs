//! Körper und Netze: Daten vom Dienst einlesen, Kanten finden, Strahl schneiden
use base64::Engine;
use eframe::egui::Color32;
use glam::{vec3, Vec3};
use serde_json::Value;
use std::{collections::HashMap, sync::{atomic::{AtomicU64, Ordering}, Arc}};

fn b64(v: &Value) -> Vec<u8> { v.as_str().and_then(|s| base64::engine::general_purpose::STANDARD.decode(s).ok()).unwrap_or_default() }
pub fn f32s(v: &Value) -> Vec<f32> { b64(v).chunks_exact(4).map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]])).collect() }
fn u32s(v: &Value) -> Vec<u32> { b64(v).chunks_exact(4).map(|c| u32::from_le_bytes([c[0], c[1], c[2], c[3]])).collect() }
pub fn v3(v: &Value) -> Vec3 { vec3(v[0].as_f64().unwrap_or(0.0) as f32, v[1].as_f64().unwrap_or(0.0) as f32, v[2].as_f64().unwrap_or(0.0) as f32) }

#[derive(Clone, Copy, Debug)]
pub struct Rahmen { pub min: Vec3, pub max: Vec3 }
impl Rahmen {
    pub const LEER: Self = Self { min: Vec3::INFINITY, max: Vec3::NEG_INFINITY };
    pub fn leer(&self) -> bool { self.min.x > self.max.x }
    pub fn mit(self, p: Vec3) -> Self { Self { min: self.min.min(p), max: self.max.max(p) } }
    pub fn und(self, o: Self) -> Self { Self { min: self.min.min(o.min), max: self.max.max(o.max) } }
    pub fn mitte(&self) -> Vec3 { (self.min + self.max) / 2.0 }
    pub fn mass(&self) -> Vec3 { self.max - self.min }
}
/// Dreiecksnetz, unveränderlich. Ecken je Dreieck einzeln: Ort (3) und Normale (3)
pub struct Netz {
    pub nr: u64, pub ecken: Vec<[f32; 6]>,
    /// aufgemalte Farben: (Filament, Dreiecke), Dreiecke danach sortiert
    pub mal: Vec<(usize, usize)>,
    /// Fläche je Dreieck und Kante je Linienstück (nur bei Körpern aus dem CAD-Kern)
    pub fnr: Vec<u32>, pub flaechen: Vec<Value>, pub knr: Vec<u32>, pub kanten: Vec<Value>,
    pub linien: Vec<[f32; 3]>, pub exakt: bool,
}
static NR: AtomicU64 = AtomicU64::new(1);
impl Netz {
    pub fn aus(v: &Value) -> Self {
        let liste = |k: &str| v[k].as_array().cloned().unwrap_or_default();
        let mut ecken: Vec<[f32; 6]>; let mut linien = vec![]; let mut knr = vec![]; let exakt = v["kpos"].is_string();
        if v["vb"].is_string() {
            let (p, i) = (f32s(&v["vb"]), u32s(&v["fb"])); ecken = Vec::with_capacity(i.len());
            for t in i.chunks_exact(3) {
                let q = |k: usize| { let j = t[k] as usize * 3; vec3(p[j], p[j + 1], p[j + 2]) }; if t.iter().any(|&j| j as usize * 3 + 2 >= p.len()) { continue }
                let (a, b, c) = (q(0), q(1), q(2)); let n = (b - a).cross(c - a).normalize_or_zero(); for e in [a, b, c] { ecken.push([e.x, e.y, e.z, n.x, n.y, n.z]) }
            }
        } else { let (p, n) = (f32s(&v["pos"]), f32s(&v["nor"])); ecken = p.chunks_exact(3).zip(n.chunks_exact(3)).map(|(p, n)| [p[0], p[1], p[2], n[0], n[1], n[2]]).collect(); }
        ecken.truncate(ecken.len() / 3 * 3); let kanten = liste("kanten");
        if exakt { let (p, nr) = (f32s(&v["kpos"]), u32s(&v["knr"])); for (s, n) in p.chunks_exact(6).zip(nr) { if kanten.get(n as usize).is_none_or(|k| k["naht"] != true) { linien.push([s[0], s[1], s[2]]); linien.push([s[3], s[4], s[5]]); knr.push(n) } } }
        else if ecken.len() / 3 < 400_000 { linien = scharfe(&ecken) }
        Self { nr: NR.fetch_add(1, Ordering::Relaxed), ecken, mal: liste("mal").iter().map(|m| (m[0].as_u64().unwrap_or(0) as usize, m[1].as_u64().unwrap_or(0) as usize)).collect(), fnr: u32s(&v["fnr"]), flaechen: liste("flaechen"), knr, kanten, linien, exakt }
    }
    pub fn dreiecke(&self) -> usize { self.ecken.len() / 3 }
    pub fn dreieck(&self, i: usize) -> [Vec3; 3] { [0, 1, 2].map(|j| { let e = &self.ecken[i * 3 + j]; vec3(e[0], e[1], e[2]) }) }
    pub fn normale(&self, i: usize) -> Vec3 { let [a, b, c] = self.dreieck(i); (b - a).cross(c - a).normalize_or_zero() }
    /// Alle Dreiecke einer Fläche des CAD-Kerns
    pub fn flaeche(&self, nr: u32) -> Vec<Vec3> { self.fnr.iter().enumerate().filter(|x| *x.1 == nr).flat_map(|(i, _)| self.dreieck(i)).collect() }
    pub fn kante(&self, nr: u32) -> Vec<[Vec3; 2]> { self.knr.iter().enumerate().filter(|x| *x.1 == nr).map(|(i, _)| [Vec3::from(self.linien[i * 2]), Vec3::from(self.linien[i * 2 + 1])]).collect() }
    /// Nächster Treffer eines Strahls: (Weg, Dreieck)
    pub fn treffer(&self, o: Vec3, d: Vec3, gilt: impl Fn(Vec3) -> bool) -> Option<(f32, usize)> {
        let mut best: Option<(f32, usize)> = None;
        for (i, t) in self.ecken.chunks_exact(3).enumerate() {
            let a = vec3(t[0][0], t[0][1], t[0][2]); let (e1, e2) = (vec3(t[1][0], t[1][1], t[1][2]) - a, vec3(t[2][0], t[2][1], t[2][2]) - a);
            let p = d.cross(e2); let det = e1.dot(p); if det < 1e-12 { continue }       // nur Vorderseiten
            let s = o - a; let u = s.dot(p); if u < 0.0 || u > det { continue }
            let q = s.cross(e1); let v = d.dot(q); if v < 0.0 || u + v > det { continue }
            let w = e2.dot(q) / det; if w > 0.0 && best.is_none_or(|b| w < b.0) && gilt(o + d * w) { best = Some((w, i)) }
        }
        best
    }
}
/// Kanten, an denen sich die Richtung um mehr als 28° ändert, dazu offene Ränder
fn scharfe(e: &[[f32; 6]]) -> Vec<[f32; 3]> {
    type P = [i32; 3]; let k = |v: &[f32; 6]| -> P { [0, 1, 2].map(|i| (v[i] * 1e4).round() as i32) };
    let mut m: HashMap<(P, P), Option<(Vec3, [[f32; 3]; 2])>> = HashMap::with_capacity(e.len()); let mut aus = vec![]; let grenze = 28f32.to_radians().cos();
    for t in e.chunks_exact(3) {
        let q = |j: usize| vec3(t[j][0], t[j][1], t[j][2]); let n = (q(1) - q(0)).cross(q(2) - q(0)).normalize_or_zero(); if n == Vec3::ZERO { continue }
        for j in 0..3 {
            let (a, b) = (&t[j], &t[(j + 1) % 3]); let (x, y) = (k(a), k(b)); if x == y { continue } let s = if x < y { (x, y) } else { (y, x) };
            match m.get_mut(&s) { Some(o) => if let Some((n0, l)) = o.take() { if n0.dot(n) <= grenze { aus.extend(l) } }, None => { m.insert(s, Some((n, [[a[0], a[1], a[2]], [b[0], b[1], b[2]]]))); } }
        }
    }
    aus.extend(m.into_values().flatten().flat_map(|x| x.1)); aus
}
#[derive(Clone)]
pub struct Koerper { pub id: String, pub key: String, pub name: String, pub netz: Arc<Netz>, pub rahmen: Rahmen, pub farbe: Color32, pub deckkraft: f32, pub palette: Vec<Color32>, pub sichtbar: bool, /** übrige Angaben des Dienstes ohne das Netz */ pub info: Value }
#[cfg(test)]
mod test {
    use super::*; use serde_json::json;
    fn wuerfel() -> Netz {
        let p: Vec<f32> = (0..8).flat_map(|i| [(i & 1) as f32 * 10.0, (i >> 1 & 1) as f32 * 10.0, (i >> 2 & 1) as f32 * 10.0]).collect();
        let f: [u32; 36] = [0, 2, 1, 1, 2, 3, 4, 5, 6, 5, 7, 6, 0, 1, 4, 1, 5, 4, 2, 6, 3, 3, 6, 7, 0, 4, 2, 2, 4, 6, 1, 3, 5, 3, 7, 5];
        let e = |b: Vec<u8>| base64::engine::general_purpose::STANDARD.encode(b); Netz::aus(&json!({"vb": e(p.iter().flat_map(|x| x.to_le_bytes()).collect()), "fb": e(f.iter().flat_map(|x| x.to_le_bytes()).collect())}))
    }
    #[test] fn einlesen() { let n = wuerfel(); assert_eq!(n.dreiecke(), 12); assert_eq!(n.linien.len(), 24, "zwölf Kanten, keine Diagonalen"); }
    #[test] fn strahl() { let n = wuerfel(); let (w, i) = n.treffer(vec3(5.0, 4.0, 50.0), vec3(0.0, 0.0, -1.0), |_| true).unwrap(); assert!((w - 40.0).abs() < 1e-4); assert!(n.normale(i).z > 0.99); assert!(n.treffer(vec3(15.0, 5.0, 50.0), vec3(0.0, 0.0, -1.0), |_| true).is_none()); }
}
