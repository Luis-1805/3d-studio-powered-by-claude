// Ersatz fuer dlltool: rustc braucht es, um Importbibliotheken fuer Windows-DLLs zu schreiben.
use implib::{Flavor, ImportLibrary, MachineType};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let w = |k: &str| a.iter().position(|x| x == k).and_then(|i| a.get(i + 1)).cloned().unwrap_or_else(|| panic!("{k} fehlt"));
    let def = std::fs::read_to_string(w("-d")).expect("def");
    let def = if def.contains("LIBRARY") { def } else { format!("LIBRARY \"{}\"\n{def}", w("-D")) }; // rustc nennt die DLL nur im Aufruf
    let l = ImportLibrary::new(&def, MachineType::AMD64, Flavor::Gnu).expect("def unlesbar");
    l.write_to(&mut std::fs::File::create(w("-l")).expect("lib")).expect("schreiben");
}
