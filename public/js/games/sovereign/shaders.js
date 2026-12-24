// Every surface in Sovereign is computed here, on the graphics card. There are
// no image files: planets, star, nebula, shields and light are all noise and maths.

const NOISE = /* glsl */`
vec3 h33(vec3 p){
  p = vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)), dot(p, vec3(113.5, 271.9, 124.6)));
  return fract(sin(p) * 43758.5453) * 2.0 - 1.0;
}
float h11(float p){ return fract(sin(p * 91.345) * 47453.545); }
float gn(vec3 p){
  vec3 i = floor(p), f = fract(p), u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return mix(
    mix(mix(dot(h33(i), f), dot(h33(i + vec3(1,0,0)), f - vec3(1,0,0)), u.x),
        mix(dot(h33(i + vec3(0,1,0)), f - vec3(0,1,0)), dot(h33(i + vec3(1,1,0)), f - vec3(1,1,0)), u.x), u.y),
    mix(mix(dot(h33(i + vec3(0,0,1)), f - vec3(0,0,1)), dot(h33(i + vec3(1,0,1)), f - vec3(1,0,1)), u.x),
        mix(dot(h33(i + vec3(0,1,1)), f - vec3(0,1,1)), dot(h33(i + vec3(1,1,1)), f - vec3(1,1,1)), u.x), u.y), u.z);
}
float fbm(vec3 p){
  float a = 0.5, s = 0.0;
  for (int i = 0; i < OCTAVES; i++) { s += a * gn(p); p = p * 2.03 + 11.7; a *= 0.5; }
  return s;
}
float ridge(vec3 p){
  float a = 0.5, s = 0.0;
  for (int i = 0; i < OCTAVES; i++) { float n = 1.0 - abs(gn(p) * 1.9); s += a * n * n; p = p * 2.07 + 5.3; a *= 0.5; }
  return s;
}`;

