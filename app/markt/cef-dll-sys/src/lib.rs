#[allow(non_snake_case, non_camel_case_types, non_upper_case_globals, dead_code, clippy::all)]
mod bindings;
pub use bindings::*;
impl Default for HWND { fn default() -> Self { Self(std::ptr::null_mut()) } }
impl Default for HINSTANCE { fn default() -> Self { Self(std::ptr::null_mut()) } }
