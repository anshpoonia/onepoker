// One material for everything that's built. Shapes carry a colour and a kind (brick, slate,
// planks, stone, leaf, metal, a lit window…) and the surface is drawn from that, at any
// size, with no picture files: 'brick:#a2604c' is all a model has to say.
import * as T from '../vendor/three/three.module.min.js';

export const KINDS = { plain: 0, brick: 1, slate: 2, plank: 3, stone: 4, leaf: 5, metal: 6, glow: 7, fire: 8, grass: 9, cloth: 10, plaster: 11, snow: 12, gold: 13, glass: 14, bark: 15, rock: 16, coal: 17, thatch: 18, paving: 19, sand: 20, lacquer: 21, water: 22, earth: 23, leather: 24, flag: 25, plate: 26, ice: 27, rows: 28 };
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
const SURFACE = `
struct Craft { vec3 c; float r; float m; float h; vec3 e; };
// courses of blocks: x is 1 inside a block and 0 in the joint, y and z are a random number for each block
vec3 blocks(vec2 q, vec2 size, float gap, float shift){
  vec2 g = q / size; float row = floor(g.y); g.x += shift * mod(row, 2.); vec2 id = floor(g), f = fract(g);
  vec2 e = min(f, 1. - f) * size; float in_ = smoothstep(0., gap, min(e.x, e.y));
  return vec3(in_, ch(vec3(id, 3.)), ch(vec3(id, 9.)));
}
Craft craft(int kind, vec3 c, vec3 p, vec3 n, vec3 w){
  Craft s; s.c = c; s.r = .78; s.m = 0.; s.h = 0.; s.e = vec3(0.);
  vec3 a = abs(n.z) > .92 ? vec3(1., 0., 0.) : normalize(vec3(-n.y, n.x, 0.));
  vec3 b = cross(n, a);
  vec2 q = vec2(dot(p, a), dot(p, b)) * uGrain;
  vec3 P = p * uGrain;
  float px = max(length(fwidth(q)), 1e-4);          // how big a pixel is on this surface
  #define SHOW(size) (1. - smoothstep(.16, .62, px / (size)))
  float mott = cf(P * .16) - .5;
  if (kind == 1) { float k = SHOW(2.3); vec3 t = blocks(q, vec2(5.2, 2.3), .5, .5); s.c = mix(c, mix(c * 1.35 + .09, c * (.78 + .5 * t.y) * vec3(1., 1. - .1 * t.z, 1. - .12 * t.z), t.x), k); s.h = t.x * .5 * k; s.c *= 1. + mott * .4; s.r = .88; }
  else if (kind == 2) { float k = SHOW(2.6); vec3 t = blocks(q, vec2(3.1, 2.6), .22, .5); float lip = fract(q.y / 2.6); s.c = mix(c, c * (.74 + .5 * t.y) * (.72 + .36 * lip), k); s.h = (lip * .8 + t.x * .2) * k; s.r = .7 - .16 * t.z; s.c *= 1. + mott * .3; }
  else if (kind == 3) { float k = SHOW(3.2); float id = floor(q.x / 3.2), f = fract(q.x / 3.2); float line = smoothstep(0., .1, min(f, 1. - f)); float g = cn(vec3(q.x * 2.4 + id * 7., q.y * .16, id)); s.c = mix(c, c * (.76 + .3 * ch(vec3(id, 1., 1.))) * mix(.55, 1., line) * (.84 + .32 * g), k); s.h = line * .5 * k + g * .1 * k; s.r = .74; }
  else if (kind == 4) { float k = SHOW(4.2); vec3 t = blocks(q, vec2(7.4, 4.2), .55, .42); s.c = mix(c, c * mix(.62, .82 + .36 * t.y, t.x), k); s.h = t.x * .6 * k; s.c *= 1. + mott * .55; s.r = .9; }
  else if (kind == 5) { float g = cf(P * .62); s.c = c * (.7 + .72 * g) * (.86 + .26 * clamp(n.z, 0., 1.)); s.c += vec3(.05, .06, .0) * smoothstep(.55, .8, g); s.h = g * .9 * SHOW(1.2); s.r = .82; }
  else if (kind == 6) { float g = cn(vec3(q.x * .5, q.y * 7., 1.)); s.m = .82; s.r = .36 + .2 * g + .2 * mott; s.c = c * (.92 + .18 * g); }
  else if (kind == 7) { float bar = min(fract(q.x / 2.1), fract(q.y / 2.5)); s.e = c * uGlow * (.84 + .32 * ch(floor(w * .06) + 2.)); s.c = c * .4; s.r = .3; }
  else if (kind == 8) { float f = cn(vec3(P.xy * .5, P.z * .4 - uTime * 2.6)); s.e = c * uGlow * (1.1 + 1.7 * f); s.c = c * .2; }
  else if (kind == 9) { float big = cf(vec3(w.xy * .010, 1.)), fine = cn(vec3(w.xy * .55, 4.)), mid = cn(vec3(w.xy * .11, 2.)); float k = 1. - smoothstep(.3, 1.6, px * .55); s.c = c * (.84 + .36 * big) * (.94 + .14 * mid) * mix(1., .86 + .28 * fine, k); s.c = mix(s.c, s.c * vec3(1.08, 1.02, .86), smoothstep(.52, .75, big)); s.h = fine * .5 * k + mid * .5; s.r = .96; }
  else if (kind == 10 || kind == 25) { float k = SHOW(.9); float t = sin(q.x * 7.) * sin(q.y * 7.); s.c = c * (1. + .1 * t * k + mott * .2); s.h = t * .12 * k; s.r = .95; }
  else if (kind == 11) { s.c = c * (1. + mott * .32) * (.9 + .1 * smoothstep(0., 7., P.z)); s.h = cn(P * .9) * .16 * SHOW(1.1); s.r = .92; }
  else if (kind == 12) { float g = cf(P * .12); s.c = c * (.92 + .13 * g); s.r = .55; s.h = g * .8; s.e = c * .03; }
  else if (kind == 13) { float g = cn(P * .8); s.m = 1.; s.r = .24 + .16 * g; s.c = c * (.95 + .1 * g); s.h = g * .05; }
  else if (kind == 14) { s.r = .08; s.m = .1; s.c = c * .55; s.e = c * .05; }
  else if (kind == 15) { float g = cn(vec3(P.xy * 1.6, P.z * .22)); s.c = c * (.6 + .75 * g); s.h = g * .8 * SHOW(1.); s.r = .95; }
  else if (kind == 16) { float g = cf(P * .11), f = cn(P * .8); s.c = c * (.6 + .74 * g) * (.92 + .16 * f); s.h = g * 1.6 + f * .3 * SHOW(1.2); s.r = .94; }
  else if (kind == 17) { float g = cn(P * .7); s.c = c * (.6 + .8 * g); s.r = .28 + .5 * g; s.h = g * .9 * SHOW(1.4); }
  else if (kind == 18) { float g = cn(vec3(q.x * 2.2, q.y * .5, 1.)); s.c = c * (.68 + .6 * g); s.h = g * .6 * SHOW(1.); s.r = 1.; }
  else if (kind == 19) { float k = SHOW(5.); vec2 g = q / 6.4; vec3 t = blocks(q, vec2(6.4, 5.), .5, .5); s.c = mix(c, c * mix(.62, .84 + .3 * t.y, t.x), k) * (1. + mott * .4); s.h = t.x * .4 * k; s.r = .86 - .1 * t.z; }
  else if (kind == 20) { float g = cn(vec3(w.xy * .2, 1.)), f = cn(vec3(w.xy * 1.1, 2.)); s.c = c * (.88 + .18 * g) * (.95 + .1 * f); s.r = .97; s.h = g * .4; }
  else if (kind == 21) { s.r = .22; s.c = c * (1. + mott * .05); }
  else if (kind == 22) { vec2 f = w.xy * .05; float t = uTime * .5; float a1 = cn(vec3(f * 2. + vec2(t * .7, t * .25), t * .4)), a2 = cn(vec3(f * 5.3 - vec2(t * .5, t * .9), t * .7)); s.h = (a1 * 2.4 + a2 * .9) * uGrain; float deep = cf(vec3(w.xy * .006, 3.)); s.c = c * (.62 + .6 * deep) + vec3(.03, .045, .045) * smoothstep(.56, .9, a1 * .6 + a2 * .5); s.r = .1; s.m = .12; }
  else if (kind == 23) { float g = cf(vec3(w.xy * .035, 1.)), f = cn(vec3(w.xy * .7, 2.)); float k = 1. - smoothstep(.3, 1.6, px * .6); s.c = c * (.78 + .36 * g) * mix(1., .84 + .3 * f, k); s.h = f * .3 * k; s.r = 1.; }
  else if (kind == 24) { float k = SHOW(1.6); vec2 g = q * .9, i = floor(g), f = fract(g); float d = 9.; for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) { vec2 o_ = vec2(x, y); vec2 r_ = o_ + vec2(ch(vec3(i + o_, 1.)), ch(vec3(i + o_, 2.))) - f; d = min(d, dot(r_, r_)); } s.h = sqrt(d) * .32 * k; s.c = c * (.88 + .2 * mott + .16 * (1. - sqrt(d) * k)); s.r = .46 + .16 * sqrt(d); }
  else if (kind == 26) { vec2 z = vec2(8.6, 6.8); float k = SHOW(2.6); vec3 t = blocks(q, z, .34, .5); vec2 g = q / z; g.x += .5 * mod(floor(g.y), 2.); vec2 e = z * .5 - abs((fract(g) - .5) * z) - 1.; float rivet = 1. - smoothstep(.24, .46, length(e)); float worn = smoothstep(.55, .74, cf(P * .17 + 7.)); s.c = c * mix(1., mix(.5, .92 + .16 * t.y, t.x), k) * (1. + mott * .4); s.c = mix(s.c, vec3(.30, .24, .20), worn * .45); s.c += rivet * .10 * k; s.h = (t.x * .55 + rivet * .5) * k; s.r = .36 + .3 * worn; s.m = .3 + .35 * worn; }
  else if (kind == 27) { float g = cf(P * .09), f = cn(P * .5); s.c = mix(c * .7, c * 1.15, g); s.r = .14 + .2 * f; s.h = g * 1.1; s.e = c * .05; }
  else if (kind == 28) { float k = 1. - smoothstep(.3, 1.6, px * .5); vec2 u = w.xy; float a = sin((u.x * .52 + u.y * .86) * .62); float g = cf(vec3(w.xy * .03, 1.)); s.c = c * (.82 + .3 * g) * mix(1., .78 + .3 * smoothstep(-.4, .7, a), k); s.h = a * .9 * k; s.r = .97; }
  else { s.c = c * (1. + mott * .16); }
  return s;
}`;

