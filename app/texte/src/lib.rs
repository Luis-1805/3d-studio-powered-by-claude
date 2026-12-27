//! Texte der Oberfläche in zwei Sprachen. Im Quelltext steht Deutsch, die englische Fassung in daten/en.json.
//! t!("…") liefert den Text, f!("… {x}", …) füllt ihn wie format!. Fehlt eine Übersetzung, bricht der Bau ab.
use proc_macro::{Delimiter, Group, Ident, Literal, Punct, Spacing, Span, TokenStream, TokenTree};
use std::{collections::HashMap, sync::LazyLock};
static EN: LazyLock<HashMap<String, String>> = LazyLock::new(|| lies(include_str!("../../../daten/en.json")));
/// Flaches JSON aus Text zu Text
fn lies(j: &str) -> HashMap<String, String> {
    let (mut l, mut c) = (vec![], j.chars());
    while let Some(x) = c.next() { if x != '"' { continue } let mut t = String::new(); loop { match c.next().expect("en.json ist unvollständig") { '"' => break, '\\' => t.push(match c.next().unwrap() { 'n' => '\n', 't' => '\t', 'r' => '\r', 'u' => { let h: String = c.by_ref().take(4).collect(); char::from_u32(u32::from_str_radix(&h, 16).unwrap()).unwrap() } x => x }), x => t.push(x) } } l.push(t) }
    let mut i = l.into_iter(); let mut m = HashMap::new(); while let (Some(a), Some(b)) = (i.next(), i.next()) { m.insert(a, b); } m
}
/// Inhalt eines einfachen Zeichenketten-Literals
fn inhalt(q: &str) -> Option<String> {
    let mut c = q.strip_prefix('"')?.strip_suffix('"')?.chars().peekable(); let mut o = String::new();
    while let Some(x) = c.next() { if x != '\\' { o.push(x); continue } match c.next()? { 'n' => o.push('\n'), 't' => o.push('\t'), 'r' => o.push('\r'), '0' => o.push('\0'), '\n' => while c.next_if(|x| x.is_whitespace()).is_some() {}, x => o.push(x) } } Some(o)
}
fn fehler(t: &str, s: Span) -> TokenStream { let mut l = Literal::string(t); l.set_span(s); [TokenTree::Punct({ let mut p = Punct::new(':', Spacing::Joint); p.set_span(s); p }), Punct::new(':', Spacing::Alone).into(), Ident::new("core", s).into(), Punct::new(':', Spacing::Joint).into(), Punct::new(':', Spacing::Alone).into(), Ident::new("compile_error", s).into(), Punct::new('!', Spacing::Alone).into(), Group::new(Delimiter::Parenthesis, TokenTree::Literal(l).into()).into()].into_iter().collect() }
/// t!("Schnitt", "Intersect"): eigene Übersetzung für Wörter, die an dieser Stelle etwas anderes bedeuten
fn eigene(ein: TokenStream) -> Option<TokenStream> { let v: Vec<TokenTree> = ein.into_iter().collect(); match &v[..] { [TokenTree::Literal(d), TokenTree::Punct(_), TokenTree::Literal(e)] => Some(wahl(TokenTree::from(e.clone()).into(), TokenTree::from(d.clone()).into())), _ => None } }
/// (if crate::en() { A } else { B })
fn wahl(a: TokenStream, b: TokenStream) -> TokenStream {
    let i: TokenStream = "if crate::en()".parse().unwrap(); let k = |t| TokenTree::Group(Group::new(Delimiter::Brace, t)); let mut o: Vec<TokenTree> = i.into_iter().collect(); o.push(k(a)); o.push(Ident::new("else", Span::call_site()).into()); o.push(k(b)); TokenTree::Group(Group::new(Delimiter::Parenthesis, o.into_iter().collect())).into()
}
fn paar(ein: TokenStream) -> Result<(TokenTree, TokenTree, Vec<TokenTree>), TokenStream> {
    let mut i = ein.into_iter(); let l = i.next(); let Some(TokenTree::Literal(d)) = l else { return Err(fehler("t! und f! brauchen einen festen Text", Span::call_site())) }; let s = d.span(); let Some(t) = inhalt(&d.to_string()) else { return Err(fehler("Nur einfache Texte", s)) };
    let Some(e) = EN.get(&t) else { return Err(fehler(&format!("Englischer Text fehlt in daten/en.json: {t}"), s)) }; let mut e = Literal::string(e); e.set_span(s); Ok((d.into(), e.into(), i.collect()))
}
#[proc_macro] pub fn t(ein: TokenStream) -> TokenStream { if let Some(e) = eigene(ein.clone()) { return e } match paar(ein) { Ok((d, e, _)) => wahl(e.into(), d.into()), Err(f) => f } }
#[proc_macro] pub fn f(ein: TokenStream) -> TokenStream {
    match paar(ein) { Err(f) => f, Ok((d, e, rest)) => { let r = |x: TokenTree| -> TokenStream { let mut o: Vec<TokenTree> = "::std::format!".parse::<TokenStream>().unwrap().into_iter().collect(); let mut g = vec![x]; g.extend(rest.iter().cloned()); o.push(Group::new(Delimiter::Parenthesis, g.into_iter().collect()).into()); o.into_iter().collect() }; wahl(r(e), r(d)) } }
}
