// Moods of light. Each one is a sun, a sky to reflect, how thick the air is and how the film is
// developed, so a table at midnight and a valley at noon can be lit by the same few lines.
import * as T from '../vendor/three/three.module.min.js';

const base = {
  sun: '#fff0d8', power: 2.6, from: [-0.5, 0.62, 1], sky: '#dfe9f2', ground: '#6b5d4c', fill: 0.9, env: 0.6, soft: 4,
  top: '#6f9cc4', horizon: '#e9dcc3', under: '#57493a', disc: 26, panels: 0, fog: null, // [colour, near, far] as a share of the camera's distance
  film: {},
};
const mood = (o) => ({ ...base, ...o, film: { ...o.film } });
export const MOODS = {
  // indoors
  lounge: mood({ sun: '#fff0dd', power: 2.3, from: [-0.16, 0.22, 1], sky: '#fff2e4', ground: '#3a302c', fill: 0.62, env: 0.5, soft: 9, top: '#1d1a1c', horizon: '#3a2f2b', under: '#0c0a0a', disc: 0, panels: 1, fog: ['#0b0808', 1.05, 2.6], film: { exposure: 1.06, glow: 0.07, vignette: 0.6, saturation: 0.95, contrast: 1.04, shadowTint: [0.95, 0.97, 1.05], lightTint: [1.03, 1, 0.95], tiltShift: 0.5, reach: 20 } }),
  casino: mood({ sun: '#fff3e4', power: 2.4, from: [0.1, 0.16, 1], sky: '#ffe9cf', ground: '#1b2420', fill: 0.36, env: 0.55, soft: 9, top: '#141a18', horizon: '#2f3b30', under: '#080a09', disc: 0, panels: 1, fog: ['#080b0a', 1.05, 2.6], film: { exposure: 1.05, glow: 0.08, vignette: 0.6, saturation: 1.1, contrast: 1.06, tiltShift: 0.5, reach: 20 } }),
  study: mood({ sun: '#ffecd2', power: 2.4, from: [-0.5, 0.34, 1], sky: '#ffe7cb', ground: '#3a2a1c', fill: 0.5, env: 0.5, soft: 8, top: '#2b2019', horizon: '#6b4c32', under: '#140e0a', disc: 0, panels: 1, fog: ['#150e0a', 1.1, 2.8], film: { exposure: 1.06, glow: 0.06, vignette: 0.55, tiltShift: 0.45, reach: 22 } }),
  // outdoors
  noon: mood({ film: { exposure: 0.98, glow: 0.045, vignette: 0.3, saturation: 1.12 } }),
  golden: mood({ sun: '#ffdcae', power: 3.5, from: [-0.72, 0.1, 0.85], sky: '#dde8f2', ground: '#94785a', fill: 1.15, env: 0.75, top: '#7fa3c4', horizon: '#ffd9a0', under: '#5c4a36', film: { exposure: 1.0, glow: 0.06, vignette: 0.3, saturation: 1.0, contrast: 1.0, shadowTint: [0.96, 0.98, 1.07], lightTint: [1.04, 1.0, 0.94] } }),
  dusk: mood({ sun: '#ffa469', power: 2.9, from: [-1, 0.05, 0.5], sky: '#a3a5cf', ground: '#6a5560', fill: 0.95, env: 0.6, top: '#3c4470', horizon: '#f0986a', under: '#2a2230', film: { exposure: 1.02, glow: 0.085, vignette: 0.46, saturation: 1.1, shadowTint: [0.93, 0.95, 1.12], lightTint: [1.06, 0.99, 0.92] } }),
  smog: mood({ sun: '#ffd3a4', power: 3.5, from: [-0.85, 0.08, 0.7], sky: '#cfc6bd', ground: '#7a6858', fill: 1.05, env: 0.65, top: '#8b8580', horizon: '#e9b98a', under: '#3b3029', film: { exposure: 1.1, glow: 0.085, vignette: 0.4, saturation: 0.95, shadowTint: [0.97, 0.97, 1.06], lightTint: [1.06, 1.0, 0.91] } }),
  alpine: mood({ sun: '#fff3e2', power: 3.2, from: [-0.62, 0.12, 0.95], sky: '#d6e4f2', ground: '#8d8272', fill: 1.2, env: 0.75, top: '#5f8fc0', horizon: '#dfe6ec', under: '#6a6560', film: { exposure: 0.98, glow: 0.055, vignette: 0.28, saturation: 1.0, contrast: 1.0, shadowTint: [0.95, 0.98, 1.08], lightTint: [1.02, 1.0, 0.97] } }),
  steel: mood({ sun: '#ffe1bd', power: 2.8, from: [-0.7, 0.45, 0.8], sky: '#c2cfdb', ground: '#5c5244', fill: 0.82, env: 0.6, top: '#8096ab', horizon: '#e6d3b6', under: '#4a4238', film: { exposure: 0.98, glow: 0.055, vignette: 0.4, saturation: 1.04, shadowTint: [0.94, 0.98, 1.08], lightTint: [1.04, 1, 0.94] } }),
  night: mood({ sun: '#a9c0ee', power: 1.5, from: [0.55, 0.5, 0.85], sky: '#5f76a8', ground: '#1c1a26', fill: 0.42, env: 0.3, top: '#0b1024', horizon: '#253056', under: '#0a0a12', film: { exposure: 1.12, glow: 0.13, vignette: 0.56, saturation: 1.1, shadowTint: [0.9, 0.95, 1.18], lightTint: [1.03, 1.0, 0.95] } }),
  deep: mood({ sun: '#cfe0ff', power: 1.7, from: [-0.6, 0.5, 0.9], sky: '#6f86b8', ground: '#141222', fill: 0.35, env: 0.4, top: '#070913', horizon: '#1a2140', under: '#05050b', film: { exposure: 1.06, glow: 0.11, vignette: 0.5, saturation: 1.12 } }),
};

