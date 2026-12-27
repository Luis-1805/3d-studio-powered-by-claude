//! 3D-Ansicht: Kamera, Druckplatten, Auswahl. Zeichnen übernimmt zeichner.rs, Marken und Schilder malt egui darüber.
use texte::{f, t};
use crate::{de, greifer::{self, Greifer}, messen::{self, Flaeche, Nachbarn}, netz::*, stil::{self, WAHL}, zeichner::*};
use eframe::{egui::{self, *}, egui_glow, glow};
use glam::{vec3, Mat4, Quat, Vec3, Vec4};
use serde_json::{json, Value};
use std::{collections::HashMap, sync::{Arc, Mutex}};

const FOV: f32 = 35.0 * std::f32::consts::PI / 180.0;
#[derive(Clone, PartialEq)] pub struct Bett { pub x: f32, pub y: f32, pub z: f32, pub b: f32, pub t: f32, pub name: String, pub ecke: bool, pub zu: Option<[f32; 2]>, pub i: usize }
#[derive(Clone)] pub struct PlattenForm { flaeche: Arc<Vec<[f32; 6]>>, schrift: Vec<Schrift>, ecke: f32 }
#[derive(Clone, PartialEq, Debug)] pub enum Was { Kante, Flaeche }
#[derive(Clone, Debug)] pub struct Treffer { pub was: Was, pub koerper: String, pub i: i32, pub punkt: Vec3, pub n: Vec3, pub dreieck: usize, pub info: Value }
impl Treffer { fn gleich(&self, o: &Self) -> bool { self.koerper == o.koerper && self.was == o.was && self.i == o.i && self.i >= 0 } }

pub struct Ansicht {
    pub koerper: Vec<Koerper>, pub wahl: Vec<Treffer>, pub schweb: Option<Treffer>, pub ziel: Vec3, pub auge: Vec3, pub parallel: bool, pub betten: Vec<Bett>, pub mit_bett: bool,
    pub schnitt: Option<(usize, f32)>, pub glas: bool, pub linien: bool, pub ueberhang: bool, pub zeichner: Arc<Mutex<Option<Zeichner>>>, pub formen: HashMap<(i32, i32), Option<PlattenForm>>, pub fehlt: Vec<(i32, i32)>,
    pub flaeche: Rect, pub greifer: Option<Greifer>, pub dreh: bool, pub messen: Option<Messen>, pub mess_art: bool, pub nachbarn: HashMap<u64, Nachbarn>, pub maus: Option<Pos2>, pub linien2d: Vec<(Vec3, Vec3, Color32, f32, bool)>, pub schilder: Vec<(Vec3, String)>,
}
impl Default for Ansicht { fn default() -> Self { Self { koerper: vec![], wahl: vec![], schweb: None, ziel: Vec3::ZERO, auge: vec3(120.0, -160.0, 110.0), parallel: false, betten: vec![Bett { x: -128.0, y: -128.0, z: 0.0, b: 256.0, t: 256.0, name: String::new(), ecke: false, zu: None, i: 0 }], mit_bett: false, schnitt: None, glas: false, linien: true, ueberhang: false, zeichner: Default::default(), formen: HashMap::new(), fehlt: vec![], flaeche: Rect::from_min_size(Pos2::ZERO, vec2(800.0, 600.0)), greifer: None, dreh: false, messen: None, mess_art: false, nachbarn: HashMap::new(), maus: None, linien2d: vec![], schilder: vec![] } } }
/// Was in diesem Bild geschehen ist
#[derive(Default)] pub struct Geschehen { pub klick: Option<(Option<Treffer>, Pos2, Modifiers)>, pub doppelt: Option<Vec3>, pub zug: Option<(Vec3, Option<[f64; 3]>)> }
/// Messen: zwei Punkte (rasten an Ecken, Kantenmitten und Kreismitten ein) oder zwei Flächen
#[derive(Default)] pub struct Messen { pub flaechen: bool, punkte: Vec<Vec3>, f: Vec<Flaeche>, schweb: Option<Vec<Vec3>> }

