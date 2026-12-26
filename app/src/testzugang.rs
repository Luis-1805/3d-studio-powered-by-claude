//! Testzugang (nur mit --testzugang): Zeilen mit JSON auf 127.0.0.1, damit sich die App von außen ansehen und bedienen lässt.
//! {"tu":"bild","ziel":pfad} · {"tu":"klick","text":…|"x","y"} · {"tu":"text","text"} · {"tu":"taste","taste"} · {"tu":"rad","x","y","dy"} · {"tu":"zieh","von":[x,y],"nach":[x,y],"rechts"} · {"tu":"liste"}
use eframe::egui::*;
use serde_json::{json, Value};
use std::{io::{BufRead, BufReader, Write}, net::TcpListener, sync::{mpsc::{channel, Receiver, Sender}, Mutex}};

static AN: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static ORTE: Mutex<(Vec<(String, Rect)>, Vec<(String, Rect)>)> = Mutex::new((vec![], vec![]));
/// Sichtbares Bedienelement mit Beschriftung melden
pub fn merke(ui: &Ui, name: &str, r: Rect) { if AN.load(std::sync::atomic::Ordering::Relaxed) && ui.clip_rect().intersects(r) { ORTE.lock().unwrap().0.push((name.to_owned(), r.intersect(ui.clip_rect()))) } }
pub struct Testzugang { rein: Receiver<(Value, Sender<Value>)>, spaeter: Vec<Vec<Event>>, fertig: Option<Sender<Value>> }
impl Testzugang {
    pub fn neu(ctx: Context, port: u16) -> Option<Self> {
        let l = TcpListener::bind(("127.0.0.1", port)).ok()?; let (tx, rein) = channel(); AN.store(true, std::sync::atomic::Ordering::Relaxed);
        std::thread::spawn(move || for mut s in l.incoming().flatten() {
            let mut z = String::new(); if BufReader::new(&s).read_line(&mut z).is_err() { continue }
            let (a, b) = channel(); let v = serde_json::from_str(&z).unwrap_or(Value::Null); if tx.send((v, a)).is_err() { return } ctx.request_repaint();
            let r = b.recv_timeout(std::time::Duration::from_secs(20)).unwrap_or(json!({"fehler": "keine Antwort"})); let _ = writeln!(s, "{r}");
        });
        Some(Self { rein, spaeter: vec![], fertig: None })
    }
    pub fn eingaben(&mut self, ctx: &Context, roh: &mut RawInput) {
        roh.focused = true; { let mut o = ORTE.lock().unwrap(); if !o.0.is_empty() { o.1 = std::mem::take(&mut o.0) } }
        if !self.spaeter.is_empty() { roh.events.extend(self.spaeter.remove(0)); ctx.request_repaint(); return }
        if let Some(t) = self.fertig.take() { let _ = t.send(json!({"ok": true})); }
        let Ok((v, tx)) = self.rein.try_recv() else { return }; ctx.request_repaint();
        let p = |v: &Value| pos2(v[0].as_f64().unwrap_or(0.0) as f32, v[1].as_f64().unwrap_or(0.0) as f32); let m = Modifiers { shift: v["shift"] == true, ctrl: v["strg"] == true, command: v["strg"] == true, ..Default::default() };
        let druck = |pos, k, pressed| Event::PointerButton { pos, button: k, pressed, modifiers: m };
        match v["tu"].as_str().unwrap_or("") {
            "bild" if ctx.input(|i| i.viewport().minimized == Some(true) || i.content_rect().width() < 1.0) => { let _ = tx.send(json!({"fehler": "Das Fenster ist minimiert"})); }
            "bild" => { let ziel = v["ziel"].as_str().unwrap_or("").to_owned(); ctx.request_screenshot(move |b| { let px: Vec<u8> = b.pixels().iter().flat_map(|c| [c.r(), c.g(), c.b()]).collect(); let ok = image::save_buffer(&ziel, &px, b.resolution()[0] as u32, b.resolution()[1] as u32, image::ColorType::Rgb8).is_ok(); let _ = tx.send(json!({"ok": ok, "groesse": b.resolution()})); }); return }
            "liste" => { let _ = tx.send(json!(ORTE.lock().unwrap().1.iter().map(|(n, r)| json!([n, r.center().x.round(), r.center().y.round()])).collect::<Vec<_>>())); return }
            "klick" => {
                let ort = match v["text"].as_str() { Some(t) => { let o = ORTE.lock().unwrap(); let n = v["n"].as_u64().unwrap_or(0) as usize; let treffer = o.1.iter().filter(|(n, _)| n == t).nth(n).or_else(|| o.1.iter().filter(|(n, _)| n.contains(t)).nth(n)).map(|x| x.1.center()); treffer } None => Some(pos2(v["x"].as_f64().unwrap_or(0.0) as f32, v["y"].as_f64().unwrap_or(0.0) as f32)) };
                let Some(o) = ort else { let _ = tx.send(json!({"fehler": "nicht gefunden"})); return }; let k = if v["rechts"] == true { PointerButton::Secondary } else { PointerButton::Primary };
                self.spaeter = vec![vec![Event::PointerMoved(o)], vec![Event::PointerMoved(o)], vec![druck(o, k, true)], vec![druck(o, k, false)], vec![], vec![]];
                if v["doppelt"] == true { self.spaeter.extend([vec![druck(o, k, true)], vec![druck(o, k, false)], vec![]]) }
            }
            "maus" => self.spaeter = vec![vec![Event::PointerMoved(pos2(v["x"].as_f64().unwrap_or(0.0) as f32, v["y"].as_f64().unwrap_or(0.0) as f32))], vec![], vec![]],
            "text" => self.spaeter = vec![vec![Event::Text(v["text"].as_str().unwrap_or("").into())], vec![]],
            "taste" => if let Some(key) = Key::from_name(v["taste"].as_str().unwrap_or("")) { let e = |pressed| Event::Key { key, physical_key: None, pressed, repeat: false, modifiers: m }; self.spaeter = vec![vec![e(true)], vec![e(false)], vec![]] },
            "rad" => { let o = pos2(v["x"].as_f64().unwrap_or(0.0) as f32, v["y"].as_f64().unwrap_or(0.0) as f32); self.spaeter = vec![vec![Event::PointerMoved(o)], vec![Event::MouseWheel { unit: MouseWheelUnit::Line, delta: vec2(0.0, v["dy"].as_f64().unwrap_or(0.0) as f32), phase: TouchPhase::Move, source: MouseWheelSource::Wheel, modifiers: m }], vec![], vec![], vec![], vec![]] }
            "zieh" => {
                let (a, b) = (p(&v["von"]), p(&v["nach"])); let k = if v["rechts"] == true { PointerButton::Secondary } else { PointerButton::Primary };
                self.spaeter = vec![vec![Event::PointerMoved(a)], vec![druck(a, k, true)]]; for i in 1..=10 { self.spaeter.push(vec![Event::PointerMoved(a + (b - a) * i as f32 / 10.0)]) } self.spaeter.push(vec![druck(b, k, false)]); self.spaeter.push(vec![])
            }
            _ => { let _ = tx.send(json!({"fehler": "Unbekannt"})); return }
        }
        self.fertig = Some(tx);
    }
}
