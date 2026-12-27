// What happens to a picture after it's drawn: soft shadows where things meet, a glow round
// anything bright, a little blur in front of and behind the subject, and film-like colour.
// Three.js draws the scene once into a floating-point picture; everything here works on that.
import * as T from '../vendor/three/three.module.min.js';

const VERT = 'out vec2 v; void main(){ v = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(v * 2. - 1., 0., 1.); }';
const pass = (uniforms, frag) => new T.ShaderMaterial({ glslVersion: T.GLSL3, uniforms, vertexShader: VERT, fragmentShader: `precision highp float; in vec2 v; out vec4 o;\n${frag}`, depthTest: false, depthWrite: false, blending: T.NoBlending });
const u = (value) => ({ value });

// Where a corner is dark because other things crowd round it.
const OCCLUDE = `
uniform sampler2D tDepth; uniform mat4 uInv; uniform vec4 uP; uniform vec2 uPx; uniform float uR; uniform float uK;
vec3 at(vec2 q){ float d = texture(tDepth, q).r; vec4 p = uInv * vec4(q * 2. - 1., d * 2. - 1., 1.); return p.xyz / p.w; }
void main(){
  float d0 = texture(tDepth, v).r;
  if (d0 >= .99999) { o = vec4(1.); return; }
  vec3 p = at(v);
  vec3 l = p - at(v - vec2(uPx.x, 0.)), r = at(v + vec2(uPx.x, 0.)) - p, b = p - at(v - vec2(0., uPx.y)), t = at(v + vec2(0., uPx.y)) - p;
  vec3 dx = abs(l.z) < abs(r.z) ? l : r, dy = abs(b.z) < abs(t.z) ? b : t;
  vec3 n = normalize(cross(dx, dy));
  float spin = 6.2831 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715))));
  float reach = uR * uP.x / max(1., -p.z), sum = 0.;
  for (int i = 0; i < 14; i++) {
    float f = (float(i) + .5) / 14., a = float(i) * 2.39996 + spin;
    vec3 w = at(v + vec2(cos(a), sin(a) * uP.y) * reach * f) - p;
    float q = dot(w, w);
    sum += max(0., dot(w, n) - .02 * uR) / (q + uR * .6) * smoothstep(uR * uR * 2.4, 0., q);
  }
  o = vec4(clamp(1. - uK * sum * uR * .11, 0., 1.), 0., 0., 1.);
}`;
const SMOOTH = `
uniform sampler2D t; uniform sampler2D tDepth; uniform vec2 uPx; uniform vec2 uNF;
float z(vec2 q){ float d = texture(tDepth, q).r; return uNF.x * uNF.y / (uNF.y - d * (uNF.y - uNF.x)); }
void main(){
  float c = z(v), s = 0., n = 0.;
  for (int x = -2; x <= 2; x++) for (int y = -2; y <= 2; y++) { vec2 q = v + vec2(x, y) * uPx; float k = exp(-abs(z(q) - c) * .12); s += texture(t, q).r * k; n += k; }
  o = vec4(s / n, 0., 0., 1.);
}`;
// Half the size each time, thirteen samples, so nothing flickers.
const DOWN = `
uniform sampler2D t; uniform vec2 uPx; uniform float uFirst;
vec3 s(float x, float y){ vec3 c = min(texture(t, v + vec2(x, y) * uPx).rgb, vec3(24.)); return uFirst > .5 ? c / (1. + max(c.r, max(c.g, c.b)) * .12) : c; }
void main(){
  vec3 e = s(0., 0.);
  vec3 c = e * .125 + (s(-2., 2.) + s(2., 2.) + s(-2., -2.) + s(2., -2.)) * .03125 + (s(0., 2.) + s(-2., 0.) + s(2., 0.) + s(0., -2.)) * .0625 + (s(-1., 1.) + s(1., 1.) + s(-1., -1.) + s(1., -1.)) * .125;
  o = vec4(max(c, 0.), 1.);
}`;
const UP = `
uniform sampler2D t; uniform sampler2D tSame; uniform vec2 uPx; uniform float uSpread;
vec3 s(float x, float y){ return texture(t, v + vec2(x, y) * uPx).rgb; }
void main(){
  vec3 c = s(0., 0.) * 4. + (s(-1., 0.) + s(1., 0.) + s(0., -1.) + s(0., 1.)) * 2. + s(-1., -1.) + s(1., -1.) + s(-1., 1.) + s(1., 1.);
  o = vec4(mix(texture(tSame, v).rgb, c / 16., uSpread), 1.);
}`;
const FINISH = `
uniform sampler2D t, tAO, tGlow, tSoft, tSofter, tDepth;
uniform vec4 uMix;     // shade, glow, vignette, grain
uniform vec4 uLens;    // focus distance, how much stays sharp, strength, tilt-shift strength
uniform vec4 uGrade;   // exposure, contrast, saturation, time
uniform vec3 uShadowTint, uLightTint; uniform vec2 uNF; uniform vec2 uCentre; uniform float uAspect;
float z(vec2 q){ float d = texture(tDepth, q).r; return uNF.x * uNF.y / (uNF.y - d * (uNF.y - uNF.x)); }
vec3 film(vec3 c){ // the usual film curve
  c = mat3(.59719, .076, .0284, .35458, .90834, .13383, .04823, .01566, .83777) * c;
  c = (c * (c + .0245786) - .000090537) / (c * (.983729 * c + .4329510) + .238081);
  return clamp(mat3(1.60475, -.10208, -.00327, -.53108, 1.10813, -.07276, -.07367, -.00605, 1.07602) * c, 0., 1.);
}
vec3 plain(vec3 c){ // keeps colours true, and only rolls off the very brightest
  float x = min(c.r, min(c.g, c.b)), off = x < .08 ? x - 6.25 * x * x : .04; c -= off;
  float p = max(c.r, max(c.g, c.b)); if (p < .76) return c;
  float n = 1. - .0576 / (p + .24 - .76); c *= n / p; return mix(c, vec3(n), 1. - 1. / (.15 * (p - n) + 1.));
}
float hash(vec2 p){ vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main(){
  vec3 c = texture(t, v).rgb;
  float ao = texture(tAO, v).r, lum = dot(c, vec3(.2126, .7152, .0722));
  c *= mix(1., mix(ao, 1., clamp(lum * .55, 0., 1.)), uMix.x);
  float far = uLens.z > 0. ? smoothstep(uLens.y, uLens.y * 4., abs(z(v) - uLens.x)) * uLens.z : 0.;
  far = clamp(max(far, smoothstep(.30, .62, abs(v.y - uCentre.y)) * uLens.w), 0., 1.);
  if (far > .002) { vec3 a = texture(tSoft, v).rgb, b = texture(tSofter, v).rgb; c = far < .5 ? mix(c, a, far * 2.) : mix(a, b, far * 2. - 1.); }
  c = mix(c, texture(tGlow, v).rgb, uMix.y);
  c = max(c, 0.) * uGrade.x;
  c = mix(plain(c), film(c * 1.6), .38);
  float k = dot(c, vec3(.2126, .7152, .0722));
  c = mix(vec3(k), c, uGrade.z);
  c = clamp((c - .5) * uGrade.y + .5, 0., 1.);
  c *= mix(uShadowTint, uLightTint, smoothstep(0., .75, k));
  vec2 q = (v - uCentre) * vec2(min(uAspect, 1.7) / 1.4, 1.);
  c *= 1. - uMix.z * smoothstep(.22, .98, length(q));
  c = mix(c * 12.92, 1.055 * pow(max(c, 0.), vec3(1. / 2.4)) - .055, step(.0031308, c));
  o = vec4(c + (hash(gl_FragCoord.xy + fract(uGrade.w) * 311.) - .5) * uMix.w, 1.);
}`;