const DOME_V = 'varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }';
const DOME_F = `varying vec3 d; uniform vec3 a, b, c, s; uniform vec3 at; uniform float k;
void main(){ vec3 n = normalize(d); float h = n.z; vec3 q = h > 0. ? mix(b, a, pow(h, .55)) : mix(b, c, pow(-h, .4)); float g = max(0., dot(n, normalize(at))); q += s * (pow(g, 900.) * k + pow(g, 12.) * .35); gl_FragColor = vec4(q, 1.); }`;

/** A room or a sky for shiny things to reflect. */
export function reflections(gl, m) {
  const room = new T.Scene();
  const c = (x) => new T.Color(x);
  const dome = new T.Mesh(new T.SphereGeometry(10, 32, 20), new T.ShaderMaterial({ side: T.BackSide, depthWrite: false, vertexShader: DOME_V, fragmentShader: DOME_F, uniforms: { a: { value: c(m.top) }, b: { value: c(m.horizon) }, c: { value: c(m.under) }, s: { value: c(m.sun) }, at: { value: new T.Vector3(...m.from) }, k: { value: m.disc } } }));
  room.add(dome);
  const geo = new T.PlaneGeometry(1, 1);
  if (m.panels) { // lamps and windows round the room
    for (const [x, y, z, w, h, k, tone] of [[0, 0.6, 6, 3.4, 3.4, 9, '#ffd9a6'], [-6, 3, 2.4, 1.2, 4, 3.2, '#ffc58a'], [6, 2, 2.2, 1.2, 4, 2.6, '#ffcf9c'], [0, -7, 2, 8, 1.1, 1.3, '#ffe2c2'], [3, 7, 2.6, 3, 1.6, 1.8, '#9fb6d8'], [-3, 7, 1.6, 2, 1, 1.6, '#ffb87a']]) {
      const p = new T.Mesh(geo, new T.MeshBasicMaterial({ color: c(tone).multiplyScalar(k), side: T.DoubleSide }));
      p.position.set(x, y, z);
      p.scale.set(w, h, 1);
      p.lookAt(0, 0, 0);
      room.add(p);
    }
  }
  const gen = new T.PMREMGenerator(gl);
  const made = gen.fromScene(room, 0.02);
  gen.dispose();
  room.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
  return made;
}
