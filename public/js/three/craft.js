// One material for everything that's built, and it draws like a comic: flat colour, two tones,
// shade printed as dots, and ink round the edges. Shapes carry a colour and a kind (brick, slate,
// planks, leaf, a lit window…): 'brick:#a2604c' is all a model has to say, and there are no picture files.
// There are no reflections, no film effects and nothing is drawn twice except the ink, so it's cheap.
import * as T from '../vendor/three/three.module.min.js';

export const KINDS = { plain: 0, brick: 1, slate: 2, plank: 3, stone: 4, leaf: 5, metal: 6, glow: 7, fire: 8, grass: 9, cloth: 10, plaster: 11, snow: 12, gold: 13, glass: 14, bark: 15, rock: 16, coal: 17, thatch: 18, paving: 19, sand: 20, lacquer: 21, water: 22, earth: 23, leather: 24, flag: 25, plate: 26, ice: 27, rows: 28, field: 29, wild: 30 };
/** What a whole scene shares. The stage sets these before it draws (see sky.js for the values). */
export const INK = {
  uLit: { value: new T.Color('#fff8ea') }, uShade: { value: new T.Color('#6b5a94') }, uInk: { value: new T.Color('#140d18') },
  uOrigin: { value: new T.Vector2() }, uPx: { value: 1 }, uDot: { value: 5.2 }, uVivid: { value: 1.22 },
};
/** One clock for everything that sways or flickers. */
export const clock = { value: 0 };