/** The material. Options are Three's own, and `glow` (how bright windows and fires are), `grain` (how fine the surfaces are drawn), `clouds` (their shadows, 0 to 1). */
export function craft({ glow = 2.2, grain = 1, clouds = 0, sway = 1, damp = 1, ...opts } = {}) {
  const m = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.8, metalness: 0, ...opts });
  m.knobs = { uGlow: { value: glow }, uGrain: { value: grain }, uClouds: { value: clouds }, uSway: { value: sway }, uDamp: { value: damp }, uTime: clock, uNoise: { value: noiseBlock() } };
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, m.knobs);
    s.vertexShader = s.vertexShader
      .replace('#include <common>', '#include <common>\nattribute float kind; flat varying float vKind; varying vec3 vP, vN0, vW; uniform float uTime, uSway;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vKind = kind; vP = position; vN0 = normal;
        #ifdef USE_INSTANCING
          vec4 craftW = modelMatrix * instanceMatrix * vec4(position, 1.);
        #else
          vec4 craftW = modelMatrix * vec4(position, 1.);
        #endif
        vW = craftW.xyz;
        if (kind > 4.5 && kind < 5.5) { float up = max(0., position.z) * .02; transformed.xy += uSway * up * vec2(sin(uTime * 1.3 + craftW.x * .03 + position.z * .1), .6 * cos(uTime * 1.1 + craftW.y * .03)); }
        if (kind > 24.5) { float fly = uSway * .05 * abs(position.x); transformed.y += fly * sin(uTime * 4. + position.x * .5 + craftW.x); }`);
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', `#include <common>\nflat varying float vKind; varying vec3 vP, vN0, vW; uniform float uTime, uGlow, uGrain, uClouds, uDamp;\n${NOISE}${SURFACE}\nCraft made;`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        made = craft(int(vKind + .5), diffuseColor.rgb, vP, normalize(vN0), vW);
        diffuseColor.rgb = made.c * mix(1., .72 + .28 * smoothstep(0., 9., vP.z), uDamp * step(.3, 1. - abs(normalize(vN0).z)));`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = clamp(made.r * roughness * 1.25, .05, 1.);')
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = max(metalness, made.m);')
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        { vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition); float hx = dFdx(made.h), hy = dFdy(made.h);
          vec3 r1 = cross(sy, normal), r2 = cross(normal, sx); float det = dot(sx, r1); vec3 g = sign(det) * (clamp(hx, -.6, .6) * r1 + clamp(hy, -.6, .6) * r2);
          normal = normalize(abs(det) * normal - g * .85); }`)
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance += made.e;')
      .replace('#include <opaque_fragment>', `if (uClouds > 0.) { float cl = cf(vec3(vW.xy * .0021 + vec2(uTime * .018, uTime * .006), 5.)); outgoingLight *= 1. - uClouds * smoothstep(.46, .66, cl); }\n#include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => 'craft';
  return m;
}

/** Anything that isn't a Heap can wear it too: give every corner the same kind. */
export function dress(geo, color, kind = 'plain') {
  const n = geo.attributes.position.count;
  const c = new T.Color(color);
  geo.setAttribute('kind', new T.Float32BufferAttribute(new Float32Array(n).fill(KINDS[kind]), 1));
  geo.setAttribute('color', new T.Float32BufferAttribute(Float32Array.from({ length: n * 3 }, (_, i) => [c.r, c.g, c.b][i % 3]), 3));
  return geo;
}
