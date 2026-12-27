// Every surface in Sovereign, drawn like a comic: two flat tones per world,
// printer's dots where light turns to shadow, and a pen line round everything.
// No image files and no second pass over the picture, so it runs anywhere.

const NOISE = /* glsl */`
vec3 h33(vec3 p){
  p = vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)), dot(p, vec3(113.5, 271.9, 124.6)));
  return fract(sin(p) * 43758.5453) * 2.0 - 1.0;
}
float h11(float p){ return fract(sin(p * 91.345) * 47453.545); }
float gn(vec3 p){
  vec3 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(mix(dot(h33(i), f), dot(h33(i + vec3(1,0,0)), f - vec3(1,0,0)), u.x),
        mix(dot(h33(i + vec3(0,1,0)), f - vec3(0,1,0)), dot(h33(i + vec3(1,1,0)), f - vec3(1,1,0)), u.x), u.y),
    mix(mix(dot(h33(i + vec3(0,0,1)), f - vec3(0,0,1)), dot(h33(i + vec3(1,0,1)), f - vec3(1,0,1)), u.x),
        mix(dot(h33(i + vec3(0,1,1)), f - vec3(0,1,1)), dot(h33(i + vec3(1,1,1)), f - vec3(1,1,1)), u.x), u.y), u.z);
}`;

// ink(): the pen's colour. put(): the finished colour. cut(): a clean edge at any size.
const PEN = /* glsl */`
const vec3 INK = vec3(0.0075, 0.0035, 0.0125);
void put(vec3 c, float a){ gl_FragColor = vec4(pow(max(c, 0.0), vec3(0.4545)), a); }
float cut(float at, float v){ float w = fwidth(v) * 0.75 + 1e-5; return smoothstep(at - w, at + w, v); }
// a line of that many pixels where v crosses \`at\`
float pen(float at, float v, float px){ float w = fwidth(v) + 1e-5; return 1.0 - smoothstep(px * 0.5, px * 0.5 + 1.0, abs(v - at) / w); }
`;
const DOTS = /* glsl */`
uniform float uDot;
float dots(float amount, float size){
  vec2 q = mat2(0.7071, 0.7071, -0.7071, 0.7071) * gl_FragCoord.xy / (uDot * size);
  float d = length(fract(q) - 0.5), r = sqrt(clamp(amount, 0.0, 1.0)) * 0.72, aa = 0.75 / (uDot * size);
  return r < 0.04 ? 0.0 : 1.0 - smoothstep(r - aa, r + aa, d);
}
`;