const BALL_VERT = /* glsl */`
varying vec3 vObj, vN, vW, vC;
void main(){
  vObj = normalize(position);
  vN = normalize(mat3(modelMatrix) * normal);
  vec4 w = modelMatrix * vec4(position, 1.0);
  vW = w.xyz;
  vC = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;

// ------------------------------------------------------------------ planets
const SURFACE = {
  ore: /* glsl */`
    float land = fbm(p * 1.7 + fbm(p * 2.4) * 0.9);
    float rock = ridge(p * 2.6);
    base = mix(uA, uB, smoothstep(-0.22, 0.3, land));
    base *= 0.55 + 0.75 * rock;
    float crater = smoothstep(0.32, 0.36, abs(gn(p * 4.2)));
    base *= 0.72 + 0.28 * crater;
    float crack = smoothstep(0.80, 0.97, ridge(p * 1.55 + 3.1)) * smoothstep(0.12, -0.12, land);
    glow = uC * crack * (1.5 + 0.7 * sin(uTime * 0.8 + land * 9.0));
    bump = rock * 0.5;`,
  ice: /* glsl */`
    float n = fbm(p * 1.9);
    float vein = smoothstep(0.62, 0.86, ridge(p * 2.1 + n * 0.8));
    float frost = fbm(p * 7.0);
    base = mix(uB, uA, smoothstep(-0.12, 0.42, n + frost * 0.3)) * 0.78;
    base = mix(base, uC, vein * 0.85);
    base += smoothstep(0.62, 0.92, abs(vObj.y)) * 0.28;
    gloss = 0.9 * (1.0 - vein);
    bump = n * 0.35;`,
  gas: /* glsl */`
    float t = uTime * 0.025;
    vec3 q = vObj + vec3(uSeed, 0.0, uSeed);
    float swirl = fbm(q * vec3(1.8, 5.0, 1.8) + vec3(t, 0.0, -t));
    float band = sin(vObj.y * 11.0 + swirl * 5.0 + uSeed);
    float fine = fbm(q * vec3(3.0, 15.0, 3.0) + swirl * 2.0 + t);
    base = mix(uA, uB, smoothstep(-0.75, 0.75, band + fine * 1.4));
    base = mix(base, uC, smoothstep(0.35, 0.8, fine + band * 0.25) * 0.65);
    vec2 eye = vec2(atan(vObj.z, vObj.x) - 1.1, (vObj.y + 0.28) * 2.3);
    float storm = exp(-dot(eye, eye) * 9.0);
    base = mix(base, uC * 1.25, storm * (0.6 + 0.4 * sin(length(eye) * 24.0 - uTime * 1.2)));`,
  throne: /* glsl */`
    float land = smoothstep(-0.05, 0.10, fbm(p * 1.8 + 2.0));
    base = mix(vec3(0.05, 0.10, 0.20), mix(uA, uB, 0.5 + fbm(p * 5.0)), land);
    gloss = 0.8 * (1.0 - land);
    vec2 g = vec2(atan(vObj.z, vObj.x) * 11.0, vObj.y * 17.0);
    vec2 c = abs(fract(g) - 0.5);
    float street = smoothstep(0.43, 0.50, max(c.x, c.y));
    float block = h11(dot(floor(g), vec2(1.0, 57.0)));
    glow = uC * land * (street * 0.55 + step(0.62, block) * 0.5) * 0.9;`,
};

export const planetVert = BALL_VERT;
export const planetFrag = (kind, octaves) => /* glsl */`
#define OCTAVES ${octaves}
uniform float uTime, uSeed, uOwned, uHot, uBurn, uFocus;
uniform vec3 uA, uB, uC, uOwner, uStar;
varying vec3 vObj, vN, vW, vC;
${NOISE}
void main(){
  vec3 p = vObj + uSeed * 3.7;
  vec3 base = vec3(0.5), glow = vec3(0.0);
  float gloss = 0.0, bump = 0.0;
  { ${SURFACE[kind]} }
  vec3 V = normalize(cameraPosition - vW), L = normalize(-vC);
  vec3 N = normalize(vN + (vec3(dFdx(bump), dFdy(bump), 0.0) * -3.0));
  float ndl = dot(N, L), day = smoothstep(-0.18, 0.75, ndl);
  float rim = pow(clamp(1.0 - dot(vN, V), 0.0, 1.0), 3.2);
  vec3 sun = mix(uStar, vec3(1.0), 0.35);
  vec3 col = base * (sun * day * (1.15 + uHot * 0.6) + 0.10 + 0.20 * max(dot(vN, V), 0.0));
  col += base * vec3(1.0, 0.42, 0.18) * smoothstep(0.35, 0.0, abs(ndl)) * 0.30;            // sunset along the terminator
  col += sun * gloss * pow(max(dot(reflect(-L, N), V), 0.0), 26.0) * 1.3 * day;
  float night = 1.0 - smoothstep(-0.10, 0.30, ndl);
  col += glow * (0.55 + 0.9 * night);
  // the owner's cities light up the dark side
  float lat = fbm(vObj * 3.1 + uSeed), town = step(0.62, h11(dot(floor(vObj * 21.0), vec3(1.0, 31.0, 77.0)) + uSeed));
  col += uOwner * town * smoothstep(-0.02, 0.2, lat) * night * uOwned * 2.1;
  col += mix(uC, uOwner, uOwned * 0.75) * rim * (0.35 + 1.0 * day) * (1.0 + uFocus * 1.6);
  if (uBurn > 0.001) {
    float edge = fbm(vObj * 2.6 + 4.0) * 0.5 + 0.5 - uBurn * 1.25 + 0.12;
    if (edge < 0.0) discard;
    col = mix(col, vec3(6.0, 1.7, 0.35), smoothstep(0.16, 0.0, edge));
    col += vec3(2.4, 0.6, 0.1) * uBurn * smoothstep(-0.2, 0.9, ndl);
  }
  gl_FragColor = vec4(col, 1.0);
}`;

// A thin glowing shell of air: brightness depends on how close the line of sight passes to the planet.
export const airFrag = /* glsl */`
uniform vec3 uColor; uniform float uR, uPower, uBurn;
varying vec3 vObj, vN, vW, vC;
void main(){
  vec3 D = normalize(vW - cameraPosition);
  float d = length(cross(D, vC - cameraPosition)) / uR;
  float a = pow(clamp((1.34 - d) / 0.34, 0.0, 1.0), 3.0);
  vec3 near = cameraPosition + D * dot(vC - cameraPosition, D) - vC;
  float day = smoothstep(-0.8, 0.8, dot(normalize(near + 1e-4), normalize(-vC)));
  gl_FragColor = vec4(uColor * a * (0.18 + 1.0 * day) * uPower * (1.0 - uBurn), 1.0);
}`;

// ------------------------------------------------------------------ the star
export const starFrag = (octaves) => /* glsl */`
#define OCTAVES ${octaves}
uniform float uTime, uDeath, uFlash, uSize;
varying vec3 vObj, vN, vW, vC;
${NOISE}
void main(){
  vec3 V = normalize(cameraPosition - vW);
  float mu = clamp(dot(vN, V), 0.0, 1.0), t = uTime * 0.055;
  vec3 p = vObj * (2.0 + uSize * 0.16);
  vec3 q = p + 0.65 * vec3(gn(p * 1.3 + t), gn(p * 1.3 - t + 4.0), gn(p * 1.3 + 9.0));
  float cells = fbm(q * 1.8 + vec3(0.0, t, 0.0));
  float web = ridge(q * 1.25 - t * 0.7);
  float heat = 0.52 + cells * 0.85 + (web - 0.45) * 0.75;
  float spot = smoothstep(0.24, 0.46, gn(p * 0.75 + 7.0 + t * 0.3)) * (0.25 + 0.75 * uDeath);
  heat -= spot * 0.75;
  vec3 cool = mix(vec3(0.50, 0.085, 0.008), vec3(0.075, 0.003, 0.004), uDeath);
  vec3 warm = mix(vec3(1.35, 0.46, 0.07), vec3(0.62, 0.050, 0.010), uDeath);
  vec3 hot = mix(vec3(2.5, 1.45, 0.48), vec3(1.55, 0.235, 0.035), uDeath);
  vec3 col = mix(cool, warm, smoothstep(0.12, 0.62, heat));
  col = mix(col, hot, smoothstep(0.62, 1.12, heat));
  col *= 0.42 + 0.75 * pow(mu, 0.55);
  col += warm * pow(1.0 - mu, 3.5) * 1.5;
  gl_FragColor = vec4(col * (1.0 + uFlash * 5.0), 1.0);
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

export const coronaFrag = /* glsl */`
#define OCTAVES 3
uniform float uTime, uDeath, uInner, uFlash;
varying vec2 vUv;
${NOISE}
void main(){
  float r = length(vUv);
  if (r > 1.0) discard;
  float a = atan(vUv.y, vUv.x), x = max(r - uInner, 0.0) / (1.0 - uInner);
  vec3 dir = vec3(cos(a), sin(a), 0.0);
  float rays = 0.55 + 0.9 * fbm(dir * 3.2 + vec3(0.0, 0.0, uTime * 0.05)) + 0.5 * fbm(dir * 9.0 + vec3(0.0, 0.0, -uTime * 0.08));
  float veil = exp(-x * 7.5) * 0.26 + exp(-x * 24.0) * 0.62;
  float flare = pow(max(1.0 - x, 0.0), 4.0) * max(rays - 0.18, 0.0) * 0.26;
  vec3 col = mix(vec3(1.7, 0.86, 0.32), vec3(1.5, 0.16, 0.05), uDeath);
  float edge = smoothstep(1.0, 0.72, r);
  gl_FragColor = vec4(col * (veil + flare) * edge * (1.0 + uFlash * 4.0), 1.0);
}`;

// ------------------------------------------------------------------ backdrop
export const nebulaFrag = /* glsl */`
#define OCTAVES 6
varying vec3 vObj, vN, vW, vC;
${NOISE}
void main(){
  vec3 p = vObj;
  vec3 w = p * 1.5 + 0.9 * vec3(fbm(p * 1.8 + 1.0), fbm(p * 1.8 + 5.0), fbm(p * 1.8 + 9.0));
  float cloud = smoothstep(-0.10, 0.62, fbm(w * 1.6) + 0.16);
  float wisps = ridge(w * 1.25 + 3.0);
  float lane = smoothstep(0.15, 0.55, fbm(w * 2.4 + 20.0) + 0.24);
  float belt = exp(-pow(dot(p, normalize(vec3(0.35, 0.85, -0.25))) * 2.1, 2.0));
  vec3 col = vec3(0.0016, 0.0024, 0.0065);
  col += vec3(0.015, 0.008, 0.042) * cloud * (0.25 + belt);
  col += vec3(0.004, 0.034, 0.050) * pow(smoothstep(0.35, 0.95, wisps), 1.5) * belt;
  col += vec3(0.105, 0.022, 0.026) * pow(cloud * wisps, 2.4) * (0.15 + belt * 1.25);
  col += vec3(0.060, 0.036, 0.016) * pow(cloud, 5.0) * belt;
  col *= mix(1.0, 0.14, lane * belt);
  gl_FragColor = vec4(col, 1.0);
}`;

export const skyFrag = /* glsl */`
uniform samplerCube uMap; uniform float uFlash;
varying vec3 vObj, vN, vW, vC;
void main(){ gl_FragColor = vec4(textureCube(uMap, vObj).rgb * 1.15 + uFlash * vec3(1.0, 0.9, 0.8) * 0.35, 1.0); }`;

export const dotsVert = /* glsl */`
attribute float size; attribute vec3 tint; attribute float phase;
uniform float uTime, uPx; varying vec3 vTint;
void main(){
  float tw = 0.65 + 0.35 * sin(uTime * (0.6 + phase) + phase * 40.0);
  vTint = tint * tw;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = size * uPx;
}`;
export const dotsFrag = /* glsl */`
varying vec3 vTint;
void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vTint * pow(max(1.0 - d, 0.0), 2.2), 1.0); }`;

// ------------------------------------------------------------------ orbits, beams, ribbons
export const orbitFrag = /* glsl */`
uniform float uTime, uR, uW, uMarks, uAlpha, uTurn, uGlow;
uniform vec3 uColor;
varying vec2 vP;
void main(){
  float r = length(vP), a = atan(vP.y, vP.x) / 6.2831853;
  float d = abs(r - uR);
  float line = exp(-pow(d / 0.045, 2.0)) * 0.55 + exp(-pow(d / 0.22, 2.0)) * 0.10;
  float tick = exp(-pow(abs(fract(a * uMarks + 0.5) - 0.5) * uR * 6.28 / uMarks / 0.05, 2.0)) * exp(-pow(d / 0.16, 2.0));
  vec3 col = uColor * (line + tick * 0.5) * uAlpha;
  float band = smoothstep(uW, uW * 0.35, d);
  float f = fract(a * uMarks * 2.0 - uTurn * uTime * 0.9 - uTurn * d * 1.4);
  col += uColor * band * (smoothstep(0.0, 0.12, f) * smoothstep(0.42, 0.12, f)) * abs(uTurn) * 1.5;
  col += uColor * exp(-pow(d / 0.32, 2.0)) * uGlow;
  gl_FragColor = vec4(col, 1.0);
}`;
export const flatVert = /* glsl */`
varying vec2 vP;
void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

// The light that lances out along a conjunction.
export const beamFrag = /* glsl */`
#define OCTAVES 3
uniform float uTime, uPower, uReach, uSeed; uniform vec3 uColor;
varying vec2 vUv2;
${NOISE}
void main(){
  float x = vUv2.x, y = abs(vUv2.y);
  float head = smoothstep(uReach, uReach - 0.08, x);
  float n = 0.65 + 0.7 * gn(vec3(x * 26.0 - uTime * 5.0, vUv2.y * 2.5, uSeed));
  float core = exp(-y * y * 46.0) * 1.5, halo = exp(-y * y * 5.5) * 0.38 * n;
  float fade = smoothstep(0.0, 0.05, x) * smoothstep(1.0, 0.72, x);
  vec3 col = mix(uColor, vec3(1.0, 0.95, 0.85), 0.08 + 0.5 * pow(core / 1.5, 2.0));
  gl_FragColor = vec4(col * (core + halo) * head * fade * uPower, 1.0);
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
void main(){
  float edge = exp(-vS * vS * 5.0), v;
  if (uMode < 0.5) v = edge * 0.75;                                                            // a lane you could sail
  else if (uMode < 1.5) v = edge * (0.28 + 1.3 * smoothstep(0.55, 0.9, fract(vU * uLen * 0.55 - uTime * 1.1)));  // orders given
  else v = edge * smoothstep(uP - 0.45, uP, vU) * step(vU, uP) * 2.4;                          // a fleet's wake
  gl_FragColor = vec4(uColor * v * uAlpha * smoothstep(0.0, 0.06, vU) * smoothstep(1.0, 0.94, vU), 1.0);
}`;

// ------------------------------------------------------------------ things in orbit
export const shipVert = /* glsl */`
varying vec3 vN, vTint; varying float vZ; varying vec3 vL;
void main(){
  vec4 w = modelMatrix * instanceMatrix * vec4(position, 1.0);
  vN = normalize(mat3(modelMatrix) * mat3(instanceMatrix) * normal);
  vTint = instanceColor; vZ = position.z; vL = normalize(-w.xyz);
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
export const shipFrag = /* glsl */`
varying vec3 vN, vTint; varying float vZ; varying vec3 vL;
void main(){
  float d = max(dot(normalize(vN), vL), 0.0);
  vec3 hull = mix(vec3(0.62, 0.66, 0.74), vTint, 0.45);
  vec3 col = hull * (0.30 + 1.25 * d) + vTint * 0.35;
  col += (vTint + 0.35) * smoothstep(-0.30, -0.46, vZ) * 4.5;
  gl_FragColor = vec4(col, 1.0);
}`;

export const rockFrag = /* glsl */`
varying vec3 vN, vTint; varying float vZ; varying vec3 vL;
void main(){ gl_FragColor = vec4(vTint * (0.05 + 1.3 * pow(max(dot(normalize(vN), vL), 0.0), 1.4)), 1.0); }`;

export const shieldFrag = /* glsl */`
uniform float uTime, uIn; uniform vec3 uColor;
varying vec3 vObj, vN, vW, vC;
float hex(vec2 p){ p = abs(p); return max(dot(p, vec2(0.5, 0.8660254)), p.x); }
void main(){
  vec3 V = normalize(cameraPosition - vW);
  float rim = pow(clamp(1.0 - abs(dot(vN, V)), 0.0, 1.0), 2.0);
  vec2 g = vec2(atan(vObj.z, vObj.x) * 3.6, vObj.y * 4.4), r = vec2(1.0, 1.7320508), h = r * 0.5;
  vec2 a = mod(g, r) - h, b = mod(g - h, r) - h, c = dot(a, a) < dot(b, b) ? a : b;
  float cell = smoothstep(0.38, 0.50, hex(c)), pulse = 0.55 + 0.45 * sin(uTime * 1.4 + vObj.y * 7.0);
  gl_FragColor = vec4(uColor * (rim * 0.75 + cell * (0.12 + 0.35 * rim) * pulse) * uIn, 1.0);
}`;

export const portalFrag = /* glsl */`
#define OCTAVES 3
uniform float uTime, uIn; uniform vec3 uColor; varying vec2 vP;
${NOISE}
void main(){
  float r = length(vP) / 1.72, a = atan(vP.y, vP.x);
  float s = fbm(vec3(cos(a + r * 4.0 - uTime * 0.7), sin(a + r * 4.0 - uTime * 0.7), r * 2.0 - uTime * 0.35) * 2.2);
  float v = smoothstep(1.0, 0.84, r) * (0.10 + 0.55 * smoothstep(0.0, 0.5, s) * r + smoothstep(0.86, 0.985, r) * 1.8);
  gl_FragColor = vec4(uColor * v * uIn, 1.0);
}`;

export const columnFrag = /* glsl */`
uniform float uTime, uIn; uniform vec3 uColor; varying vec2 vUv2;
void main(){
  float y = vUv2.x, rise = smoothstep(0.7, 1.0, fract(y * 3.0 - uTime * 0.9));
  gl_FragColor = vec4(uColor * (0.35 + 1.4 * rise) * pow(1.0 - y, 1.6) * uIn * (1.0 - abs(vUv2.y) * 0.4), 1.0);
}`;

// ------------------------------------------------------------------ bursts
export const burstVert = /* glsl */`
attribute vec3 vel; attribute vec3 tint; attribute float size;
uniform float uT, uPx, uDrag; varying vec3 vTint; varying float vA;
void main(){
  float k = (1.0 - exp(-uT * uDrag)) / uDrag;
  vec4 mv = modelViewMatrix * vec4(position + vel * k, 1.0);
  vA = pow(max(1.0 - uT, 0.0), 1.6); vTint = tint;
  gl_Position = projectionMatrix * mv;
  gl_PointSize = size * uPx * vA * 60.0 / -mv.z;
}`;
export const burstFrag = /* glsl */`
varying vec3 vTint; varying float vA;
void main(){ float d = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vTint * pow(max(1.0 - d, 0.0), 1.7) * vA * 2.4, 1.0); }`;
export const ringFrag = /* glsl */`
uniform float uT; uniform vec3 uColor; varying vec2 vP;
void main(){
  float r = length(vP), w = 0.03 + 0.07 * uT, x = (r - uT * 0.88) / w;
  gl_FragColor = vec4(uColor * exp(-x * x) * pow(1.0 - uT, 1.4) * 1.5 * smoothstep(1.0, 0.9, r), 1.0);
}`;
export const shellFrag = /* glsl */`
#define OCTAVES 4
uniform float uT, uTime; varying vec3 vObj, vN, vW, vC;
${NOISE}
void main(){
  vec3 V = normalize(cameraPosition - vW);
  float rim = pow(clamp(1.0 - abs(dot(vN, V)), 0.0, 1.0), 1.6), n = ridge(vObj * 3.0 + uT);
  vec3 col = mix(vec3(2.0, 1.5, 1.2), vec3(1.3, 0.22, 0.7), smoothstep(0.0, 0.5, uT));
  gl_FragColor = vec4(col * (rim * 0.8 + pow(n, 3.0) * 0.55) * pow(1.0 - uT, 1.3), 1.0);
}`;

// ------------------------------------------------------------------ the lens: bloom, god rays, film
export const passVert = /* glsl */`varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;
export const downFrag = /* glsl */`
uniform sampler2D tMap; uniform vec2 uTexel; uniform float uCut; varying vec2 vUv;
// one bad pixel would otherwise spread over the whole picture
vec3 s(vec2 o){ vec3 c = texture2D(tMap, vUv + o * uTexel).rgb; return c.r + c.g + c.b < 1e5 ? clamp(c, 0.0, 24.0) : vec3(0.0); }
void main(){
  vec3 c = s(vec2(0.0)) * 4.0 + s(vec2(-1.0)) + s(vec2(1.0)) + s(vec2(1.0, -1.0)) + s(vec2(-1.0, 1.0));
  c /= 8.0;
  if (uCut > 0.0) { float l = max(c.r, max(c.g, c.b)); c *= smoothstep(uCut, uCut * 2.4, l); }
  gl_FragColor = vec4(c, 1.0);
}`;
export const upFrag = /* glsl */`
uniform sampler2D tMap; uniform vec2 uTexel; uniform float uGain; varying vec2 vUv;
vec3 s(vec2 o){ return texture2D(tMap, vUv + o * uTexel).rgb; }
void main(){
  vec3 c = s(vec2(-2.0, 0.0)) + s(vec2(2.0, 0.0)) + s(vec2(0.0, -2.0)) + s(vec2(0.0, 2.0));
  c += 2.0 * (s(vec2(-1.0, 1.0)) + s(vec2(1.0, 1.0)) + s(vec2(1.0, -1.0)) + s(vec2(-1.0, -1.0)));
  gl_FragColor = vec4(c / 12.0 * uGain, 1.0);
}`;
export const raysFrag = /* glsl */`
uniform sampler2D tMap; uniform vec2 uSun; uniform float uSunR, uAsp; varying vec2 vUv;
void main(){
  float j = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  vec2 step2 = (uSun - vUv) / 22.0, uv = vUv + step2 * j;
  vec3 c = vec3(0.0); float k = 1.0;
  for (int i = 0; i < 22; i++) { uv += step2; float d = length((uv - uSun) * vec2(uAsp, 1.0)); c += min(texture2D(tMap, uv).rgb, vec3(3.0)) * smoothstep(uSunR * 1.7, uSunR * 0.9, d) * k; k *= 0.965; }
  float far = length((vUv - uSun) * vec2(uAsp, 1.0));
  gl_FragColor = vec4(c / 22.0 * exp(-far * 3.4), 1.0);
}`;
export const filmFrag = /* glsl */`
uniform sampler2D tMap, tBloom, tRays; uniform float uTime, uBloom, uRays, uFlash, uDim; uniform vec2 uSize; varying vec2 vUv;
vec3 aces(vec3 x){ return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
void main(){
  vec2 c = vUv - 0.5; float r2 = dot(c, c);
  vec2 ca = c * r2 * 0.0045;
  vec3 col = vec3(texture2D(tMap, vUv + ca).r, texture2D(tMap, vUv).g, texture2D(tMap, vUv - ca).b);
  vec2 px = 3.0 / uSize;
  vec3 ray = texture2D(tRays, vUv + px).rgb + texture2D(tRays, vUv - px).rgb + texture2D(tRays, vUv + vec2(px.x, -px.y)).rgb + texture2D(tRays, vUv + vec2(-px.x, px.y)).rgb
    + texture2D(tRays, vUv + vec2(px.x * 2.2, 0.0)).rgb + texture2D(tRays, vUv - vec2(px.x * 2.2, 0.0)).rgb + texture2D(tRays, vUv + vec2(0.0, px.y * 2.2)).rgb + texture2D(tRays, vUv - vec2(0.0, px.y * 2.2)).rgb;
  col += texture2D(tBloom, vUv).rgb * uBloom + ray * 0.125 * uRays;
  col = mix(col, vec3(4.0, 3.7, 3.4), uFlash) * uDim;
  col *= 1.0 - r2 * 0.75;
  col = pow(aces(col * 1.05), vec3(1.0 / 2.2));
  col += (fract(sin(dot(gl_FragCoord.xy + uTime * 60.0, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) * 0.022;
  gl_FragColor = vec4(col, 1.0);
}`;
