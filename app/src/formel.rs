//! Formeln wie im Kern (kern.py): + - * / % **, Klammern, Funktionen, Parameter
use serde_json::Value;
fn zeichen(s: &str) -> Vec<String> {
    let c: Vec<char> = s.chars().collect(); let (mut o, mut i) = (vec![], 0); let zif = |i: usize| c.get(i).is_some_and(|c| c.is_ascii_digit());
    while i < c.len() {
        let a = i; if c[i].is_whitespace() { i += 1; continue }
        if zif(i) || c[i] == '.' && zif(i + 1) { while zif(i) { i += 1 } if c.get(i) == Some(&'.') && zif(i + 1) { i += 1; while zif(i) { i += 1 } } if c.get(i) == Some(&'e') { let j = i + 1 + matches!(c.get(i + 1), Some('+' | '-')) as usize; if zif(j) { i = j; while zif(i) { i += 1 } } } }
        else if c[i].is_alphabetic() || c[i] == '_' { while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') { i += 1 } } else if c[i] == '*' && c.get(i + 1) == Some(&'*') { i += 2 } else { i += 1 }
        o.push(c[a..i].iter().collect())
    }
    o
}
struct P<'a> { t: Vec<String>, i: usize, w: &'a Value, tief: usize }
impl P<'_> {
    fn nimm(&mut self, x: &str) -> bool { let j = self.t.get(self.i).is_some_and(|t| t == x); self.i += j as usize; j }
    fn summe(&mut self) -> f64 { self.tief += 1; if self.tief > 60 { self.i = usize::MAX / 2; return f64::NAN } let mut a = self.prod(); loop { if self.nimm("+") { a += self.prod() } else if self.nimm("-") { a -= self.prod() } else { self.tief -= 1; return a } } }
    fn prod(&mut self) -> f64 { let mut a = self.vz(); loop { if self.nimm("*") { a *= self.vz() } else if self.nimm("/") { a /= self.vz() } else if self.nimm("%") { let b = self.vz(); a = ((a % b) + b) % b } else { return a } } }
    fn vz(&mut self) -> f64 { let mut m = false; loop { if self.nimm("-") { m = !m } else if !self.nimm("+") { break } } let a = self.pot(); if m { -a } else { a } }
    fn pot(&mut self) -> f64 { let a = self.atom(); if self.nimm("**") { self.tief += 1; if self.tief > 60 { return f64::NAN } let b = self.vz(); self.tief -= 1; a.powf(b) } else { a } }
    fn atom(&mut self) -> f64 {
        let Some(x) = self.t.get(self.i).cloned() else { return f64::NAN }; self.i += 1; if x == "(" { let a = self.summe(); return if self.nimm(")") { a } else { f64::NAN } } if x.starts_with(|c: char| c.is_ascii_digit() || c == '.') { return x.parse().unwrap_or(f64::NAN) }
        const FN: [&str; 13] = ["min", "max", "abs", "sqrt", "wurzel", "round", "runden", "floor", "ceil", "sin", "cos", "tan", ""];
        if FN.contains(&x.as_str()) && self.nimm("(") { let mut a = vec![self.summe()]; while self.nimm(",") { a.push(self.summe()) } if !self.nimm(")") { return f64::NAN } let q = a[0]; let r = q.to_radians();
            return match x.as_str() { "min" => a.into_iter().fold(f64::INFINITY, f64::min), "max" => a.into_iter().fold(f64::NEG_INFINITY, f64::max), "abs" => q.abs(), "sqrt" | "wurzel" => q.sqrt(), "round" | "runden" => (q + 0.5).floor(), "floor" => q.floor(), "ceil" => q.ceil(), "sin" => r.sin(), "cos" => r.cos(), _ => r.tan() } }
        self.w.get(&x).and_then(Value::as_f64).unwrap_or(if x == "pi" { std::f64::consts::PI } else { f64::NAN })
    }
}
/// Wert einer Formel, NaN wenn sie nicht stimmt
pub fn rechne(text: &str, werte: &Value) -> f64 {
    let mut s = text.trim().to_owned(); if s.is_empty() { return f64::NAN }
    if !s.contains('(') { let c: Vec<char> = s.chars().collect(); s = c.iter().enumerate().map(|(i, x)| if *x == ',' && i > 0 && c[i - 1].is_ascii_digit() && c.get(i + 1).is_some_and(|c| c.is_ascii_digit()) { '.' } else { *x }).collect() }
    let mut p = P { t: zeichen(&s), i: 0, w: werte, tief: 0 }; let r = p.summe(); if p.i == p.t.len() && r.is_finite() { r } else { f64::NAN }
}
pub fn ist_zahl(t: &str) -> bool { let t = t.trim(); let t = t.strip_prefix('-').unwrap_or(t); let (a, b) = t.split_once(['.', ',']).map_or(("", t), |x| x); !b.is_empty() && a.chars().chain(b.chars()).all(|c| c.is_ascii_digit()) }
pub fn rund_n(x: f64, n: usize) -> String { let t = format!("{x:.n$}"); let t = if t.contains('.') { t.trim_end_matches('0').trim_end_matches('.') } else { &t }; if t == "-0" { "0".into() } else { t.into() } }
pub fn rund(x: f64) -> String { rund_n(x, 3) }
/// Verschiebt einen Wert um d; eine Formel bleibt dabei erhalten
pub fn plus(text: &str, d: f64, werte: &Value) -> String {
    let d = (d * 1000.0).round() / 1000.0; if ist_zahl(text) || text.trim().is_empty() { return rund(rechne(if text.trim().is_empty() { "0" } else { text }, werte) + d) }
    let (mut b, mut c) = (text.to_owned(), d);
    if let Some((l, r)) = text.rsplit_once(") ").filter(|x| x.0.starts_with('(')) { if let Some(z) = r.strip_prefix("- ").map(|z| (z, -1.0)).or(r.strip_prefix("+ ").map(|z| (z, 1.0))).filter(|z| ist_zahl(z.0)) { c = ((z.0.parse::<f64>().unwrap_or(0.0) * z.1 + d) * 1000.0).round() / 1000.0; b = l[1..].to_owned() } }
    if c == 0.0 { b } else { format!("({b}) {} {}", if c < 0.0 { '-' } else { '+' }, rund(c.abs())) }
}
#[cfg(test)]
mod test {
    use super::*; use serde_json::json;
    #[test] fn formeln() {
        let w = json!({"B": 40, "Wand": 2.4, "Größe": 3}); for (t, r) in [("B/2 - Wand", 17.6), ("2,5", 2.5), ("-2**2", -4.0), ("2**-1", 0.5), ("max(1, B, 3)", 40.0), ("sin(30)*2", 1.0), ("-3 % 5", 2.0), ("Größe*(1+1)", 6.0), (".5", 0.5), ("1e2", 100.0), ("wurzel(16)", 4.0), ("runden(2.5)", 3.0)] { assert!((rechne(t, &w) - r).abs() < 1e-9, "{t}") }
        for t in ["", "B B", "1+", "(2", "x", "1/0", "2;3"] { assert!(rechne(t, &w).is_nan(), "{t}") } assert!(rechne(&"(".repeat(9000), &w).is_nan());
    }
    #[test] fn verschieben() { let w = json!({"B": 10}); assert_eq!(plus("5", 2.5, &w), "7.5"); assert_eq!(plus("B/2", 3.0, &w), "(B/2) + 3"); assert_eq!(plus("(B/2) + 3", -3.0, &w), "B/2"); assert_eq!(plus("(B/2) + 3", -4.0, &w), "(B/2) - 1"); assert_eq!(plus("", 1.0, &w), "1"); assert_eq!(rund(-0.0001), "0"); assert!(ist_zahl("-2,5") && ist_zahl(" 3 ") && !ist_zahl("B") && !ist_zahl("-")); }
}