const STEPS = 5;

export class Post {
  static can(gl) { return gl.extensions.has('EXT_color_buffer_float') || gl.extensions.has('EXT_color_buffer_half_float'); }

  constructor(gl, { shade = true } = {}) {
    this.gl = gl;
    this.shade = shade;
    this.look = { shade: 0.8, glow: 0.055, vignette: 0.42, grain: 0.022, exposure: 1, contrast: 1.04, saturation: 1.06, reach: 24, dark: 1.05, focus: 0, sharp: 500, blur: 0, tiltShift: 0.55, shadowTint: [0.97, 0.98, 1.04], lightTint: [1.02, 1.0, 0.97], centre: [0.5, 0.5] };
    this.tri = new T.Mesh(new T.BufferGeometry().setAttribute('position', new T.BufferAttribute(new Float32Array(9), 3)));
    this.tri.frustumCulled = false;
    this.flat = new T.Scene();
    this.flat.add(this.tri);
    this.eye = new T.Camera();
    // bright colours in 32 bits a pixel instead of 64, where the graphics card can do it
    const lean = T.UnsignedInt101111Type && gl.extensions.has('EXT_color_buffer_float') ? { type: T.UnsignedInt101111Type, format: T.RGBFormat } : { type: T.HalfFloatType };
    const half = { ...lean, depthBuffer: false, minFilter: T.LinearFilter, magFilter: T.LinearFilter };
    this.main = new T.WebGLRenderTarget(4, 4, { ...lean, samples: 4, depthTexture: new T.DepthTexture(4, 4, T.UnsignedIntType) });
    this.ao = [0, 1].map(() => new T.WebGLRenderTarget(2, 2, { depthBuffer: false, minFilter: T.LinearFilter, magFilter: T.LinearFilter }));
    this.down = Array.from({ length: STEPS }, () => new T.WebGLRenderTarget(2, 2, half));
    this.up = Array.from({ length: STEPS - 1 }, () => new T.WebGLRenderTarget(2, 2, half));
    this.white = new T.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1);
    this.white.needsUpdate = true;
    const depth = u(this.main.depthTexture);
    const nf = u(new T.Vector2());
    this.m = {
      occlude: pass({ tDepth: depth, uInv: u(new T.Matrix4()), uP: u(new T.Vector4()), uPx: u(new T.Vector2()), uR: u(24), uK: u(1.5) }, OCCLUDE),
      smooth: pass({ t: u(null), tDepth: depth, uPx: u(new T.Vector2()), uNF: nf }, SMOOTH),
      down: pass({ t: u(null), uPx: u(new T.Vector2()), uFirst: u(0) }, DOWN),
      up: pass({ t: u(null), tSame: u(null), uPx: u(new T.Vector2()), uSpread: u(0.62) }, UP),
      finish: pass({ t: u(this.main.texture), tAO: u(this.white), tGlow: u(this.up[0].texture), tSoft: u(this.down[0].texture), tSofter: u(this.down[1].texture), tDepth: depth, uMix: u(new T.Vector4()), uLens: u(new T.Vector4()),
        uGrade: u(new T.Vector4()), uShadowTint: u(new T.Vector3()), uLightTint: u(new T.Vector3()), uNF: nf, uCentre: u(new T.Vector2(0.5, 0.5)), uAspect: u(1) }, FINISH),
    };
  }

  setSize(w, h) {
    const [W, H] = [Math.max(2, Math.round(w)), Math.max(2, Math.round(h))];
    if (this.w === W && this.h === H) return;
    this.w = W;
    this.h = H;
    this.main.setSize(W, H);
    for (const a of this.ao) a.setSize(Math.ceil(W / 2), Math.ceil(H / 2));
    for (let i = 0; i < STEPS; i++) { const k = 2 ** (i + 1); const s = [Math.max(2, Math.ceil(W / k)), Math.max(2, Math.ceil(H / k))]; this.down[i].setSize(...s); this.up[i]?.setSize(...s); }
  }

  _run(mat, to) {
    this.tri.material = mat;
    this.gl.setRenderTarget(to);
    this.gl.render(this.flat, this.eye);
  }

  render(scene, cam, time = 0) {
    const { gl, m, look } = this;
    gl.setRenderTarget(this.main);
    gl.clear();
    gl.render(scene, cam);
    const was = gl.autoClear;
    gl.autoClear = false;
    m.finish.uniforms.uNF.value.set(cam.near, cam.far);
    const P = cam.projectionMatrix.elements;
    if (this.shade && look.shade > 0) {
      const a = m.occlude.uniforms;
      a.uInv.value.copy(cam.projectionMatrixInverse);
      a.uP.value.set(P[0] * 0.5, P[5] / P[0], 0, 0);
      a.uPx.value.set(2 / this.w, 2 / this.h);
      a.uR.value = look.reach;
      a.uK.value = look.dark;
      this._run(m.occlude, this.ao[0]);
      m.smooth.uniforms.t.value = this.ao[0].texture;
      m.smooth.uniforms.uPx.value.set(2 / this.w, 2 / this.h);
      this._run(m.smooth, this.ao[1]);
      m.finish.uniforms.tAO.value = this.ao[1].texture;
    } else m.finish.uniforms.tAO.value = this.white;
    let from = this.main;
    for (let i = 0; i < STEPS; i++) {
      m.down.uniforms.t.value = from.texture;
      m.down.uniforms.uPx.value.set(1 / from.width, 1 / from.height);
      m.down.uniforms.uFirst.value = i ? 0 : 1;
      this._run(m.down, this.down[i]);
      from = this.down[i];
    }
    for (let i = STEPS - 2; i >= 0; i--) {
      m.up.uniforms.t.value = from.texture;
      m.up.uniforms.tSame.value = this.down[i].texture;
      m.up.uniforms.uPx.value.set(1.4 / from.width, 1.4 / from.height);
      this._run(m.up, this.up[i]);
      from = this.up[i];
    }
    const f = m.finish.uniforms;
    f.uMix.value.set(this.shade ? look.shade : 0, look.glow, look.vignette, look.grain);
    f.uLens.value.set(look.focus, look.sharp, look.blur, look.tiltShift);
    f.uGrade.value.set(look.exposure * 1.06, look.contrast, look.saturation, time);
    f.uShadowTint.value.set(...look.shadowTint);
    f.uLightTint.value.set(...look.lightTint);
    f.uCentre.value.set(...look.centre);
    f.uAspect.value = this.w / this.h;
    this._run(m.finish, null);
    gl.autoClear = was;
  }

  dispose() {
    for (const t of [this.main, ...this.ao, ...this.down, ...this.up]) t.dispose();
    this.main.depthTexture?.dispose();
    for (const m of Object.values(this.m)) m.dispose();
    this.white.dispose();
    this.tri.geometry.dispose();
  }
}
