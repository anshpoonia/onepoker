// Everything that floats, drawn flat like the rest: smoke and steam in round inked puffs, embers,
// sparkles, fireflies, snow, falling leaves and confetti. Each kind is one draw call, moved entirely on the graphics card.
import * as T from '../vendor/three/three.module.min.js';
import { INK, clock } from './craft.js';

const STYLES = { smoke: 0, mote: 1, firefly: 2, ember: 3, snow: 4, leaf: 5, confetti: 6, steam: 7 };
const VERT = `
attribute vec3 aFrom; attribute vec4 aRand; attribute vec3 aTint;
uniform float uTime, uLife, uSize, uGrow, uStart, uOnce, uScatter; uniform vec3 uDrift; uniform int uStyle;
varying vec2 vC; varying float vA, vS; varying vec3 vT;
void main(){
  float t = uOnce > .5 ? clamp((uTime - uStart) / (uLife * (.6 + .8 * aRand.y)), 0., 1.) : fract(uTime / (uLife * (.7 + .6 * aRand.y)) + aRand.x);
  vec3 p = aFrom; float size = uSize * (.6 + .8 * aRand.z); vA = 1.; vT = aTint; vS = aRand.w;
  vec2 c = position.xy; float turn = aRand.w * 6.283;
  if (uStyle == 0 || uStyle == 7) { p += uDrift * t * uLife + vec3(sin(t * 5. + aRand.w * 9.), cos(t * 4. + aRand.x * 9.), 0.) * uScatter * t; size *= mix(.35, uGrow, sqrt(t)) * smoothstep(0., .12, t) * (1. - t * t * t); vA = 1.; turn += t * (aRand.x - .5) * 2.4; }
  else if (uStyle == 1) { p += vec3(sin(uTime * .21 + aRand.x * 40.), cos(uTime * .17 + aRand.y * 40.), sin(uTime * .13 + aRand.z * 40.)) * uScatter; vA = .35 + .65 * pow(.5 + .5 * sin(uTime * .7 + aRand.w * 40.), 2.); }
  else if (uStyle == 2) { p += vec3(sin(uTime * .5 + aRand.x * 40.), cos(uTime * .43 + aRand.y * 40.), .5 * sin(uTime * .37 + aRand.z * 40.)) * uScatter; vA = pow(max(0., sin(uTime * (1.1 + aRand.y) + aRand.w * 40.)), 3.); }
  else if (uStyle == 3) { p += uDrift * t * uLife + vec3(sin(t * 9. + aRand.w * 20.), cos(t * 7. + aRand.x * 20.), 0.) * uScatter * t; vA = (1. - t) * step(.02, t); size *= 1. - .6 * t; }
  else if (uStyle == 4) { p += uDrift * t * uLife + vec3(sin(uTime * .9 + aRand.w * 30.), cos(uTime * .7 + aRand.x * 30.), 0.) * uScatter; vA = smoothstep(0., .08, t) * smoothstep(1., .92, t); }
  else if (uStyle == 5) { p += uDrift * t * uLife + vec3(sin(uTime + aRand.w * 30.), cos(uTime * .8 + aRand.x * 30.), 0.) * uScatter; c.x *= .3 + .7 * abs(cos(uTime * 2. + aRand.x * 20.)); turn += uTime * (aRand.y - .5) * 2.; vA = smoothstep(0., .08, t) * smoothstep(1., .9, t); }
  else { vec3 out_ = vec3(cos(aRand.x * 6.283), sin(aRand.x * 6.283), 0.) * (.35 + aRand.y) * uScatter; float s = t * uLife; p += out_ * (1. - exp(-s * 2.2)) + uDrift * (1. - exp(-s * 2.6)) * (.6 + .7 * aRand.z) - vec3(0., 0., 1.) * uSize * 9. * s * s; c.x *= abs(cos(s * 7. + aRand.w * 20.)) * .85 + .15; turn += s * (aRand.y - .5) * 14.; vA = step(.001, t) * smoothstep(1., .8, t); }
  float cs = cos(turn), sn = sin(turn);
  vC = position.xy;
  vec4 mv = modelViewMatrix * vec4(p, 1.);
  float wide = size * length(modelMatrix[0].xyz);
  mv.xy += mat2(cs, sn, -sn, cs) * c * wide;
  gl_Position = projectionMatrix * mv;
  if (uStyle == 0 || uStyle == 7) { vec4 fore = projectionMatrix * vec4(mv.xy, mv.z + wide, 1.); gl_Position.z = fore.z / fore.w * gl_Position.w; } // a puff counts as nearer than it is, so the ground never cuts a straight line through it
}`;
const FRAG = `
precision highp float; varying vec2 vC; varying float vA, vS; varying vec3 vT; uniform vec3 uColor, uInk; uniform float uAlpha, uTime; uniform int uStyle;
void main(){
  float d = length(vC), w = fwidth(d) + 1e-4; vec3 c = uColor * vT; float a = 1. - smoothstep(1. - w, 1., d);
  if (uStyle == 0 || uStyle == 7) { // a round puff: light above, shade below, and a pen line
    float low = length(vC - vec2(-.16, .22)); c = mix(c, c * vec3(.78, .76, .88), smoothstep(.72 - w, .72 + w, low)); c = mix(c, uInk, smoothstep(.86 - w, .86 + w, d)); if (vA < .02) discard; }
  else if (uStyle == 5) { float e = .62 * (1. - vC.y * vC.y) - abs(vC.x); a = step(0., e); c *= .85 + .3 * vS; }
  else if (uStyle == 6) { float e = min(.8 - abs(vC.x), .5 - abs(vC.y)); a = step(0., e); c = mix(uInk, c, step(.09, e)); }
  else if (uStyle == 4) c = mix(c, c * vec3(.8, .86, 1.), step(.25, length(vC - vec2(-.2, .2))) * .5);
  else { vec2 q = abs(vC); a = 1. - smoothstep(.0, .06, q.x * q.y * 5. + d * .18 - .16); } // a four-pointed twinkle
  a *= uStyle == 0 || uStyle == 7 ? 1. : vA * uAlpha; if (a < .02) discard;
  gl_FragColor = vec4(c, a);
  #include <colorspace_fragment>
}`;

