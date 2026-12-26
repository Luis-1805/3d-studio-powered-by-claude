//! Zeichnet die 3D-Szene mit OpenGL. Licht und Material entsprechen der bisherigen Ansicht.
use crate::netz::Netz;
use eframe::{egui::Color32, glow::{self, HasContext}};
use glam::{Mat4, Vec3, Vec4};
use std::{collections::HashMap, sync::Arc};

pub struct Platte { pub ort: Vec3, pub flaeche: Arc<Vec<[f32; 6]>>, pub fnr: u64, pub fein: Vec<[f32; 3]>, pub grob: Vec<[f32; 3]>, pub sperre: Vec<[f32; 3]>, pub schrift: Vec<Schrift> }
#[derive(Clone)] pub struct Schrift { pub nr: u64, pub bild: Arc<image::RgbaImage>, pub x: f32, pub y: f32, pub b: f32, pub h: f32 }
/// Alles, was ein Bild braucht. Wird je Bild neu zusammengestellt, die Netze darin sind geteilt
/// Farbig hinterlegte Dreiecke: Ecken, Farbe, Deckkraft, auch durch Material sichtbar
pub type Hervor = (Vec<Vec3>, Color32, f32, bool);
pub struct Szene {
    pub sicht: Mat4, pub projektion: Mat4, pub auge: Vec3, pub ziel: Vec3, pub blick: Vec3, pub licht: Vec3,
    pub netze: Vec<(Arc<Netz>, Vec<(Color32, usize, usize)>, f32)>, pub platten: Vec<Platte>, pub achsen: bool, pub hervor: Vec<Hervor>,
    /// Schnittebene n·p + w ≥ 0
    pub ebene: Option<Vec4>, pub glas: bool, pub linien: bool, pub ueberhang: Option<f32>, pub klein: bool,
}
type Tex = glow::Texture; struct Lager { vao: glow::VertexArray, vbo: glow::Buffer, n: i32, neu: bool }
pub struct Zeichner { stoff: glow::Program, linie: glow::Program, bild: glow::Program, netze: HashMap<(u64, bool), Lager>, bilder: HashMap<u64, Tex>, fluss: Lager }

const V_STOFF: &str = "#version 330\nlayout(location=0) in vec3 p; layout(location=1) in vec3 n; uniform mat4 m; uniform vec3 ort; out vec3 w; out vec3 no; void main(){ w=p+ort; no=n; gl_Position=m*vec4(w,1.); }";
const F_STOFF: &str = "#version 330\nin vec3 w; in vec3 no; out vec4 o; uniform vec4 farbe; uniform vec4 ebene; uniform vec3 auge; uniform vec3 blick; uniform vec3 licht; uniform float rau; uniform vec2 ueb; uniform int innen;
vec3 srgb(vec3 c){ return mix(12.92*c, 1.055*pow(max(c,vec3(1e-6)),vec3(1./2.4))-.055, step(.0031308,c)); }
void main(){
 if(dot(ebene.xyz,w)+ebene.w<0.) discard;
 if(innen==1){ o=vec4(srgb(vec3(.694,.223,.024)),1.); return; }
 vec3 n=normalize(no); if(!gl_FrontFacing) n=-n; vec3 c=farbe.rgb;
 if(ueb.x>.5 && w.z>ueb.y+.25 && n.z<-.72) c=vec3(.85,.12,.05);
 vec3 v=length(blick)>.5?-blick:normalize(auge-w), l=licht, h=normalize(v+l); float nl=max(dot(n,l),0.), nv=max(dot(n,v),1e-3), nh=max(dot(n,h),0.);
 vec3 himmel=mix(vec3(.323,.352,.332),vec3(1.),.5*n.y+.5)*1.7;
 float a=rau*rau, a2=a*a, d=a2/(3.14159*pow(nh*nh*(a2-1.)+1.,2.)), vis=.5/max(nl*sqrt(nv*nv*(1.-a2)+a2)+nv*sqrt(nl*nl*(1.-a2)+a2),1e-4), f=.04+.96*pow(1.-max(dot(v,h),0.),5.);
 vec3 s=c*(himmel+2.2*nl)/3.14159*.95 + vec3(d*vis*f*nl*2.2) + himmel/3.14159*.035;
 o=vec4(srgb(s)*farbe.a,farbe.a); }";