// Noise comes from a small block of it made once: one look-up instead of dozens of sums for every pixel.
// Red is one octave, green is three of them added up; both tile, and get smoother with distance by themselves.
const SIZE = 48;
let block = null;
export function noiseBlock() {
  if (block) return block;
  const n = SIZE;
  const raw = new Float32Array(n ** 3);
  let seed = 20261;
  for (let i = 0; i < raw.length; i++) { seed = (seed * 16807) % 2147483647; raw[i] = seed / 2147483647; }
  const at = (x, y, z) => raw[(((x % n) + n) % n) + n * (((y % n) + n) % n) + n * n * (((z % n) + n) % n)];
  const s = (t) => t * t * (3 - 2 * t);
  const smooth = (x, y, z) => { const [i, j, k] = [Math.floor(x), Math.floor(y), Math.floor(z)]; const [f, g, h] = [s(x - i), s(y - j), s(z - k)]; const m = (a, b, t) => a + (b - a) * t; return m(m(m(at(i, j, k), at(i + 1, j, k), f), m(at(i, j + 1, k), at(i + 1, j + 1, k), f), g), m(m(at(i, j, k + 1), at(i + 1, j, k + 1), f), m(at(i, j + 1, k + 1), at(i + 1, j + 1, k + 1), f), g), h); };
  const data = new Uint8Array(raw.length * 2);
  for (let z = 0, p = 0; z < n; z++) for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    data[p++] = raw[x + n * y + n * n * z] * 255;
    // the green block is twice as fine as it is wide, so three octaves fit
    data[p++] = (smooth(x / 4, y / 4, z / 4) * 0.55 + smooth(x / 2 + 5, y / 2, z / 2) * 0.3 + at(x + 11, y + 3, z) * 0.15) * 255;
  }
  block = new T.Data3DTexture(data, n, n, n);
  Object.assign(block, { format: T.RGFormat, type: T.UnsignedByteType, minFilter: T.LinearMipmapLinearFilter, magFilter: T.LinearFilter, wrapS: T.RepeatWrapping, wrapT: T.RepeatWrapping, wrapR: T.RepeatWrapping, generateMipmaps: true, unpackAlignment: 1, needsUpdate: true });
  block.userData = { shared: true };
  return block;
}
/** When a view closes: let go of its copy. (Every renderer that has used a texture is remembered by it, and with it everything that view ever drew. Views still open simply load it again.) */
export function forgetNoise() { block?.dispose(); }
const NOISE = `
uniform highp sampler3D uNoise;
float ch(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float cn(vec3 x){ return texture(uNoise, x / ${SIZE}.).r; }
float cf(vec3 x){ return texture(uNoise, x * 4. / ${SIZE}.).g; }
`;
/** Shade printed as dots: 1 where there's ink. `amount` 0 to 1; the dots belong to the page, so they move with the board and not over it. */
export const DOTS = `
uniform vec2 uOrigin; uniform float uPx, uDot;
float dots(float amount, float size){
  vec2 q = (gl_FragCoord.xy - uOrigin) / (uPx * uDot * size); q = mat2(.7071, .7071, -.7071, .7071) * q;
  float d = length(fract(q) - .5), r = sqrt(clamp(amount, 0., 1.)) * .72, aa = .75 / (uPx * uDot * size);
  return r < .04 ? 0. : 1. - smoothstep(r - aa, r + aa, d);
}
`;
const SURFACE = `
// c: colour, e: light of its own, l: how much ink is drawn here, s: how shiny
struct Craft { vec3 c; vec3 e; float l; float s; };
// courses of blocks: x is 0 in the joint and 1 inside a block, y and z are a random number for each block
vec3 blocks(vec2 q, vec2 size, float gap, float shift){
  vec2 g = q / size; float row = floor(g.y); g.x += shift * mod(row, 2.); vec2 id = floor(g), f = fract(g);
  vec2 e = min(f, 1. - f) * size; float in_ = smoothstep(0., gap, min(e.x, e.y));
  return vec3(in_, ch(vec3(id, 3.)), ch(vec3(id, 9.)));
}
float cut(float at, float v){ float w = fwidth(v) * .75 + 1e-5; return smoothstep(at - w, at + w, v); } // a clean edge at any size
// the ground's colours run into each other from corner to corner; this puts a clean inked edge between them
vec3 bands(vec3 c, out float first, out float line){
  float a = distance(c, uBand[0]), b = distance(c, uBand[1]), d = distance(c, uBand[2]);
  float v = a - b, m = min(a, b) - d; float w1 = fwidth(v) * .8 + 1e-6, w2 = fwidth(m) * .8 + 1e-6;
  float t = smoothstep(-w1, w1, v), u = smoothstep(-w2, w2, m); first = (1. - t) * (1. - u);
  line = max((1. - smoothstep(w1 * 1.2, w1 * 2.6, abs(v))) * (1. - u) * step(min(a, b), .3), 1. - smoothstep(w2 * 1.2, w2 * 2.6, abs(m)));
  return mix(mix(uBand[0], uBand[1], t), uBand[2], u);
}
Craft craft(int kind, vec3 c, vec3 p, vec3 n, vec3 w){
  Craft s; float first = 1.; s.e = vec3(0.); s.l = 0.; s.s = 0.;
  if (kind >= 29) { float ln; c = bands(c, first, ln); s.l = ln * .6; }
  s.c = c;
  if (kind == 30) { float g = cf(vec3(w.xy * .012, 2.)); s.c = c * (.95 + .09 * cut(.52, g)) * (1. - .06 * cut(.6, 1. - g)); return s; }
  if (kind == 0 || kind == 10 || kind == 24) return s;
  vec3 a = abs(n.z) > .92 ? vec3(1., 0., 0.) : normalize(vec3(-n.y, n.x, 0.));
  vec3 b = cross(n, a);
  vec2 q = vec2(dot(p, a), dot(p, b)) * uGrain;
  vec3 P = p * uGrain;
  float px = max(length(fwidth(q)), 1e-4);          // how big a pixel is on this surface
  #define SHOW(size) (1. - smoothstep(.12, .42, px / (size)))
  if (kind == 1) { float k = SHOW(2.3); vec3 t = blocks(q, vec2(5.2, 2.3), min(.5, px * 2.4), .5); float here = cut(.5, cf(P * .09)); s.c = c * mix(1., .84, step(.78, t.y) * k); s.l = (1. - t.x) * k * here * .62; }
  else if (kind == 2) { float k = SHOW(2.6); vec3 t = blocks(q, vec2(3.1, 2.6), min(.3, px * 2.4), .5); s.c = c * mix(1., mix(.86, 1.12, step(.5, t.z)), step(.7, t.y) * k); s.l = (1. - smoothstep(0., min(.5, px * 2.4), fract(q.y / 2.6) * 2.6)) * k * .5; }
  else if (kind == 3) { float k = SHOW(3.2); float id = floor(q.x / 3.2), f = fract(q.x / 3.2) * 3.2; s.c = c * mix(1., mix(.88, 1.1, step(.5, ch(vec3(id, 1., 1.)))), k); s.l = (1. - smoothstep(0., min(.42, px * 2.2), min(f, 3.2 - f))) * k * .6; }
  else if (kind == 4 || kind == 19) { vec2 z = kind == 4 ? vec2(7.4, 4.2) : vec2(6.4, 5.); float k = SHOW(z.y); vec3 t = blocks(q, z, min(.5, px * 2.4), .42); float here = cut(.47, cf(P * .06)); s.c = c * mix(1., mix(.9, 1.08, step(.5, t.z)), step(.6, t.y) * k); s.l = (1. - t.x) * k * here * .5; }
  else if (kind == 5) { float g = cf(P * .42); s.c = c * (.86 + .3 * cut(.52, g)) * (1. - .2 * cut(.6, 1. - g)); }
  else if (kind == 6) { s.c = c * (1. + .34 * cut(.72, fract(q.x * .06 + q.y * .1 + .2))); s.s = .6; }
  else if (kind == 7) { s.c = mix(vec3(.13, .2, .34), c, .22); s.e = c * min(1.25, uGlow * .62); }
  else if (kind == 8) { float f = cn(vec3(P.xy * .5, P.z * .4 - uTime * 2.6)); s.c = vec3(0.); s.e = mix(c * .95, min(c * 1.5 + vec3(.3, .32, .1), vec3(1.2)), cut(.52, f)) * min(1., uGlow); }
  else if (kind == 9) {
    float big = cf(vec3(w.xy * .011, 1.)); s.c = c * (.95 + .1 * cut(.53, big)) * (1. - .075 * cut(.6, 1. - big));
    float k = SHOW(3.4); if (k > 0.) { vec2 g = w.xy / 15., i = floor(g), f = (fract(g) - .5) * 15.; float r = ch(vec3(i, 2.)); f -= (vec2(ch(vec3(i, 4.)), ch(vec3(i, 6.))) - .5) * 9.;
      float t = 1. - smoothstep(.0, .42, abs(abs(f.x) - f.y * .55 - .2) ); s.c *= 1. - .22 * t * step(0., f.y) * step(f.y, 2.6) * step(.45, r) * k; }
  }
  else if (kind == 11) { s.c = c * (1. - .1 * cut(.6, cf(P * .07))); }
  else if (kind == 12) { s.c = c * mix(vec3(1.), vec3(.86, .91, 1.), cut(.55, cf(P * .11))); }
  else if (kind == 13) { s.c = c * (1. + .36 * cut(.7, fract(q.x * .05 + q.y * .09 + .35))); s.s = 1.; }
  else if (kind == 14) { float t = fract((q.x + q.y) * .07); s.c = mix(c, vec3(1.), .55 * cut(.62, t) * (1. - cut(.84, t))); s.s = 1.; }
  else if (kind == 15) { s.c = c * mix(.86, 1.1, cut(.5, cn(vec3(P.xy * 1.3, P.z * .2)))); }
  else if (kind == 16) { float g = cf(P * .1); s.c = c * mix(.84, 1.08, cut(.5, g)); }
  else if (kind == 17) { s.c = c * mix(.9, 1.35, cut(.66, cn(P * .5))); }
  else if (kind == 18) { float k = SHOW(1.3); float g = cn(vec3(q.x * 1.7, q.y * .3, 1.)); s.c = c * mix(1., mix(.84, 1.06, cut(.5, g)), k); }
  else if (kind == 20) { float g = cf(vec3(w.xy * .016, 2.)); s.c = c * (.96 + .08 * cut(.52, g)); float k = SHOW(2.6); if (k > 0.) { vec2 g2 = w.xy / 9., i = floor(g2); float r = ch(vec3(i, 2.)); s.c *= 1. - .2 * k * step(.6, r) * (1. - smoothstep(.45, .7, length((fract(g2) - .5) * 9. - (r - .8) * 12.))); } }
  else if (kind == 21) { s.s = .8; }
  else if (kind == 22) {
    float sea = step(uFields, -.5); if (sea > .5) { float ln; s.c = c = bands(c, first, ln); } // open water: three clean blues, and only a few waves
    vec2 f = w.xy * mix(.034, .021, sea); float t = uTime * .22; float a1 = cn(vec3(f * 2. + vec2(t * .8, t * .3), t * .5)), a2 = cn(vec3(f * 3.1 - vec2(t * .6, t), t * .6)); float v = a1 * .62 + a2 * .38;
    s.c = c * (.93 + .15 * cut(.5, cf(vec3(w.xy * .007, 3.)))); float e = abs(v - .5), wd = fwidth(v) + 1e-5; float line = 1. - smoothstep(.012, .012 + wd * 1.3, e); s.c = mix(s.c, vec3(.93, .98, 1.), line * mix(.7, .5, sea) * SHOW(9.) * cut(mix(.53, .75, sea), a2)); }
  else if (kind == 23) { float g = cf(vec3(w.xy * .03, 1.)); s.c = c * mix(.9, 1.06, cut(.5, g)); }
  else if (kind == 25) { s.c = c * (1. - .14 * cut(.5, fract(p.x * .11 - uTime * .7 * uSway + .2))); }
  else if (kind == 26) { vec2 z = vec2(8.6, 6.8); float k = SHOW(3.4); vec3 t = blocks(q, z, min(.4, px * 2.4), .5); s.c = c * mix(1., mix(.9, 1.1, step(.5, t.y)), k); s.l = (1. - t.x) * k * .5; s.s = .5; }
  else if (kind == 27) { s.c = mix(c, vec3(.96, .99, 1.), .5 * cut(.6, cf(P * .1))); s.s = .7; }
  else if (kind == 29) { // farmland from above: crooked fields, some ploughed, with hedges between them
    vec2 z = vec2(96., 70.); vec2 g = vec2(w.x + w.y * -.24, w.y - w.x * .14) / z + (vec2(cf(vec3(w.xy * .0042, 1.)), cf(vec3(w.xy * .0042, 6.))) - .5) * 1.1;
    vec2 i = floor(g), f = fract(g); vec2 e2 = min(f, 1. - f) * z; float r = ch(vec3(i, 5.)); float away = min(e2.x, e2.y);
    vec3 tone = r < .16 ? vec3(1.36, 1.12, .62) : r < .3 ? vec3(1.14, 1.08, .72) : r < .5 ? vec3(.86, .92, .9) : r < .68 ? vec3(1.1, 1.08, 1.02) : vec3(1.);
    float flat_ = step(.93, n.z) * first; s.c = c * mix(vec3(1.), tone, flat_ * uFields);
    if (r < .3 && flat_ * uFields > 0.) { float a_ = sin((r < .1 ? w.x : w.y + w.x * .2) * .9); s.c *= 1. - .13 * cut(.35, a_) * step(3., away) * SHOW(5.); }
    float ed = ch(vec3(i + (e2.x < e2.y ? vec2(step(.5, f.x), 0.) : vec2(0., step(.5, f.y))), 8.)); float hedge = (1. - cut(1.1 + .7 * cn(vec3(w.xy * .22, 1.)), away)) * step(.3, ed) * flat_ * uFields; s.c = mix(s.c, c * vec3(.5, .62, .55), hedge);
    vec2 g3 = w.xy / 17., i3 = floor(g3), f3 = (fract(g3) - .5) * 17.; float r3 = ch(vec3(i3, 2.)); f3 -= (vec2(ch(vec3(i3, 4.)), ch(vec3(i3, 6.))) - .5) * 10.; float t = 1. - smoothstep(0., .42, abs(abs(f3.x) - f3.y * .55 - .2)); s.c *= 1. - .24 * t * step(0., f3.y) * step(f3.y, 2.6) * step(.55, r3) * step(.3, r) * SHOW(3.4);
  }
  else if (kind == 28) { float a_ = sin((w.x * .52 + w.y * .86) * .62); s.c = c * mix(1., mix(.86, 1.06, cut(0., a_)), 1. - smoothstep(.3, 1.6, px * .5)); }
  return s;
}`;