export const planetVert = /* glsl */`
varying vec3 vObj, vN, vW, vC;
void main(){
  vObj = normalize(position);
  vN = normalize(mat3(modelMatrix) * normal);
  vec4 w = modelMatrix * vec4(position, 1.0);
  vW = w.xyz;
  vC = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;

// ------------------------------------------------------------------ worlds
const SURFACE = {
  ore: /* glsl */`
    float n = gn(p * 1.5), m = abs(gn(p * 1.9 + 4.0));
    base = mix(uB, uA, cut(0.0, n)); line = pen(0.0, n, 1.3);
    float crack = 1.0 - cut(0.045, m);
    base = mix(base, uC, crack); lamp = crack;`,
  ice: /* glsl */`
    float n = gn(p * 1.4) + 0.35 * gn(p * 3.3), cap = abs(vObj.y) + 0.12 * gn(p * 4.0);
    base = mix(uB, uA, cut(0.02, n)); line = pen(0.02, n, 1.2);
    base = mix(base, uC, cut(0.74, cap)); line = max(line, pen(0.74, cap, 1.3));`,
  gas: /* glsl */`
    float t = uTime * 0.03, wave = vObj.y * 3.1 + 0.42 * gn(vec3(vObj.x * 2.0 + t, vObj.y * 1.4, vObj.z * 2.0) + uSeed);
    float k = fract(wave * 0.5 + uSeed);
    base = mix(uA, uB, cut(0.42, k)); base = mix(base, uC, cut(0.80, k));
    line = max(pen(0.42, k, 1.2), pen(0.80, k, 1.2));
    vec2 eye = vec2(atan(vObj.z, vObj.x) - 1.1, (vObj.y + 0.28) * 1.9); float e = length(eye);
    base = mix(uC, base, cut(0.30, e)); line = max(line, pen(0.30, e, 1.3));`,
  throne: /* glsl */`
    float n = gn(p * 1.35 + 2.0) + 0.25 * gn(p * 3.6);
    base = mix(uB, uA, cut(0.0, n)); line = pen(0.0, n, 1.4);
    vec2 g = vec2(atan(vObj.z, vObj.x) * 5.0, vObj.y * 8.0), c = abs(fract(g) - 0.5);
    float town = step(0.45, h11(dot(floor(g), vec2(1.0, 57.0)))) * (1.0 - cut(0.24, max(c.x, c.y))) * cut(0.06, n);
    base = mix(base, uC, town); lamp = town;`,
};
export const planetFrag = (kind) => /* glsl */`
uniform float uTime, uSeed, uOwned, uHot, uBurn, uFocus;
uniform vec3 uA, uB, uC, uOwner, uStar;
varying vec3 vObj, vN, vW, vC;
${NOISE}${PEN}${DOTS}
void main(){
  vec3 p = vObj + uSeed * 3.7, base = vec3(0.5);
  float line = 0.0, lamp = 0.0;
  { ${SURFACE[kind]} }
  vec3 N = normalize(vN), V = normalize(cameraPosition - vW), L = normalize(-vC + vec3(0.0, 5.0, 0.0));
  float lit = dot(N, L) + 0.10, shade = dots(smoothstep(0.42, -0.12, lit), 0.8);
  vec3 dark = mix(base * vec3(0.30, 0.17, 0.52), base, lamp * 0.9);
  vec3 col = mix(base, dark, shade);
  // the owner's cities light the dark side
  vec2 g = vec2(atan(vObj.z, vObj.x) * 5.5, vObj.y * 9.0), c = abs(fract(g) - 0.5);
  float town = step(0.62, h11(dot(floor(g), vec2(3.0, 41.0)) + uSeed)) * (1.0 - cut(0.26, max(c.x, c.y)));
  col = mix(col, uOwner * 1.25, town * uOwned * smoothstep(0.12, -0.05, lit));
  float shine = dot(N, normalize(L + V));
  col = mix(col, vec3(1.0, 0.97, 0.90), cut(0.955, shine) * step(0.0, lit));
  col = mix(col, INK, line * 0.85);
  if (uBurn > 0.001) {
    float edge = gn(vObj * 2.6 + 4.0) * 0.6 + 0.5 - uBurn * 1.25 + 0.12;
    if (edge < 0.0) discard;
    col = mix(col, vec3(1.0, 0.30, 0.03), 1.0 - cut(0.14, edge)); col = mix(col, vec3(1.0, 0.86, 0.25), 1.0 - cut(0.06, edge));
  }
  put(col, 1.0);
}`;

// The pen line round a world: a slightly bigger ball seen from the inside. Gold and thick when it matters.
export const outlineFrag = /* glsl */`
uniform vec3 uColor;
${PEN}
void main(){ put(uColor, 1.0); }`;

// ------------------------------------------------------------------ the star
export const starFrag = /* glsl */`
uniform float uTime, uDeath, uFlash, uSize;
varying vec3 vObj, vN, vW, vC;
${NOISE}${PEN}${DOTS}
void main(){
  vec3 V = normalize(cameraPosition - vW); float mu = clamp(dot(normalize(vN), V), 0.0, 1.0), t = uTime * 0.05;
  vec3 p = vObj * (1.5 + uSize * 0.14);
  float n = gn(p + vec3(0.0, t, 0.0) + 0.6 * gn(p * 1.4 - t)), spot = gn(p * 0.8 + 7.0 + t * 0.4);
  vec3 a = mix(vec3(1.0, 0.72, 0.09), vec3(0.93, 0.16, 0.04), uDeath), b = mix(vec3(1.0, 0.91, 0.42), vec3(1.0, 0.40, 0.06), uDeath), d = mix(vec3(0.98, 0.33, 0.03), vec3(0.34, 0.015, 0.05), uDeath);
  vec3 col = mix(a, b, cut(0.09, n));
  col = mix(col, d, cut(0.30 - uDeath * 0.12, spot));
  col = mix(col, d, dots(smoothstep(0.62, 0.05, mu), 1.0));
  col = mix(col, INK, max(pen(0.09, n, 1.0) * 0.35, pen(0.30 - uDeath * 0.12, spot, 1.6) * 0.8));
  put(mix(col, vec3(1.0, 0.98, 0.9), clamp(uFlash, 0.0, 1.0) * 0.85), 1.0);
}`;

export const quadVert = /* glsl */`
varying vec2 vUv;
uniform float uScale;
void main(){
  vUv = uv * 2.0 - 1.0;
  vec4 c = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0);
  c.xy += position.xy * uScale;
  gl_Position = projectionMatrix * c;
}`;

// A jagged crown of flame with an inked edge, then rays that break up into dots.
export const coronaFrag = /* glsl */`
uniform float uTime, uDeath, uInner, uFlash;
varying vec2 vUv;
${NOISE}${PEN}${DOTS}
void main(){
  float r = length(vUv); if (r > 1.0) discard;
  float a = atan(vUv.y, vUv.x) / 6.2831853, x = (r - uInner) / (1.0 - uInner);
  float s = a * 22.0 + 0.35 * sin(uTime * 0.6), k = floor(s), tooth = 1.0 - abs(fract(s) - 0.5) * 2.0;
  float len = 0.10 + 0.15 * h11(mod(k, 22.0) + 3.0) + 0.02 * sin(uTime * 2.0 + k * 2.4) + uFlash * 0.12;
  float crown = tooth * len - x;                                                   // above zero inside the flames
  vec3 outer = mix(vec3(1.0, 0.33, 0.04), vec3(0.72, 0.03, 0.05), uDeath), inner = mix(vec3(1.0, 0.72, 0.10), vec3(1.0, 0.24, 0.05), uDeath);
  float w = fwidth(x) + 1e-5, fill = smoothstep(-w, 0.0, crown), rim = smoothstep(-3.6 * w, -2.6 * w, crown);
  float ray = step(0.5, fract(a * 11.0 + uTime * 0.008)), haze = dots((1.0 - x) * (1.0 - x) * (0.30 + 0.45 * ray), 1.5);
  vec3 col = mix(outer, INK, 0.0); float al = haze * 0.55 * smoothstep(1.0, 0.7, r);
  col = mix(col, INK, rim); al = max(al, rim);
  col = mix(col, outer, fill); col = mix(col, inner, smoothstep(-w, w, tooth * len * 0.55 - x) * fill);
  put(col, al);
}`;

// ------------------------------------------------------------------ backdrop
// Baked once: smooth clouds in a cube. The sky cuts them into flat shapes every frame.
export const cloudFrag = /* glsl */`
varying vec3 vObj, vN, vW, vC;
${NOISE}
float fbm(vec3 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 4; i++) { s += a * gn(p); p = p * 2.03 + 11.7; a *= 0.5; } return s; }
void main(){
  vec3 p = vObj, w = p * 1.3 + 0.7 * vec3(fbm(p * 1.5 + 1.0), fbm(p * 1.5 + 5.0), fbm(p * 1.5 + 9.0));
  float belt = exp(-pow(dot(p, normalize(vec3(0.35, 0.85, -0.25))) * 1.7, 2.0));
  gl_FragColor = vec4(0.5 + fbm(w * 1.5) + 0.22 * belt - 0.12, 0.5 + fbm(w * 1.9 + 20.0), belt, 1.0);
}`;
export const skyFrag = /* glsl */`
uniform samplerCube uMap;
varying vec3 vObj, vN, vW, vC;
${PEN}${DOTS}
void main(){
  vec3 m = textureCube(uMap, vObj).rgb;
  vec3 night = vec3(0.0140, 0.0085, 0.0480), dusk = vec3(0.0330, 0.0135, 0.1000), plum = vec3(0.0800, 0.0170, 0.1500), rose = vec3(0.1900, 0.0260, 0.1700);
  vec3 col = mix(night, dusk, dots(smoothstep(0.30, 0.56, m.r), 2.1));
  col = mix(col, plum, cut(0.60, m.r)); col = mix(col, rose, dots(smoothstep(0.62, 0.92, m.r) * 0.8, 1.6) * cut(0.60, m.r));
  col = mix(col, vec3(0.0100, 0.0600, 0.1300), dots(smoothstep(0.62, 0.95, m.g), 1.9) * (1.0 - cut(0.60, m.r)) * 0.8);
  put(col, 1.0);
}`;

// Stars: small round ones, and a few drawn as four-pointed twinkles.
export const dotsVert = /* glsl */`
attribute float size; attribute vec3 tint; attribute float phase;
uniform float uTime, uPx; varying vec3 vTint; varying float vBig;
void main(){
  vTint = tint; vBig = step(5.0, size);
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = size * uPx * (1.0 + vBig * 0.22 * sin(uTime * (0.8 + phase) + phase * 40.0));
}`;
export const dotsFrag = /* glsl */`
varying vec3 vTint; varying float vBig;
${PEN}
void main(){
  vec2 q = abs(gl_PointCoord - 0.5) * 2.0;
  float d = mix(length(q), pow(q.x, 0.55) + pow(q.y, 0.55), vBig), a = 1.0 - smoothstep(0.82, 1.0, d);
  if (a < 0.02) discard;
  put(vTint, a);
}`;

// ------------------------------------------------------------------ orbits, beams, ribbons
export const orbitFrag = /* glsl */`
uniform float uTime, uR, uW, uMarks, uAlpha, uTurn, uGlow;
uniform vec3 uColor;
varying vec2 vP;
${PEN}${DOTS}
void main(){
  float r = length(vP), a = atan(vP.y, vP.x) / 6.2831853, side = r - uR, d = abs(side), px = fwidth(r) + 1e-5;
  float along = abs(fract(a * uMarks + 0.5) - 0.5) * uR * 6.2832 / uMarks;
  float bar = smoothstep(px * 1.9, px * 0.9, along) * smoothstep(0.34 + px, 0.34, d);
  float line = max(smoothstep(px * 1.7, px * 0.7, d), bar);
  float ink = max(smoothstep(px * 3.8, px * 2.8, d), smoothstep(px * 3.9, px * 2.9, along) * smoothstep(0.34 + px * 3.0, 0.34 + px * 2.0, d));
  vec3 col = mix(INK, uColor, line); float al = ink * uAlpha;
  // arrows that march the way the orbit will turn
  float f = fract(a * uMarks * 2.0 - uTurn * uTime * 0.7 + sign(uTurn) * d * 0.55), on = min(abs(uTurn), 1.0) * step(d, 0.62);
  float arrow = smoothstep(0.0, 0.05, f) * smoothstep(0.46, 0.41, f), body = smoothstep(0.52, 0.46, d);
  col = mix(col, INK, on * smoothstep(0.52, 0.48, f)); col = mix(col, uColor, arrow * body * on);
  al = max(al, on * smoothstep(0.52, 0.48, f) * uAlpha * 2.0);
  float band = dots(smoothstep(uW, 0.0, d) * min(uGlow, 1.0) * 0.8, 0.9);
  col = mix(col, uColor, band * (1.0 - ink)); al = max(al, band * 0.9);
  put(col, min(al, 1.0));
}`;
export const flatVert = /* glsl */`
varying vec2 vP;
void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

