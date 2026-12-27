//! Leitung zum Python-Dienst (Projekte, CAD-Kern, Claude): je Zeile ein JSON über stdin/stdout, kein Netzwerk
use texte::{f, t};
use crate::Studio;
use eframe::egui::Context;
use serde_json::{json, Value};
use std::{collections::HashMap, io::{BufRead, BufReader, Write}, os::windows::process::CommandExt, path::{Path, PathBuf}, process::{Child, ChildStdin, Command, Stdio}, sync::mpsc::{channel, Receiver}};

pub type Antwort = Result<Value, String>;
type Danach = Box<dyn FnOnce(&mut Studio, Antwort)>;
pub struct Dienst { kind: Option<Child>, ein: Option<ChildStdin>, aus: Receiver<Value>, wartet: HashMap<u64, Danach>, nr: u64, pub tot: bool }

/// Ordner mit dienst.py: neben der App oder darüber (beim Entwickeln)
pub fn heim() -> PathBuf {
    let e = std::env::current_exe().unwrap_or_default();
    let mut kand: Vec<PathBuf> = std::env::var_os("STUDIO_HEIM").map(PathBuf::from).into_iter().collect(); kand.extend(e.ancestors().skip(1).take(4).map(Path::to_path_buf));
    kand.into_iter().find(|p| p.join("dienst.py").exists()).unwrap_or_default()
}
fn python(heim: &Path) -> PathBuf {
    let eigen = heim.join("python").join("pythonw.exe"); if eigen.exists() { return eigen }
    std::env::split_paths(&std::env::var_os("PATH").unwrap_or_default()).map(|p| p.join("pythonw.exe")).find(|p| p.exists() && !p.to_string_lossy().contains("WindowsApps")).unwrap_or("pythonw.exe".into())
}
impl Dienst {
    pub fn starte(ctx: Context, daten: Option<&str>) -> Result<Self, String> {
        let h = heim(); let mut b = Command::new(python(&h));
        b.env("STUDIO_SPRACHE", crate::sprache::kuerzel()).arg("-u").arg(h.join("dienst.py")); if let Some(d) = daten { b.arg("--daten").arg(d); }
        let mut kind = b.current_dir(&h).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).creation_flags(0x0800_0000).spawn().map_err(|e| f!("Der Rechenteil startet nicht: {e}"))?;
        let (tx, aus) = channel(); let raus = BufReader::with_capacity(1 << 20, kind.stdout.take().unwrap());
        std::thread::spawn(move || { for z in raus.lines().map_while(Result::ok) { if let Ok(v) = serde_json::from_str(&z) { if tx.send(v).is_err() { return } ctx.request_repaint(); } } ctx.request_repaint(); });
        Ok(Self { ein: kind.stdin.take(), kind: Some(kind), aus, wartet: HashMap::new(), nr: 0, tot: false })
    }
    /// Anfrage stellen; `danach` läuft später im Fenster-Faden mit der Antwort
    pub fn ruf(&mut self, was: &str, q: Value, danach: impl FnOnce(&mut Studio, Antwort) + 'static) {
        self.nr += 1; self.wartet.insert(self.nr, Box::new(danach));
        let z = json!({"nr": self.nr, "was": was, "q": q}).to_string() + "\n";
        if let Some(e) = &mut self.ein { if e.write_all(z.as_bytes()).and_then(|_| e.flush()).is_err() { self.tot = true } }
    }
    pub fn offen(&self) -> usize { self.wartet.len() }
    /// Dienst beenden lassen: Er sichert noch offene Änderungen und geht dann selbst
    pub fn schliesse(&mut self) { self.ein = None; if let Some(mut k) = self.kind.take() { for _ in 0..100 { if !matches!(k.try_wait(), Ok(None)) { return } std::thread::sleep(std::time::Duration::from_millis(100)) } let _ = k.kill(); } }
}
impl Studio {
    pub fn verarbeite(&mut self) {
        loop {
            match self.d.aus.try_recv() {
                Ok(mut v) => match v.get("nr").and_then(Value::as_u64) {
                    Some(n) => if let Some(f) = self.d.wartet.remove(&n) { let a = match v.get_mut("gut") { Some(g) => { let mut g = g.take(); if crate::en() { crate::worte::antwort(&mut g, false) } Ok(g) }, None => Err(crate::worte::satz(v["fehler"].as_str().unwrap_or(t!("Unbekannter Fehler")))) }; f(self, a) },
                    None => self.ereignis(&v),
                },
                Err(std::sync::mpsc::TryRecvError::Empty) => return,
                Err(_) => { if !self.d.tot { self.d.tot = true; for (_, f) in std::mem::take(&mut self.d.wartet) { f(self, Err(t!("Der Rechenteil wurde beendet. Bitte 3D Studio neu starten").into())) } } return }
            }
        }
    }
}