const LIGHT = `
  vec3 sunTo = directionalLights[0].direction;
  float sun = dot(normal, sunTo), open_ = 1.;
  #if defined(USE_SHADOWMAP) && NUM_DIR_LIGHT_SHADOWS > 0
    DirectionalLightShadow ds = directionalLightShadows[0];
    if (receiveShadow) open_ = smoothstep(.32, .68, getShadow(directionalShadowMap[0], ds.shadowMapSize, ds.shadowIntensity, ds.shadowBias, ds.shadowRadius, vDirectionalShadowCoord[0]));
  #endif
  float soft = smoothstep(-.12, .46, sun);
  float dark = max(dots(1. - soft, 1.) * step(soft, .985), 1. - open_);
  vec3 body = diffuseColor.rgb;
  float lum = dot(body, vec3(.3, .59, .11)), hi = max(body.r, max(body.g, body.b)), sat = (hi - min(body.r, min(body.g, body.b))) / max(hi, .001);
  body = max(vec3(0.), mix(vec3(lum), body, mix(uVivid, 1., smoothstep(.45, .85, sat)))); // printed colours are stronger than painted ones
  vec3 lit = body * uLit * mix(.87, 1.06, smoothstep(.62, .68, sun));
  vec3 outgoingLight = mix(lit, body * uShade, dark);
  if (made.s > 0.) { vec3 hv = normalize(sunTo + normalize(vViewPosition)); outgoingLight = mix(outgoingLight, vec3(1.), made.s * (1. - dark) * smoothstep(.955, .97, dot(normal, hv)) * .85); }
  #if NUM_POINT_LIGHTS > 0
    for (int i = 0; i < NUM_POINT_LIGHTS; i++) { // a lamp: two rings of light with a clean edge
      vec3 to = pointLights[i].position + vViewPosition; float far_ = length(to) / max(1., pointLights[i].distance); float face = smoothstep(-.35, -.2, dot(normal, to / max(1e-4, length(to))));
      float ring = smoothstep(1., .97, far_) * .42 + smoothstep(.62, .59, far_) * .58; outgoingLight += body * pointLights[i].color * ring * face;
    }
  #endif
  // the edges of a face, drawn with a pen of the same width at any distance
  vec2 rw = fwidth(vRim); vec2 re = min(vRim, 1. - vRim) / max(rw, vec2(1e-5)); float pen = min(uPx * uNib, .034 / max(max(rw.x, rw.y), 1e-5));
  float line = max(made.l, (1. - smoothstep(pen - .5, pen + .5, min(re.x, re.y))) * smoothstep(.25, .8, pen) * step(1e-6, rw.x + rw.y));
  outgoingLight = mix(outgoingLight, mix(uInk, body * .3, .45), line * .85);
  outgoingLight += made.e + min(emissive, vec3(1.)) * .8;
`;