// Light along a conjunction: a jagged inked bolt when it pays, a dotted guide when it only might.
export const beamFrag = /* glsl */`
uniform float uTime, uPower, uReach, uSeed; uniform vec3 uColor;
varying vec2 vUv2;
${NOISE}${PEN}${DOTS}
void main(){
  float x = vUv2.x, y = abs(vUv2.y);
  if (x > uReach) discard;
  float solid = step(0.8, uPower), saw = abs(fract(x * 15.0 - uTime * 1.6 + uSeed) - 0.5) * 2.0;
  float wide = mix(0.30, 0.42 + 0.34 * saw, solid) * smoothstep(0.0, 0.05, x) * smoothstep(1.0, 0.86, x), px = fwidth(vUv2.y) + 1e-5;
  float fill = smoothstep(wide, wide - px, y), rim = smoothstep(wide + px * 3.4, wide + px * 2.4, y), core = smoothstep(wide * 0.42, wide * 0.42 - px, y);
  vec3 col = mix(INK, uColor, fill); col = mix(col, vec3(1.0, 0.97, 0.85), core * solid);
  float a = mix(dots(0.55, 0.8) * fill * (0.45 + uPower), rim, solid);
  put(col, clamp(a * mix(1.0, uPower, solid), 0.0, 1.0));
}`;
export const beamVert = /* glsl */`
varying vec2 vUv2;
void main(){ vUv2 = vec2(uv.x, uv.y * 2.0 - 1.0); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

export const ribbonVert = /* glsl */`
attribute vec3 tangent3; attribute float side; attribute float along;
uniform float uWidth, uAspect; varying float vU, vS;
void main(){
  vU = along; vS = side;
  vec4 c = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  vec4 e = projectionMatrix * modelViewMatrix * vec4(position + tangent3 * 0.05, 1.0);
  vec2 d = normalize((e.xy / e.w - c.xy / c.w) * vec2(uAspect, 1.0) + 1e-6);
  c.xy += vec2(-d.y, d.x) / vec2(uAspect, 1.0) * side * uWidth * projectionMatrix[1][1];
  gl_Position = c;
}`;
export const ribbonFrag = /* glsl */`
uniform float uTime, uP, uMode, uAlpha, uLen; uniform vec3 uColor;
varying float vU, vS;
${PEN}
void main(){
  float y = abs(vS), px = fwidth(vS) + 1e-5, on, wide = 0.52;
  if (uMode < 0.5) on = step(fract(vU * uLen * 0.8), 0.55);                                    // a lane you could sail
  else if (uMode < 1.5) on = step(fract(vU * uLen * 0.55 - uTime * 1.1 + y * 0.22), 0.68);     // orders given
  else { on = step(vU, uP) * step(uP - 0.45, vU); wide = 0.62 * smoothstep(uP - 0.45, uP, vU); }  // a fleet's wake
  float fill = smoothstep(wide, wide - px, y) * on, rim = smoothstep(wide + 0.40, wide + 0.40 - px, y) * on * step(0.02, wide);
  put(mix(INK, uColor, fill), rim * min(uAlpha, 1.0));
}`;

// ------------------------------------------------------------------ things in orbit
export const shipVert = /* glsl */`
varying vec3 vN, vTint, vL; varying float vZ; uniform float uGrow;
void main(){
  vec3 p = position; if (uGrow > 0.0) p += normalize(p + vec3(0.0, 0.0, 0.04)) * uGrow;
  vec4 w = modelMatrix * instanceMatrix * vec4(p, 1.0);
  vN = normalize(mat3(modelMatrix) * mat3(instanceMatrix) * normal);
  vTint = instanceColor; vZ = position.z; vL = normalize(vec3(-w.x, 14.0, -w.z));
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
export const shipFrag = /* glsl */`
varying vec3 vN, vTint, vL; varying float vZ;
${PEN}
void main(){
  float d = abs(dot(normalize(vN), vL));
  vec3 col = mix(vTint * 0.6, mix(vTint, vec3(1.0), 0.35), step(0.30, d));
  put(mix(col, vec3(1.0, 0.95, 0.75), step(0.30, -vZ) * 0.8), 1.0);
}`;
export const rockFrag = /* glsl */`
varying vec3 vN, vTint, vL; varying float vZ;
${PEN}
void main(){ put(vTint * (dot(normalize(vN), vL) > 0.25 ? 1.0 : 0.35), 1.0); }`;

export const shieldFrag = /* glsl */`
uniform float uTime, uIn; uniform vec3 uColor;
varying vec3 vObj, vN, vW, vC;
${PEN}
float hex(vec2 p){ p = abs(p); return max(dot(p, vec2(0.5, 0.8660254)), p.x); }
void main(){
  float mu = abs(dot(normalize(vN), normalize(cameraPosition - vW)));
  vec2 g = vec2(atan(vObj.z, vObj.x) * 2.0, vObj.y * 2.6), r = vec2(1.0, 1.7320508), h = r * 0.5;
  vec2 a = mod(g, r) - h, b = mod(g - h, r) - h, c = dot(a, a) < dot(b, b) ? a : b;
  float cell = cut(0.44, hex(c)) * step(mu, 0.75), rim = 1.0 - cut(0.34, mu);
  put(mix(uColor, vec3(1.0), rim * 0.25), clamp(max(rim * 0.95, cell * 0.7) + 0.10 * uIn, 0.0, 1.0));
}`;

export const portalFrag = /* glsl */`
uniform float uTime, uIn; uniform vec3 uColor; varying vec2 vP;
${PEN}
void main(){
  float r = length(vP) / 1.72, a = atan(vP.y, vP.x) / 6.2831853, s = fract(a * 3.0 + r * 1.6 - uTime * 0.25);
  put(mix(uColor * 0.32, mix(uColor, vec3(1.0), 0.3), cut(0.5, s)), 0.9 * step(r, 1.0));
}`;
export const columnFrag = /* glsl */`
uniform float uTime, uIn; uniform vec3 uColor; varying vec2 vUv2;
${PEN}
void main(){ put(mix(uColor, vec3(1.0), step(0.6, fract(vUv2.x * 3.0 - uTime * 0.9)) * 0.7), 1.0); }`;
export const glassFrag = /* glsl */`
uniform float uIn, uTime; uniform vec3 uColor; varying vec3 vObj, vN, vW, vC;
${PEN}
void main(){ put(mix(uColor, vec3(1.0), step(0.0, vObj.x + vObj.y - 0.2) * 0.7), 0.85); }`;
export const saturnFrag = /* glsl */`
uniform float uR, uBurn; uniform vec3 uC, uStar; varying vec2 vP;
${PEN}
void main(){
  float x = (length(vP) / uR - 1.32) / 0.63, px = fwidth(x) + 1e-5;
  float ink = max(max(smoothstep(px * 2.2, px * 1.2, x), smoothstep(1.0 - px * 2.2, 1.0 - px * 1.2, x)), pen(0.55, x, 1.6));
  put(mix(mix(uC, uC * 0.62, step(0.55, x)), INK, ink), step(uBurn, 0.05));
}`;

// ------------------------------------------------------------------ bursts
export const burstVert = /* glsl */`
attribute vec3 vel; attribute vec3 tint; attribute float size;
uniform float uT, uPx, uDrag; varying vec3 vTint;
void main(){
  float k = (1.0 - exp(-uT * uDrag)) / uDrag;
  vec4 mv = modelViewMatrix * vec4(position + vel * k, 1.0);
  vTint = tint;
  gl_Position = projectionMatrix * mv;
  gl_PointSize = size * uPx * max(1.0 - uT * uT, 0.0) * 75.0 / -mv.z;
}`;
export const burstFrag = /* glsl */`
varying vec3 vTint;
${PEN}
void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; if (d > 1.0) discard; put(d > 0.72 ? INK : vTint, 1.0); }`;
export const ringFrag = /* glsl */`
uniform float uT; uniform vec3 uColor; varying vec2 vP;
${PEN}
void main(){
  float r = length(vP), px = fwidth(r) + 1e-5, mid = uT * 0.86, w = 0.085 * (1.0 - uT);
  float d = abs(r - mid);
  put(mix(INK, uColor, smoothstep(w, w - px, d)), smoothstep(w + px * 3.4, w + px * 2.4, d) * step(0.004, w));
}`;
export const shellFrag = /* glsl */`
uniform float uT, uTime; varying vec3 vObj, vN, vW, vC;
${NOISE}${PEN}${DOTS}
void main(){
  float n = gn(vObj * 3.0 + uT), a = dots(clamp((1.0 - uT) * (0.75 + n), 0.0, 1.0), 2.4);
  put(mix(vec3(1.0, 0.82, 0.25), vec3(1.0, 0.10, 0.35), cut(0.0, n - 0.3 + uT)), a);
}`;

// One flat sheet over everything, for the moment the star dies.
export const passVert = /* glsl */`void main(){ gl_Position = vec4(position.xy, 0.0, 1.0); }`;
export const veilFrag = /* glsl */`uniform float uFlash; void main(){ gl_FragColor = vec4(1.0, 0.97, 0.9, uFlash); }`;