const BASE = { life: 6, size: 4, grow: 2.6, drift: [0, 0, 5], scatter: 3, color: '#ffffff', alpha: 0.6, power: 1, once: false };

/** A cloud of small things. `from` is a list of places, or a box: { box: [x0, y0, z0, x1, y1, z1], n }. */
export class Air extends T.Mesh {
  constructor(style, from, opts = {}) {
    const o = { ...BASE, ...opts };
    const many = Array.isArray(from) ? from.flatMap((p) => Array.from({ length: o.each || 6 }, () => p)) : Array.from({ length: from.n }, () => { const [a, b, c, d, e, f] = from.box; return [a + (d - a) * Math.random(), b + (e - b) * Math.random(), c + (f - c) * Math.random()]; });
    const g = new T.InstancedBufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
    g.setIndex([0, 1, 2, 0, 2, 3]);
    g.instanceCount = many.length;
    const tints = (o.colors || ['#ffffff']).map((c) => new T.Color(c));
    const at = new Float32Array(many.length * 3);
    const rnd = new Float32Array(many.length * 4);
    const tint = new Float32Array(many.length * 3);
    many.forEach((p, i) => { at.set(p.slice(0, 3), i * 3); const each = o.each || 6; rnd.set([Array.isArray(from) && !o.once ? (i % each) / each + Math.random() * 0.06 : Math.random(), Math.random(), Math.random(), Math.random()], i * 4); const t = tints[i % tints.length]; tint.set([t.r, t.g, t.b], i * 3); });
    g.setAttribute('aFrom', new T.InstancedBufferAttribute(at, 3));
    g.setAttribute('aRand', new T.InstancedBufferAttribute(rnd, 4));
    g.setAttribute('aTint', new T.InstancedBufferAttribute(tint, 3));
    const shiny = ['mote', 'firefly', 'ember'].includes(style);
    const solid = style === 'smoke' || style === 'steam' || style === 'confetti';
    super(g, new T.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthWrite: solid, side: T.DoubleSide, 
      uniforms: { uTime: clock, uInk: INK.uInk, uLife: { value: o.life }, uSize: { value: o.size }, uGrow: { value: o.grow }, uDrift: { value: new T.Vector3(...o.drift) }, uScatter: { value: o.scatter }, uColor: { value: new T.Color(o.color).multiplyScalar(o.power) }, uAlpha: { value: o.alpha }, uStyle: { value: STYLES[style] }, uStart: { value: clock.value }, uOnce: { value: o.once ? 1 : 0 } },
    }));
    this.frustumCulled = false;
    this.renderOrder = shiny ? 6 : 5;
    this.life = o.life;
  }

  set alpha(v) { this.material.uniforms.uAlpha.value = v; }
  get alpha() { return this.material.uniforms.uAlpha.value; }
}
export const PARTY = ['#e8b84a', '#c4473f', '#3f8f9a', '#f3e7cf', '#7a5aa8', '#6fa05c'];