const V_LINIE: &str = "#version 330\nlayout(location=0) in vec3 p; uniform mat4 m; uniform vec3 ort; uniform float vor; out vec3 w; void main(){ w=p+ort; gl_Position=m*vec4(w,1.); gl_Position.z-=vor*gl_Position.w; }";
const F_LINIE: &str = "#version 330\nin vec3 w; out vec4 o; uniform vec4 farbe; uniform vec4 ebene; void main(){ if(dot(ebene.xyz,w)+ebene.w<0.) discard; o=vec4(farbe.rgb*farbe.a,farbe.a); }";
const V_BILD: &str = "#version 330\nlayout(location=0) in vec3 p; layout(location=1) in vec3 n; uniform mat4 m; uniform vec3 ort; out vec2 u; void main(){ u=n.xy; gl_Position=m*vec4(p+ort,1.); }";
const F_BILD: &str = "#version 330\nin vec2 u; out vec4 o; uniform sampler2D t; void main(){ o=texture(t,u); }";

fn linear(c: Color32) -> [f32; 3] {
    let mut f = [c.r(), c.g(), c.b()].map(|x| { let x = x as f32 / 255.0; if x <= 0.04045 { x / 12.92 } else { ((x + 0.055) / 1.055).powf(2.4) } });
    let h = 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]; if h < 0.03 { let t = 0.035 - h; f = f.map(|x| x + (1.0 - x) * t) }      // fast schwarze Teile bleiben erkennbar
    f
}
impl Zeichner {
    pub fn neu(gl: &glow::Context) -> Result<Self, String> { unsafe {
        let p = |v: &str, f: &str| -> Result<glow::Program, String> {
            let p = gl.create_program()?; for (a, q) in [(glow::VERTEX_SHADER, v), (glow::FRAGMENT_SHADER, f)] { let s = gl.create_shader(a)?; gl.shader_source(s, q); gl.compile_shader(s); if !gl.get_shader_compile_status(s) { return Err(gl.get_shader_info_log(s)) } gl.attach_shader(p, s); }
            gl.link_program(p); if gl.get_program_link_status(p) { Ok(p) } else { Err(gl.get_program_info_log(p)) }
        };
        Ok(Self { stoff: p(V_STOFF, F_STOFF)?, linie: p(V_LINIE, F_LINIE)?, bild: p(V_BILD, F_BILD)?, netze: HashMap::new(), bilder: HashMap::new(), fluss: Self::lager(gl, &[], 6)? })
    } }
    fn bytes<T>(d: &[T]) -> &[u8] { unsafe { std::slice::from_raw_parts(d.as_ptr().cast(), std::mem::size_of_val(d)) } }
    unsafe fn lager(gl: &glow::Context, d: &[u8], breite: i32) -> Result<Lager, String> { unsafe {
        let (vao, vbo) = (gl.create_vertex_array()?, gl.create_buffer()?); gl.bind_vertex_array(Some(vao)); gl.bind_buffer(glow::ARRAY_BUFFER, Some(vbo)); gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, d, glow::STATIC_DRAW);
        gl.enable_vertex_attrib_array(0); gl.vertex_attrib_pointer_f32(0, 3, glow::FLOAT, false, breite * 4, 0); if breite == 6 { gl.enable_vertex_attrib_array(1); gl.vertex_attrib_pointer_f32(1, 3, glow::FLOAT, false, 24, 12); }
        Ok(Lager { vao, vbo, n: d.len() as i32 / (breite * 4), neu: true })
    } }
    unsafe fn hol<T>(&mut self, gl: &glow::Context, k: (u64, bool), d: &[T], breite: i32) -> i32 { unsafe {
        if !self.netze.contains_key(&k) { if let Ok(l) = Self::lager(gl, Self::bytes(d), breite) { self.netze.insert(k, l); } }
        let Some(l) = self.netze.get_mut(&k) else { return 0 }; l.neu = true; gl.bind_vertex_array(Some(l.vao)); l.n
    } }
    unsafe fn strom(&mut self, gl: &glow::Context, d: &[[f32; 6]]) { unsafe { gl.bind_vertex_array(Some(self.fluss.vao)); gl.bind_buffer(glow::ARRAY_BUFFER, Some(self.fluss.vbo)); gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, Self::bytes(d), glow::STREAM_DRAW); } }
    unsafe fn setz(gl: &glow::Context, p: glow::Program, s: &Szene, farbe: [f32; 4], ort: Vec3, schnitt: bool) { unsafe {
        gl.use_program(Some(p)); let u = |n: &str| gl.get_uniform_location(p, n); gl.uniform_matrix_4_f32_slice(u("m").as_ref(), false, &(s.projektion * s.sicht).to_cols_array()); gl.uniform_3_f32(u("ort").as_ref(), ort.x, ort.y, ort.z);
        gl.uniform_4_f32_slice(u("farbe").as_ref(), &farbe); let e = s.ebene.filter(|_| schnitt).unwrap_or(Vec4::new(0.0, 0.0, 0.0, 1.0)); gl.uniform_4_f32(u("ebene").as_ref(), e.x, e.y, e.z, e.w);
        gl.uniform_3_f32_slice(u("auge").as_ref(), &s.auge.to_array()); gl.uniform_3_f32_slice(u("blick").as_ref(), &s.blick.to_array()); gl.uniform_3_f32_slice(u("licht").as_ref(), &s.licht.to_array());
    } }
    /// Voraussetzung: Ausschnitt (Viewport, Scissor) ist gesetzt
    pub fn male(&mut self, gl: &glow::Context, s: &Szene) { unsafe {
        for l in self.netze.values_mut() { l.neu = false }
        gl.enable(glow::DEPTH_TEST); gl.depth_mask(true); gl.depth_func(glow::LEQUAL); gl.clear_depth_f32(1.0); gl.clear(glow::DEPTH_BUFFER_BIT); gl.enable(glow::CULL_FACE); gl.cull_face(glow::BACK); gl.front_face(glow::CCW); gl.enable(glow::BLEND); gl.blend_func(glow::ONE, glow::ONE_MINUS_SRC_ALPHA); gl.enable(glow::MULTISAMPLE);
        if !s.glas { self.koerper(gl, s, 1.0, true) }
        self.kanten(gl, s, true);
        for p in &s.platten {
            let op = if s.auge.z < p.ort.z { 0.18 } else { 1.0 }; let c = linear(Color32::from_rgb(0x3a, 0x3a, 0x43));
            Self::setz(gl, self.stoff, s, [c[0], c[1], c[2], op], p.ort - Vec3::Z * 0.25, false); gl.uniform_1_f32(gl.get_uniform_location(self.stoff, "rau").as_ref(), 0.95); gl.uniform_2_f32(gl.get_uniform_location(self.stoff, "ueb").as_ref(), 0.0, 0.0); gl.uniform_1_i32(gl.get_uniform_location(self.stoff, "innen").as_ref(), 0);
            gl.disable(glow::CULL_FACE); let n = self.hol(gl, (p.fnr, true), &p.flaeche, 6); gl.draw_arrays(glow::TRIANGLES, 0, n);
            gl.depth_mask(false);
            for (l, a) in [(&p.fein, 0.075), (&p.grob, 0.17)] { self.zuege(gl, s, l, glow::LINES, [1.0, 1.0, 1.0, a], p.ort) }
            if !p.sperre.is_empty() { self.zuege(gl, s, &p.sperre, glow::TRIANGLES, [0.753, 0.224, 0.169, 0.35], p.ort) }
            for q in &p.schrift {
                let t = self.textur(gl, q); gl.use_program(Some(self.bild)); gl.uniform_matrix_4_f32_slice(gl.get_uniform_location(self.bild, "m").as_ref(), false, &(s.projektion * s.sicht).to_cols_array()); gl.uniform_3_f32(gl.get_uniform_location(self.bild, "ort").as_ref(), p.ort.x, p.ort.y, p.ort.z);
                gl.active_texture(glow::TEXTURE0); gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.uniform_1_i32(gl.get_uniform_location(self.bild, "t").as_ref(), 0);
                let e = |a: f32, b: f32| [q.x + a * q.b, q.y + b * q.h, 0.005, a, 1.0 - b, 0.0]; self.strom(gl, &[e(0.0, 0.0), e(1.0, 0.0), e(1.0, 1.0), e(0.0, 0.0), e(1.0, 1.0), e(0.0, 1.0)]); gl.draw_arrays(glow::TRIANGLES, 0, 6);
            }
            gl.depth_mask(true); gl.enable(glow::CULL_FACE);
        }
        if s.achsen { for (a, c) in [(Vec3::X, [1.0, 0.35, 0.0, 1.0]), (Vec3::Y, [0.55, 1.0, 0.0, 1.0]), (Vec3::Z, [0.0, 0.55, 1.0, 1.0])] { self.zuege(gl, s, &[[0.0; 3], (a * 20.0).to_array()], glow::LINES, c, Vec3::ZERO) } }
        gl.depth_mask(false); if s.glas { self.koerper(gl, s, 0.3, true) } self.kanten(gl, s, false); self.koerper(gl, s, 1.0, false); gl.depth_mask(true);
        gl.disable(glow::CULL_FACE); gl.depth_mask(false);
        for (p, c, a, durch) in &s.hervor { if *durch { gl.disable(glow::DEPTH_TEST) } let d: Vec<[f32; 3]> = p.iter().map(|v| v.to_array()).collect(); self.zuege(gl, s, &d, glow::TRIANGLES, [c.r() as f32 / 255.0, c.g() as f32 / 255.0, c.b() as f32 / 255.0, *a], Vec3::ZERO); gl.enable(glow::DEPTH_TEST) }
        gl.depth_mask(true); gl.disable(glow::DEPTH_TEST); gl.bind_vertex_array(None); gl.use_program(None);
        if !s.klein { let weg: Vec<_> = self.netze.iter().filter(|x| !x.1.neu).map(|x| *x.0).collect(); for k in weg { if let Some(l) = self.netze.remove(&k) { gl.delete_vertex_array(l.vao); gl.delete_buffer(l.vbo) } } }
    } }
    /// `fest`: nur undurchsichtige Körper, sonst nur die durchsichtigen mit ihrer eigenen Deckkraft
    unsafe fn koerper(&mut self, gl: &glow::Context, s: &Szene, op: f32, fest: bool) { unsafe {
        for (n, teile, dk) in &s.netze {
            if (*dk >= 0.95) != fest { continue } let op = if fest { op } else { *dk };
            self.hol(gl, (n.nr, true), &n.ecken, 6);
            for (i, (farbe, ab, anz)) in teile.iter().enumerate() {
                let c = linear(*farbe); Self::setz(gl, self.stoff, s, [c[0], c[1], c[2], op], Vec3::ZERO, true); let u = |x: &str| gl.get_uniform_location(self.stoff, x);
                gl.uniform_1_f32(u("rau").as_ref(), 0.62); gl.uniform_2_f32(u("ueb").as_ref(), s.ueberhang.map_or(0.0, |_| 1.0), s.ueberhang.unwrap_or(0.0)); gl.uniform_1_i32(u("innen").as_ref(), 0);
                gl.enable(glow::POLYGON_OFFSET_FILL); gl.polygon_offset(1.0, 1.0); gl.draw_arrays(glow::TRIANGLES, *ab as i32 * 3, *anz as i32 * 3); gl.disable(glow::POLYGON_OFFSET_FILL);
                if i == 0 && s.ebene.is_some() && !s.glas && fest { gl.uniform_1_i32(u("innen").as_ref(), 1); gl.cull_face(glow::FRONT); gl.draw_arrays(glow::TRIANGLES, 0, n.ecken.len() as i32); gl.cull_face(glow::BACK) }
            }
        }
    } }
    unsafe fn kanten(&mut self, gl: &glow::Context, s: &Szene, fest: bool) { unsafe {
        if !s.linien { return }
        for (n, _, dk) in &s.netze { if n.linien.is_empty() || (*dk >= 0.95) != fest { continue } Self::setz(gl, self.linie, s, [0.106, 0.129, 0.118, (if n.exakt { 0.75 } else { 0.35 }) * if fest { 1.0 } else { 0.5 }], Vec3::ZERO, true); gl.uniform_1_f32(gl.get_uniform_location(self.linie, "vor").as_ref(), 0.0); let z = self.hol(gl, (n.nr, false), &n.linien, 3); gl.draw_arrays(glow::LINES, 0, z) }
    } }
    unsafe fn zuege(&mut self, gl: &glow::Context, s: &Szene, d: &[[f32; 3]], art: u32, farbe: [f32; 4], ort: Vec3) { unsafe {
        let d: Vec<[f32; 6]> = d.iter().map(|p| [p[0], p[1], p[2], 0.0, 0.0, 0.0]).collect(); Self::setz(gl, self.linie, s, farbe, ort, false); gl.uniform_1_f32(gl.get_uniform_location(self.linie, "vor").as_ref(), if art == glow::TRIANGLES { 2e-5 } else { 0.0 }); self.strom(gl, &d); gl.draw_arrays(art, 0, d.len() as i32)
    } }
    unsafe fn textur(&mut self, gl: &glow::Context, q: &Schrift) -> Tex { unsafe {
        *self.bilder.entry(q.nr).or_insert_with(|| {
            let t = gl.create_texture().unwrap(); gl.bind_texture(glow::TEXTURE_2D, Some(t)); gl.pixel_store_i32(glow::UNPACK_ALIGNMENT, 1);
            gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA8 as i32, q.bild.width() as i32, q.bild.height() as i32, 0, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelUnpackData::Slice(Some(q.bild.as_raw()))); gl.generate_mipmap(glow::TEXTURE_2D);
            gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_MIN_FILTER, glow::LINEAR_MIPMAP_LINEAR as i32); gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_MAG_FILTER, glow::LINEAR as i32); for w in [glow::TEXTURE_WRAP_S, glow::TEXTURE_WRAP_T] { gl.tex_parameter_i32(glow::TEXTURE_2D, w, glow::CLAMP_TO_EDGE as i32) } t
        })
    } }
    /// Szene in ein Bild mit durchsichtigem Grund zeichnen (Vorschaubilder)
    pub fn bild(&mut self, gl: &glow::Context, s: &Szene, b: i32, h: i32) -> Option<image::RgbaImage> { unsafe {
        let ziel = |abtast: i32, tiefe: bool| -> Option<_> {
            let f = gl.create_framebuffer().ok()?; gl.bind_framebuffer(glow::FRAMEBUFFER, Some(f)); let mut r = vec![];
            for (art, an) in [(glow::RGBA8, glow::COLOR_ATTACHMENT0), (glow::DEPTH_COMPONENT24, glow::DEPTH_ATTACHMENT)].into_iter().take(1 + tiefe as usize) { let x = gl.create_renderbuffer().ok()?; gl.bind_renderbuffer(glow::RENDERBUFFER, Some(x)); gl.renderbuffer_storage_multisample(glow::RENDERBUFFER, abtast, art, b, h); gl.framebuffer_renderbuffer(glow::FRAMEBUFFER, an, glow::RENDERBUFFER, Some(x)); r.push(x) }
            (gl.check_framebuffer_status(glow::FRAMEBUFFER) == glow::FRAMEBUFFER_COMPLETE).then_some((f, r))
        };
        let (fein, glatt) = (ziel(4, true)?, ziel(0, false)?); let mut alt = [0; 4]; gl.get_parameter_i32_slice(glow::VIEWPORT, &mut alt); let sch = gl.is_enabled(glow::SCISSOR_TEST);
        gl.bind_framebuffer(glow::FRAMEBUFFER, Some(fein.0)); gl.disable(glow::SCISSOR_TEST); gl.viewport(0, 0, b, h); gl.clear_color(0.0, 0.0, 0.0, 0.0); gl.clear(glow::COLOR_BUFFER_BIT); self.male(gl, s);
        gl.bind_framebuffer(glow::READ_FRAMEBUFFER, Some(fein.0)); gl.bind_framebuffer(glow::DRAW_FRAMEBUFFER, Some(glatt.0)); gl.blit_framebuffer(0, 0, b, h, 0, 0, b, h, glow::COLOR_BUFFER_BIT, glow::NEAREST);
        gl.bind_framebuffer(glow::READ_FRAMEBUFFER, Some(glatt.0)); let mut px = vec![0u8; (b * h * 4) as usize]; gl.read_pixels(0, 0, b, h, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelPackData::Slice(Some(&mut px)));
        gl.bind_framebuffer(glow::FRAMEBUFFER, None); gl.viewport(alt[0], alt[1], alt[2], alt[3]); if sch { gl.enable(glow::SCISSOR_TEST) }
        for (f, r) in [fein, glatt] { gl.delete_framebuffer(f); for x in r { gl.delete_renderbuffer(x) } }
        for p in px.chunks_exact_mut(4) { if p[3] > 0 { for i in 0..3 { p[i] = (p[i] as u32 * 255 / p[3] as u32).min(255) as u8 } } }
        image::RgbaImage::from_raw(b as u32, h as u32, px).map(|i| image::imageops::flip_vertical(&i))
    } }
}