/**
 * The material. Options are Three's own, and `glow` (how bright windows and fires are, 0 by day),
 * `grain` (how fine the surfaces are drawn), `sway`, `nib` (how thick the lines on it are) and
 * `outline` (whether it gets ink round it: not for the ground), and for 'field' and 'wild' ground the three
 * colours it comes in (`bands`).
 */
export function craft({ glow = 0, grain = 1, sway = 1, nib = 1, fields = 1, bands = ['#8fb452', '#7f9f56', '#9b8f86'], outline = true, shine = 0, plain = false, ...opts } = {}) {
  const m = new T.MeshLambertMaterial({ vertexColors: !plain, ...opts });
  m.knobs = { uGlow: { value: glow }, uGrain: { value: grain }, uSway: { value: sway }, uNib: { value: nib }, uShine: { value: shine }, uFields: { value: fields }, uBand: { value: bands.map((c) => new T.Color(c)) }, uTime: clock, uNoise: { value: noiseBlock() } };
  m.outline = outline;
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, m.knobs, INK);
    s.vertexShader = s.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float kind; attribute vec2 rim; flat varying float vKind; varying vec3 vP, vN0, vW; varying vec2 vRim; uniform float uTime, uSway;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vKind = kind; vP = position; vN0 = normal; vRim = rim;
        #ifdef USE_INSTANCING
          vec4 craftW = modelMatrix * instanceMatrix * vec4(position, 1.);
        #else
          vec4 craftW = modelMatrix * vec4(position, 1.);
        #endif
        vW = craftW.xyz;
        ${SWAY}`);
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', `#include <common>\nflat varying float vKind; varying vec3 vP, vN0, vW; varying vec2 vRim; uniform float uTime, uGlow, uGrain, uSway, uNib, uVivid, uShine, uFields; uniform vec3 uBand[3]; uniform vec3 uLit, uShade, uInk;\n${NOISE}${DOTS}${SURFACE}\nCraft made;`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        made = craft(int(vKind + .5), diffuseColor.rgb, vP, normalize(vN0), vW);
        made.s = max(made.s, uShine); diffuseColor.rgb = made.c;`)
      .replace(/#include <lights_lambert_fragment>[\s\S]*?vec3 outgoingLight = [^;]*;/, LIGHT)
      .replace('#include <envmap_fragment>', '');
  };
  m.customProgramCacheKey = () => 'craft';
  return m;
}
const SWAY = `
  if (kind > 4.5 && kind < 5.5) { float up = max(0., position.z) * .02; transformed.xy += uSway * up * vec2(sin(uTime * 1.3 + craftW.x * .03 + position.z * .1), .6 * cos(uTime * 1.1 + craftW.y * .03)); }
  if (kind > 24.5 && kind < 25.5) { float fly = uSway * .05 * abs(position.x); transformed.y += fly * sin(uTime * 4. + position.x * .5 + craftW.x); }`;

/** The same for shapes that aren't a Heap: one colour, or a picture painted with `paint`. */
export const toon = (color, opts = {}) => craft({ color, plain: true, outline: !opts.transparent, ...opts });

/**
 * The ink round things: every shape is drawn once more, a little fatter, inside out and in one colour.
 * `uWide` is in CSS pixels and `uUnit` how much world a pixel covers one unit away from the camera.
 */
export function outliner() {
  const m = new T.ShaderMaterial({
    side: T.BackSide,
    uniforms: { uWide: { value: 1.6 }, uUnit: { value: 0.001 }, uFade: { value: 1e9 }, uInk: INK.uInk, uTime: clock, uSway: { value: 1 } },
    vertexShader: `attribute vec3 hull; attribute float kind; uniform float uWide, uUnit, uTime, uSway, uFade;
      #include <common>
      void main(){
        vec3 transformed = position, n = dot(hull, hull) > .01 ? hull : normal; vec4 craftW = modelMatrix * vec4(position, 1.); mat3 turn = normalMatrix; vec4 mv = vec4(position, 1.);
        #ifdef USE_INSTANCING
          craftW = modelMatrix * instanceMatrix * vec4(position, 1.); turn = normalMatrix * mat3(instanceMatrix);
        #endif
        ${SWAY}
        mv = vec4(transformed, 1.);
        #ifdef USE_INSTANCING
          mv = instanceMatrix * mv;
        #endif
        mv = modelViewMatrix * mv;
        vec3 out_ = turn * n; mv.xyz += out_ / max(1e-5, length(out_)) * length(n) * uWide * uUnit * -mv.z * (1. - smoothstep(uFade * .35, uFade, -mv.z));
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: 'uniform vec3 uInk; void main(){ gl_FragColor = vec4(uInk, 1.); \n#include <colorspace_fragment>\n }',
  });
  return m;
}

