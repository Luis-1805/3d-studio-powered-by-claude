fn main() {
    println!("cargo:rerun-if-env-changed=CEF_ORDNER");
    if let Ok(o) = std::env::var("CEF_ORDNER") { println!("cargo:rustc-link-arg={o}\\Release\\libcef.dll") }
}
