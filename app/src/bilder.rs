//! Bilder im Hintergrund laden und als Textur behalten
use eframe::egui::*;
use std::{collections::HashMap, path::PathBuf, sync::mpsc::{channel, Receiver, Sender}};
type Geladen = (String, Option<ColorImage>);
pub struct Bilder { da: HashMap<String, Option<Option<TextureHandle>>>, rein: Receiver<Geladen>, auftrag: Sender<(String, Quelle)> }
enum Quelle { Datei(PathBuf), Daten(Vec<u8>) }
impl Bilder {
    pub fn neu(ctx: Context) -> Self {
        let (raus, rein) = channel::<Geladen>(); let (auftrag, l) = channel::<(String, Quelle)>(); let l = std::sync::Arc::new(std::sync::Mutex::new(l));
        for _ in 0..3 { let (l, raus, ctx) = (l.clone(), raus.clone(), ctx.clone()); std::thread::spawn(move || loop {
            let Ok((k, q)) = l.lock().unwrap().recv() else { return }; let d = match q { Quelle::Datei(p) => std::fs::read(p).ok(), Quelle::Daten(d) => Some(d) };
            let b = d.and_then(|d| image::load_from_memory(&d).ok()).map(|i| { let i = if i.width().max(i.height()) > 2000 { i.thumbnail(2000, 2000) } else { i }; let i = i.to_rgba8(); ColorImage::from_rgba_unmultiplied([i.width() as usize, i.height() as usize], i.as_raw()) });
            if raus.send((k, b)).is_err() { return } ctx.request_repaint();
        }); }
        Self { da: HashMap::new(), rein, auftrag }
    }
    pub fn hole(&mut self, ctx: &Context) { while let Ok((k, b)) = self.rein.try_recv() { let t = b.map(|b| ctx.load_texture(&k, b, TextureOptions::LINEAR.with_mipmap_mode(Some(TextureFilter::Linear)))); self.da.insert(k, Some(t)); } }
    /// None: lädt noch. Some(None): kein Bild
    pub fn datei(&mut self, pfad: &str) -> Option<Option<TextureHandle>> { if let Some(t) = self.da.get(pfad) { return t.clone() } self.da.insert(pfad.into(), None); let _ = self.auftrag.send((pfad.into(), Quelle::Datei(pfad.into()))); None }
    /// Nur nachsehen, nichts laden
    pub fn nur(&self, k: &str) -> Option<Option<TextureHandle>> { self.da.get(k).cloned().flatten() }
    pub fn daten(&mut self, k: &str, d: Vec<u8>) { let _ = self.auftrag.send((k.into(), Quelle::Daten(d))); }
    pub fn vergiss(&mut self, k: &str) { self.da.remove(k); }
}
/// Bild ganz sichtbar in ein Feld einpassen
pub fn passe(ui: &Ui, t: &TextureHandle, r: Rect) -> Rect { let g = t.resolution_vec2(); let s = (r.width() / g.x).min(r.height() / g.y); let z = Rect::from_center_size(r.center(), g * s); ui.painter().image(t.id(), z, Rect::from_min_max(pos2(0.0, 0.0), pos2(1.0, 1.0)), Color32::WHITE); z }
/// Bild so einpassen, dass es die Fläche ganz füllt; was übersteht, fällt weg
pub fn fuelle(ui: &Ui, t: &TextureHandle, r: Rect, rund: f32) {
    let q = t.resolution_vec2(); let (a, b) = (r.width() / r.height(), q.x / q.y); let k = if b > a { vec2(a / b, 1.0) } else { vec2(1.0, b / a) };
    Image::new((t.id(), r.size())).uv(Rect::from_center_size(pos2(0.5, 0.5), k)).corner_radius(rund).paint_at(ui, r)
}