/** Draw everything that's inked once more, as its outline. `nib` is in CSS pixels, `unit` how much world a pixel covers one unit away, `fade` how far off the ink gives out. */
export function drawInk(gl, scene, cam, pen, { nib, unit, fade = 1e9 }) {
  scene.traverseVisible((o) => { if (o.isMesh) { const m = o.material; if ((Array.isArray(m) ? m[0] : m).outline && o.outline !== false) o.layers.enable(1); else o.layers.disable(1); } });
  pen.uniforms.uWide.value = nib;
  pen.uniforms.uUnit.value = unit;
  pen.uniforms.uFade.value = fade;
  const back = scene.background;
  scene.background = null;
  scene.overrideMaterial = pen;
  cam.layers.set(1);
  gl.render(scene, cam);
  cam.layers.set(0);
  scene.overrideMaterial = null;
  scene.background = back;
}

/** Anything that isn't a Heap can wear a kind too: give every corner the same one. */
export function dress(geo, color, kind = 'plain') {
  const n = geo.attributes.position.count;
  const c = new T.Color(color);
  geo.setAttribute('kind', new T.Float32BufferAttribute(new Float32Array(n).fill(KINDS[kind]), 1));
  geo.setAttribute('color', new T.Float32BufferAttribute(Float32Array.from({ length: n * 3 }, (_, i) => [c.r, c.g, c.b][i % 3]), 3));
  return bare(geo);
}
/** No lines drawn on it. (A shape without this would count as all edge.) Also works out which way each corner swells for the ink outline. */
export function bare(geo, inked = true) {
  const p = geo.attributes.position;
  const n = geo.attributes.normal;
  if (!geo.attributes.rim) geo.setAttribute('rim', new T.Float32BufferAttribute(new Float32Array(p.count * 2).fill(0.5), 2));
  if (!geo.attributes.kind) geo.setAttribute('kind', new T.Float32BufferAttribute(new Float32Array(p.count), 1));
  if (inked && !geo.attributes.hull && n) geo.setAttribute('hull', new T.Float32BufferAttribute(swell(p.array, n.array), 3));
  return geo;
}
/** Which way each corner points: the mean of the faces that meet there, so an outline has no gaps at the corners. */
export function swell(pos, nor, from = 0, to = pos.length) {
  const at = new Map();
  const out = new Float32Array(to - from);
  for (let i = from; i < to; i += 3) {
    const key = `${Math.round(pos[i] * 50)},${Math.round(pos[i + 1] * 50)},${Math.round(pos[i + 2] * 50)}`;
    let s = at.get(key);
    if (!s) at.set(key, s = { v: [0, 0, 0], n: [], i: [] });
    s.i.push(i - from);
    if (!s.n.some((m) => m[0] * nor[i] + m[1] * nor[i + 1] + m[2] * nor[i + 2] > 0.98)) { const m = [nor[i], nor[i + 1], nor[i + 2]]; s.n.push(m); for (let k = 0; k < 3; k++) s.v[k] += m[k]; }
  }
  for (const { v, n, i } of at.values()) {
    const l = Math.hypot(...v) || 1;
    const u = v.map((x) => x / l);
    const k = Math.min(1.7, 1 / Math.max(0.3, Math.min(...n.map((m) => m[0] * u[0] + m[1] * u[1] + m[2] * u[2])))); // sharp corners reach further
    for (const j of i) { out[j] = u[0] * k; out[j + 1] = u[1] * k; out[j + 2] = u[2] * k; }
  }
  return out;
}