impl Ansicht {
    pub fn setze(&mut self, k: Vec<Koerper>) { let gleich = self.koerper.len() == k.len() && self.koerper.iter().zip(&k).all(|(a, b)| a.netz.nr == b.netz.nr && a.sichtbar == b.sichtbar); self.koerper = k; self.wahl.clear(); self.schweb = None; if !gleich { self.mess_weg(); let da: Vec<u64> = self.koerper.iter().map(|k| k.netz.nr).collect(); self.nachbarn.retain(|n, _| da.contains(n)) } }
    pub fn mess_weg(&mut self) { if let Some(m) = &mut self.messen { *m = Messen { flaechen: m.flaechen, ..Default::default() } } self.linien2d.clear(); self.schilder.clear() }
    pub fn miss(&mut self, art: Option<bool>) { self.messen = art.map(|flaechen| Messen { flaechen, ..Default::default() }); self.wahl.clear(); self.schweb = None; self.mess_weg() }
    fn flaeche_von(&mut self, w: &Treffer) -> Option<Flaeche> { let n = self.koerper.iter().find(|k| k.id == w.koerper)?.netz.clone(); messen::flaeche(&n, w, &mut self.nachbarn) }
    fn messe(&mut self, w: Option<Treffer>, maus: Pos2) {
        let Some(w) = w else { return }; let Some(mut m) = self.messen.take() else { return }; let voll = m.punkte.len() >= 2 || m.f.len() >= 2; if voll { m.punkte.clear(); m.f.clear() } self.linien2d.clear(); self.schilder.clear();
        if m.flaechen {
            if let Some(f) = self.flaeche_von(&w) { m.schweb = None; m.f.push(f) }
            if m.f.len() == 1 { self.schilder.push((m.f[0].punkt, f!("{}\nJetzt die zweite Fläche anklicken", messen::einzeln(&m.f[0])))) }
            else if m.f.len() == 2 { let r = messen::vergleiche(&m.f[0], &m.f[1]); let mut o = m.f[1].punkt; if let Some((a, b)) = r.linie { o = a.lerp(b, 0.5); if a.distance(b) > 0.005 { self.linien2d.push((a, b, WAHL, 3.0, false)) } } if let Some((a, b)) = r.hilf { self.linien2d.push((a, b, Color32::from_white_alpha(180), 1.5, true)) } self.schilder.push((o, r.t.join("\n"))) }
        } else {
            let mut p = w.punkt; if w.was == Was::Kante && w.info["z"].is_array() { p = v3(&w.info["z"]) } else if let Some(k) = self.koerper.iter().find(|k| k.id == w.koerper && k.netz.exakt) {
                let mut best = 14.0; for (i, nr) in k.netz.knr.iter().enumerate() { let q = &k.netz.kanten[*nr as usize]; let mut nimm = |v: Vec3| if let Some(s) = self.auf_schirm(v) { let d = s.distance(maus); if d < best { best = d; p = v } }; if q["art"] == "LINE" { nimm(k.netz.linien[i * 2].into()); nimm(k.netz.linien[i * 2 + 1].into()); nimm(v3(&q["m"])) } } }
            m.punkte.push(p); if let [a, b] = m.punkte[..] { let d = (b - a).as_dvec3(); self.linien2d.push((a, b, WAHL, 3.0, false)); self.schilder.push((a.lerp(b, 0.5), f!("{} mm   (x {} · y {} · z {})", de(d.length(), 2), de(d.x.abs(), 2), de(d.y.abs(), 2), de(d.z.abs(), 2)))) } else { self.linien2d.push((p, p, WAHL, 3.0, false)) }
        }
        self.messen = Some(m)
    }
    pub fn schild(&self, ui: &Ui, q: Pos2, t: &str) { let f = stil::farben(ui.ctx()); let p = ui.painter().with_clip_rect(self.flaeche); let mut job = text::LayoutJob::simple(t.to_owned(), stil::normal(13.0), f.flaeche, f32::INFINITY); job.halign = Align::Center; let gal = p.layout_job(job); let k = Rect::from_center_size(q - vec2(0.0, gal.size().y * 0.5 + 9.0), gal.size() + vec2(16.0, 6.0)); p.rect_filled(k, 4.0, f.tinte); p.galley(pos2(k.center().x, k.top() + 3.0), gal, f.flaeche); }
    pub fn rahmen(&self) -> Rahmen { self.koerper.iter().filter(|k| k.sichtbar).fold(Rahmen::LEER, |r, k| r.und(k.rahmen)) }
    pub fn abstand(&self) -> f32 { self.auge.distance(self.ziel) }
    fn halb(&self) -> f32 { self.abstand() * (FOV / 2.0).tan() }
    pub fn matrizen(&self, a: f32) -> (Mat4, Mat4) {
        let d = self.abstand().max(0.01); let (nah, fern) = ((d / 500.0).max(0.05), d * 20.0 + 2000.0); let sicht = Mat4::look_at_rh(self.auge, self.ziel, Vec3::Z); let h = self.halb();
        (sicht, if self.parallel { Mat4::orthographic_rh_gl(-h * a, h * a, -h, h, -fern, fern) } else { Mat4::perspective_rh_gl(FOV, a, nah, fern) })
    }
    fn achsen(&self) -> (Vec3, Vec3, Vec3) { let v = (self.auge - self.ziel).normalize(); let r = Vec3::Z.cross(v).normalize(); (r, v.cross(r), v) }
    /// Kleinster Abstand, bei dem alles ins Bild passt. `richtung` leer: Blickrichtung bleibt
    pub fn passend(&mut self, richtung: Option<Vec3>, seite: f32) {
        let mut b = self.rahmen(); if self.mit_bett { for p in &self.betten { b = b.mit(vec3(p.x, p.y - 36.0, p.z)).mit(vec3(p.x + p.b, p.y + p.t, p.z)) } } if b.leer() { b = Rahmen { min: vec3(-60.0, -60.0, 0.0), max: vec3(60.0, 60.0, 40.0) } }
        let m = b.mitte(); let mut v = richtung.unwrap_or(self.auge - self.ziel).normalize_or(vec3(1.0, -1.4, 1.0).normalize()); if v.truncate().length() < 1e-4 { v = vec3(0.0, -1e-3, v.z).normalize() }
        let re = Vec3::Z.cross(v).normalize(); let ho = v.cross(re); let t = (FOV / 2.0).tan() * 0.9; let mut d = 8f32;
        for i in 0..8 { let c = vec3(if i & 1 > 0 { b.max.x } else { b.min.x }, if i & 2 > 0 { b.max.y } else { b.min.y }, if i & 4 > 0 { b.max.z } else { b.min.z }) - m; d = d.max(c.dot(v) + (c.dot(re).abs() / t / seite).max(c.dot(ho).abs() / t)) }
        self.ziel = m; self.auge = m + v * d;
    }
    pub fn seite(&self) -> f32 { (self.flaeche.width() / self.flaeche.height().max(1.0)).max(0.1) }
    pub fn zeig_alles(&mut self, richtung: Option<[f32; 3]>) { let s = self.seite(); self.passend(richtung.map(Vec3::from), s) }
    pub fn auf_schirm(&self, p: Vec3) -> Option<Pos2> { let (s, pr) = self.matrizen(self.seite()); let q = pr * s * p.extend(1.0); (q.w > 1e-3).then(|| self.flaeche.min + vec2((q.x / q.w + 1.0) / 2.0 * self.flaeche.width(), (1.0 - q.y / q.w) / 2.0 * self.flaeche.height())) }
    pub fn strahl(&self, p: Pos2) -> (Vec3, Vec3) {
        let (r, h, v) = self.achsen(); let (x, y) = ((p.x - self.flaeche.left()) / self.flaeche.width() * 2.0 - 1.0, 1.0 - (p.y - self.flaeche.top()) / self.flaeche.height() * 2.0);
        if self.parallel { let q = self.halb(); (self.auge + r * x * q * self.seite() + h * y * q + v * 5000.0, -v) } else { let t = (FOV / 2.0).tan(); (self.auge, (-v + r * x * t * self.seite() + h * y * t).normalize()) }
    }
    pub fn pro_pixel(&self, p: Vec3) -> f32 { 2.0 * (FOV / 2.0).tan() * if self.parallel { self.abstand() } else { self.auge.distance(p) } / self.flaeche.height().max(1.0) }
    pub fn ebene(&self) -> Option<Vec4> { self.schnitt.map(|(a, w)| { let mut n = Vec3::ZERO; n[a] = if a == 1 { 1.0 } else { -1.0 }; n.extend(if a == 1 { -w } else { w }) }) }
    /// Kante (mit 6 Bildpunkten Fang) oder Fläche unter der Maus
    pub fn finde(&self, p: Pos2, nur_flaechen: bool) -> Option<Treffer> {
        let (o, d) = self.strahl(p); let e = self.ebene(); let gilt = |q: Vec3| e.is_none_or(|e| e.truncate().dot(q) + e.w >= -1e-4);
        let f = self.koerper.iter().filter(|k| k.sichtbar && trifft_rahmen(o, d, &k.rahmen)).filter_map(|k| k.netz.treffer(o, d, gilt).map(|(w, i)| (w, i, k))).min_by(|a, b| (a.2.deckkraft < 0.95).cmp(&(b.2.deckkraft < 0.95)).then(a.0.total_cmp(&b.0)));       // Durchsichtiges fängt keine Klicks ab, hinter denen etwas Festes liegt
        if !nur_flaechen && self.linien {
            let (s, pr) = self.matrizen(self.seite()); let m = pr * s; let (mi, gr) = (self.flaeche.min, self.flaeche.size()); let ab = |q: Vec3| { let c = m * q.extend(1.0); (c.w > 1e-3).then(|| mi + vec2((c.x / c.w + 1.0) / 2.0 * gr.x, (1.0 - c.y / c.w) / 2.0 * gr.y)) };
            let mut best: Option<(f32, &Koerper, usize, Vec3)> = None;
            for k in self.koerper.iter().filter(|k| k.sichtbar && k.netz.exakt && k.deckkraft >= 0.95) { for (i, l) in k.netz.linien.chunks_exact(2).enumerate() {
                let (a, b) = (Vec3::from(l[0]), Vec3::from(l[1])); let (Some(pa), Some(pb)) = (ab(a), ab(b)) else { continue }; let ba = pb - pa; let t = ((p - pa).dot(ba) / ba.length_sq().max(1e-6)).clamp(0.0, 1.0); let w = p.distance(pa + ba * t);
                if w < 6.0 && best.is_none_or(|b| w < b.0) { let q = a + (b - a) * t; let tief = (q - o).dot(d); if gilt(q) && f.as_ref().is_none_or(|f| tief <= f.0 + self.pro_pixel(q) * 14.0) { best = Some((w, k, i, q)) } }
            } }
            if let Some((_, k, i, q)) = best { let n = k.netz.knr[i]; return Some(Treffer { was: Was::Kante, koerper: k.id.clone(), i: n as i32, punkt: q, n: Vec3::Z, dreieck: 0, info: k.netz.kanten[n as usize].clone() }) }
        }
        let (w, i, k) = f?; let punkt = o + d * w; let n = k.netz.normale(i);
        Some(match k.netz.fnr.get(i) { Some(&nr) => { let info = k.netz.flaechen.get(nr as usize).cloned().unwrap_or_default(); Treffer { was: Was::Flaeche, koerper: k.id.clone(), i: nr as i32, punkt, n: if info["art"] == "PLANE" { v3(&info["n"]) } else { n }, dreieck: i, info } } None => Treffer { was: Was::Flaeche, koerper: k.id.clone(), i: -1, punkt, n, dreieck: i, info: Value::Null } })
    }
    /// Klick ohne Messen: eine Stelle wählen, mit Umschalt/Strg oder bei Kanten desselben Körpers mehrere
    pub fn klicke(&mut self, w: Option<Treffer>, m: Modifiers) {
        let Some(w) = w else { self.wahl.clear(); return }; let mehr = m.shift || m.command; let erste = self.wahl.first().map(|e| (e.was == w.was && e.koerper == w.koerper, e.was.clone()));
        if w.was == Was::Kante && (mehr || erste.as_ref().is_some_and(|e| e.0)) || mehr && erste.is_some_and(|e| e.0) { if self.wahl.iter().any(|x| x.gleich(&w)) { self.wahl.retain(|x| !x.gleich(&w)) } else { self.wahl.retain(|x| x.was == w.was && x.koerper == w.koerper); self.wahl.push(w) } }
        else if self.wahl.len() == 1 && self.wahl[0].gleich(&w) { self.wahl.clear() } else { self.wahl = vec![w] }
    }
    pub fn szene(&self, a: f32, klein: bool) -> Szene {
        let (sicht, projektion) = self.matrizen(a); let (r, h, v) = self.achsen(); let blick = if self.parallel { -v } else { Vec3::ZERO }; let licht = ((r + h * 0.6) * self.abstand() * 0.5 + v * self.abstand()).normalize();
        let netze: Vec<_> = self.koerper.iter().filter(|k| k.sichtbar).map(|k| {
            let mut t = vec![]; let mut ab = 0; for (f, n) in &k.netz.mal { t.push((if *f > 0 { k.palette.get(f - 1).copied().unwrap_or(k.farbe) } else { k.farbe }, ab, *n)); ab += n } if t.is_empty() { t.push((k.farbe, 0, k.netz.dreiecke())) } (k.netz.clone(), t, k.deckkraft) }).collect();
        let platten = if klein { vec![] } else { self.betten.iter().map(|b| self.platte(b)).collect() }; let mut hervor: Vec<Hervor> = vec![];
        if let Some(m) = self.messen.as_ref().filter(|_| !klein) { for (i, f) in m.f.iter().enumerate() { hervor.push((f.p.clone(), if i == 1 { Color32::from_rgb(0x3f, 0x8f, 0xd6) } else { WAHL }, 0.7, false)) } if let Some(s) = &m.schweb { hervor.push((s.clone(), WAHL, 0.35, false)) } } else if let Some(g) = self.greifer.as_ref().filter(|_| !klein) { hervor.extend(g.hervor()) }
        if !klein { for (w, op) in self.wahl.iter().map(|w| (w, 0.55)).chain(self.schweb.iter().filter(|s| !self.wahl.iter().any(|w| w.gleich(s))).map(|w| (w, 0.22))) { if w.was == Was::Flaeche && w.i >= 0 { if let Some(k) = self.koerper.iter().find(|k| k.id == w.koerper) { hervor.push((k.netz.flaeche(w.i as u32), WAHL, op, false)) } } } }
        Szene { sicht, projektion, auge: self.auge, ziel: self.ziel, blick, licht, netze, platten, achsen: !klein && self.betten.first().is_some_and(|b| !b.ecke), hervor, ebene: self.ebene().filter(|_| !klein), glas: self.glas && !klein, linien: !klein && self.linien, ueberhang: (self.ueberhang && !klein).then(|| self.rahmen().min.z), klein }
    }
    /// Raster wie in Bambu Studio: alle 10 mm, jede fünfte Linie kräftiger, am abgerundeten Rand gekürzt
    fn platte(&self, p: &Bett) -> Platte {
        let form = self.formen.get(&(p.b as i32, p.t as i32)).cloned().flatten(); let r = form.as_ref().map_or(0.0, |f| f.ecke); let rein = |i: f32, n: f32| { let d = i.min(n - i).max(0.0); if d < r { r - (r * r - (r - d) * (r - d)).sqrt() } else { 0.0 } };
        let sp = if p.b > 2000.0 { 10 * 10i32.pow((p.b / 2000.0).log10().ceil().max(1.0) as u32) } else { 10 }; let (mut fein, mut grob) = (vec![], vec![]); let mut i = sp; while (i as f32) < p.b - 0.01 { let (x, e) = (i as f32, rein(i as f32, p.b)); (if i % (5 * sp) > 0 { &mut fein } else { &mut grob }).extend([[x, e, 0.0], [x, p.t - e, 0.0]]); i += sp } i = sp; while (i as f32) < p.t - 0.01 { let (y, e) = (i as f32, rein(i as f32, p.t)); (if i % (5 * sp) > 0 { &mut fein } else { &mut grob }).extend([[e, y, 0.0], [p.b - e, y, 0.0]]); i += sp }
        let mut sperre = vec![]; if let Some([b, t]) = p.zu { let mut u = vec![[b, 0.0, 0.003], [b, t, 0.003], [0.0, t, 0.003]]; let n = 8; for i in 0..=n { let w = std::f32::consts::PI * (1.0 + 0.5 * i as f32 / n as f32); u.push([r + r * w.cos(), r + r * w.sin(), 0.003]) } for i in 1..u.len() - 1 { sperre.extend([u[0], u[i], u[i + 1]]) } }
        let (flaeche, fnr, schrift) = match form { Some(f) => (f.flaeche, u64::MAX - (p.b as u64 * 10000 + p.t as u64), f.schrift), None => { let e = |x: f32, y: f32| [x * p.b, y * p.t, 0.0, 0.0, 0.0, 1.0]; (Arc::new(vec![e(0.0, 0.0), e(1.0, 0.0), e(1.0, 1.0), e(0.0, 0.0), e(1.0, 1.0), e(0.0, 1.0)]), u64::MAX / 2 - (p.b as u64 * 10000 + p.t as u64), vec![]) } };
        Platte { ort: vec3(p.x, p.y, p.z - 0.03), flaeche, fnr, fein, grob, sperre, schrift }
    }
    /// Modell und Beschriftung einer Druckplatte, wie Bambu Studio sie mitbringt
    pub fn form(&mut self, k: (i32, i32), d: &Value) {
        use base64::Engine; let d = &d["platte"]; if d.is_null() { return } let Ok(q) = base64::engine::general_purpose::STANDARD.decode(d["stl"].as_str().unwrap_or("")) else { return };
        let mut e = vec![]; for t in q.get(84..).unwrap_or(&[]).chunks_exact(50) { let f = |i: usize| f32::from_le_bytes([t[i], t[i + 1], t[i + 2], t[i + 3]]); let p = [0, 1, 2].map(|j| vec3(f(12 + j * 12), f(16 + j * 12), f(20 + j * 12))); let n = (p[1] - p[0]).cross(p[2] - p[0]).normalize_or_zero(); for p in p { e.push([p.x, p.y, p.z, n.x, n.y, n.z]) } }
        let z = |v: &Value| v.as_f64().unwrap_or(0.0) as f32; let mut nr = (k.0 as u64) << 40 | (k.1 as u64) << 20;
        let schrift = d["schrift"].as_array().into_iter().flatten().filter_map(|s| { nr += 1; Some(Schrift { nr, bild: Arc::new(svg_bild(s["svg"].as_str()?, z(&s["b"]), z(&s["h"]))?), x: z(&s["x"]), y: z(&s["y"]), b: z(&s["b"]), h: z(&s["h"]) }) }).collect();
        self.formen.insert(k, Some(PlattenForm { flaeche: Arc::new(e), schrift, ecke: z(&d["ecke"]) }));
    }
    /// Vorschaubild 480 × 360, schräg von vorn
    pub fn bild(&self, gl: &glow::Context) -> Option<Vec<u8>> {
        let mut k = Ansicht { koerper: self.koerper.clone(), ..Default::default() }; k.passend(Some(vec3(1.0, -1.4, 0.9)), 4.0 / 3.0); let mut z = self.zeichner.lock().unwrap(); if z.is_none() { *z = Zeichner::neu(gl).map_err(|e| eprintln!("{e}")).ok() }
        let b = z.as_mut()?.bild(gl, &k.szene(4.0 / 3.0, true), 480, 360)?; let mut aus = std::io::Cursor::new(vec![]); b.write_to(&mut aus, image::ImageFormat::Png).ok()?; Some(aus.into_inner())
    }
    /// Bild der jetzigen Ansicht mit derselben Blickrichtung, ohne Platte und Markierungen
    pub fn foto(&self, gl: &glow::Context, b: i32, h: i32) -> Option<Vec<u8>> {
        let k = Ansicht { koerper: self.koerper.clone(), ziel: self.ziel, auge: self.auge, parallel: self.parallel, schnitt: self.schnitt, ..Default::default() }; let mut z = self.zeichner.lock().unwrap(); if z.is_none() { *z = Zeichner::neu(gl).map_err(|e| eprintln!("{e}")).ok() }
        let b = z.as_mut()?.bild(gl, &k.szene(b as f32 / h as f32, true), b, h)?; let mut aus = std::io::Cursor::new(vec![]); b.write_to(&mut aus, image::ImageFormat::Png).ok()?; Some(aus.into_inner())
    }
    /// Zeichnen und Kamera bedienen: links drehen, rechts oder mit Umschalt schieben, Rad zoomt
    pub fn zeig(&mut self, ui: &mut Ui, auswahl: bool, gesperrt: bool) -> (Response, Geschehen) {
        let f = stil::farben(ui.ctx()); let (r, a) = ui.allocate_exact_size(ui.available_size(), Sense::click_and_drag()); self.flaeche = r; let mut g = Geschehen::default(); ui.painter().rect_filled(r, 0.0, f.buehne); let (platz_namen, platz_3d) = (ui.painter().add(Shape::Noop), ui.painter().add(Shape::Noop)); let mut namen = vec![];
        for b in &self.betten { let k = (b.b as i32, b.t as i32); if !self.formen.contains_key(&k) { self.formen.insert(k, None); self.fehlt.push(k) } }
        let griff = self.greifer.as_ref().is_some_and(|g| g.zieht()); if !gesperrt && self.messen.is_none() { if let Some(mut q) = self.greifer.take() { g.zug = greifer::bediene(self, &mut q, ui, &a, self.dreh); self.greifer = Some(q) } } let griff = griff || self.greifer.as_ref().is_some_and(|g| g.zieht());
        if !gesperrt && !griff {
            let z = a.drag_delta(); let schieb = a.dragged_by(PointerButton::Secondary) || a.dragged_by(PointerButton::Middle) || a.dragged_by(PointerButton::Primary) && ui.input(|i| i.modifiers.shift || i.modifiers.command);
            if z != Vec2::ZERO { if schieb { let (re, ho, _) = self.achsen(); let p = 2.0 * self.halb() / r.height(); let d = -re * z.x * p + ho * z.y * p; self.ziel += d; self.auge += d } else if a.dragged_by(PointerButton::Primary) {
                let v = self.auge - self.ziel; let l = v.length(); let w = std::f32::consts::TAU / r.height(); let az = v.y.atan2(v.x) - z.x * w; let po = ((v.z / l).clamp(-1.0, 1.0).acos() - z.y * w).clamp(1e-3, std::f32::consts::PI - 1e-3); self.auge = self.ziel + vec3(po.sin() * az.cos(), po.sin() * az.sin(), po.cos()) * l } }
            if a.contains_pointer() { let s = ui.input(|i| i.smooth_scroll_delta().y + (i.zoom_delta() - 1.0) * 300.0); if s != 0.0 { self.auge = self.ziel + (self.auge - self.ziel) * (0.95f32.powf(s / 40.0 * 1.6)).clamp(0.2, 5.0); let d = self.abstand(); if d < 0.5 { self.auge = self.ziel + (self.auge - self.ziel) * 0.5 / d } } }
        }
        let klick = a.clicked() && !gesperrt && !griff; let mess_f = self.messen.as_ref().is_some_and(|m| m.flaechen); let ort = a.interact_pointer_pos().or(a.hover_pos());
        if klick { if let Some(p) = ort { let t = self.finde(p, !auswahl && self.messen.is_none() || mess_f); if self.messen.is_some() { self.messe(t, p) } else { g.klick = Some((t, p, ui.input(|i| i.modifiers))) } } }
        if a.double_clicked() && self.messen.is_none() { if let Some(p) = ort { g.doppelt = self.finde(p, true).map(|t| t.punkt).or_else(|| { let (o, d) = self.strahl(p); let t = -o.z / d.z; (t > 0.0).then(|| o + d * t) }) } }
        let maus = a.hover_pos().filter(|_| !ui.input(|i| i.pointer.any_down()) && !gesperrt); if maus != self.maus { self.maus = maus; self.schweb = maus.and_then(|p| self.finde(p, !auswahl && self.messen.is_none() || mess_f)); if mess_f { let f = self.schweb.take().and_then(|w| self.flaeche_von(&w)); if let Some(m) = &mut self.messen { m.schweb = f.map(|f| f.p) } } }
        // Namen der Platten liegen flach auf dem Tisch dahinter
        let viele = self.betten.len() > 4; for b in self.betten.iter().filter(|b| !b.name.is_empty()) {
            let gal = ui.painter().layout_no_wrap(b.name.clone(), stil::dick(48.0), f.tinte); let mut h = if viele { 34.0 } else { 22.0 }; if gal.size().x / gal.size().y * h > b.b { h *= b.b / (gal.size().x / gal.size().y * h) } let s = h / gal.size().y; let o = vec3(b.x, b.y + b.t + 10.0 + h, b.z);
            let tg = ui.ctx().fonts(|f| f.font_image_resolution()); let mut m = Mesh::with_texture(TextureId::default()); let mut gut = true;
            for z in &gal.rows { let q = &z.visuals.mesh; let ab = m.vertices.len() as u32; for v in &q.vertices { let w = v.pos + z.pos.to_vec2(); match self.auf_schirm(o + vec3(w.x * s, -w.y * s, 0.0)) { Some(p) => m.vertices.push(epaint::Vertex { pos: p, uv: pos2(v.uv.x / tg[0] as f32, v.uv.y / tg[1] as f32), color: f.tinte }), None => { gut = false; m.vertices.push(*v) } } } m.indices.extend(q.indices.iter().map(|i| i + ab)) }
            if gut { namen.push(Shape::mesh(m)); }
        }
        ui.painter().with_clip_rect(r).set(platz_namen, Shape::Vec(namen)); let s = Arc::new(self.szene(self.seite(), false)); let z = self.zeichner.clone();
        ui.painter().set(platz_3d, egui::PaintCallback { rect: r, callback: Arc::new(egui_glow::CallbackFn::new(move |_, p| { let mut z = z.lock().unwrap(); if z.is_none() { *z = Zeichner::neu(p.gl()).map_err(|e| eprintln!("{e}")).ok() } if let Some(z) = z.as_mut() { z.male(p.gl(), &s) } })) });
        let p = ui.painter().with_clip_rect(r);
        for (w, st) in self.wahl.iter().map(|w| (w, WAHL)).chain(self.schweb.iter().map(|w| (w, WAHL.gamma_multiply(0.6)))) {
            let Some(k) = self.koerper.iter().find(|k| k.id == w.koerper) else { continue };
            if w.was == Was::Kante { for [a, b] in k.netz.kante(w.i as u32) { if let (Some(a), Some(b)) = (self.auf_schirm(a), self.auf_schirm(b)) { p.line_segment([a, b], Stroke::new(4.0, st)); } } } else if w.i < 0 && auswahl && self.wahl.iter().any(|x| std::ptr::eq(x, w)) {
                let q = Quat::from_rotation_arc(Vec3::Z, w.n); let l = self.pro_pixel(w.punkt) * 9.0; let v: Vec<Pos2> = (0..24).filter_map(|i| { let t = i as f32 / 24.0 * std::f32::consts::TAU; self.auf_schirm(w.punkt + q * vec3(t.cos() * l, t.sin() * l, 0.0)) }).collect(); p.add(Shape::convex_polygon(v, st.gamma_multiply(0.8), Stroke::NONE)); }
        }
        for (a, b, c, d, strich) in &self.linien2d { if let (Some(a), Some(b)) = (self.auf_schirm(*a), self.auf_schirm(*b)) { if *strich { p.extend(Shape::dashed_line(&[a, b], Stroke::new(*d, *c), 6.0, 5.0)) } else { p.line_segment([a, b], Stroke::new(*d, *c)); for q in [a, b] { p.circle_filled(q, 4.0, *c); } } } }
        for (o, t) in &self.schilder { if let Some(q) = self.auf_schirm(*o) { self.schild(ui, q, t) } }
        let a = if self.schweb.is_some() { a.on_hover_cursor(CursorIcon::PointingHand) } else { a }; (a, g)
    }
}
fn trifft_rahmen(o: Vec3, d: Vec3, r: &Rahmen) -> bool { let i = d.recip(); let (a, b) = ((r.min - Vec3::splat(0.1) - o) * i, (r.max + Vec3::splat(0.1) - o) * i); a.min(b).max_element() <= a.max(b).min_element() && a.max(b).min_element() > 0.0 }
fn svg_bild(s: &str, b: f32, h: f32) -> Option<image::RgbaImage> {
    let t = resvg::usvg::Tree::from_str(s, &Default::default(), &Default::default()).ok()?; let f = 2048.0 / b.max(h).max(1.0); let (w, q) = ((b * f).round().max(1.0) as u32, (h * f).round().max(1.0) as u32); let mut p = resvg::tiny_skia::Pixmap::new(w, q)?;
    resvg::render(&t, resvg::tiny_skia::Transform::from_scale(w as f32 / t.size().width(), q as f32 / t.size().height()), &mut p.as_mut()); image::RgbaImage::from_raw(w, q, p.take())        // schon mit Deckkraft malgenommen, wie der Zeichner es braucht
}
/// Körper aus der Antwort von „netz“ oder „bauen“
pub fn koerper_aus(n: &mut Value, alt: &HashMap<String, Arc<Netz>>) -> Vec<Koerper> {
    const FARBEN: [u32; 8] = [0x8A949E, 0x3E8E7E, 0xC98B3B, 0x4F7CAC, 0xB5574A, 0x7A6FA8, 0x6B8E3D, 0xC2A24C]; let pal: Vec<Color32> = n["filamente"].as_array().into_iter().flatten().filter_map(|f| f["farbe"].as_str()).map(stil::hex).collect(); let kern = n["koerper"].is_array();
    let Some(l) = n[if kern { "koerper" } else { "teile" }].as_array_mut() else { return vec![] };
    l.iter_mut().enumerate().filter_map(|(i, k)| {
        let key = if kern { k["key"].as_str().unwrap_or("").to_owned() } else { format!("d{i}") }; let q = if kern { k["netz"].take() } else { k.clone() }; let netz = if q.is_object() { Arc::new(Netz::aus(&q)) } else { alt.get(&key)?.clone() };
        if let Some(o) = k.as_object_mut() { for x in ["netz", "vb", "fb", "pos", "nor", "fnr", "kpos", "knr"] { o.remove(x); } }
        let r = &k["rahmen"]; let rahmen = Rahmen { min: v3(r), max: v3(&json!([r[3], r[4], r[5]])) }; let g = FARBEN[i % 8];
        Some(Koerper { id: if kern { k["id"].as_str().unwrap_or("").to_owned() } else { i.to_string() }, key, name: k["name"].as_str().unwrap_or(t!("Teil")).to_owned(), netz, rahmen, farbe: k["farbe"].as_str().map(stil::hex).unwrap_or(Color32::from_rgb((g >> 16) as u8, (g >> 8) as u8, g as u8)), deckkraft: k["deckkraft"].as_f64().unwrap_or(1.0) as f32, palette: pal.clone(), sichtbar: true, info: std::mem::take(k) })
    }).collect()
}
#[cfg(test)]
mod test {
    use super::*;
    #[test] fn strahl_und_schirm() { for parallel in [false, true] { let a = Ansicht { parallel, ..Default::default() }; for p in [vec3(10.0, 5.0, 3.0), vec3(-40.0, 20.0, 0.0)] { let s = a.auf_schirm(p).unwrap(); let (o, d) = a.strahl(s); let w = (p - o).dot(d); assert!((o + d * w).distance(p) < 0.05, "{parallel} {p}"); } } }
    #[test] fn passt_ins_bild() { let mut a = Ansicht::default(); a.betten.clear(); a.zeig_alles(Some([1.0, -1.4, 0.9])); for i in 0..8 { let p = vec3(if i & 1 > 0 { 60.0 } else { -60.0 }, if i & 2 > 0 { 60.0 } else { -60.0 }, if i & 4 > 0 { 40.0 } else { 0.0 }); assert!(a.flaeche.contains(a.auf_schirm(p).unwrap())); } }
}
