// The light in each place, as a comic would print it: what colour the sun leaves things, what
// colour the shade is, where the light comes from, and the paper behind everything.
import * as T from '../vendor/three/three.module.min.js';
import { DOTS, INK } from './craft.js';

const base = { lit: '#fffaf0', shade: '#6f619c', from: [-0.52, -0.62, 1], glow: 0, vivid: 1.22, paper: ['#8fc6dd', '#f3e6c6'], print: '#5fa3c4', rays: 0, amount: 0.5 };
const mood = (o) => ({ ...base, ...o });
export const MOODS = {
  noon: mood({}),
  golden: mood({ lit: '#ffeecb', shade: '#7a5a94', paper: ['#7fb2c9', '#ffd48a'], print: '#e79a54' }),
  alpine: mood({ lit: '#fffaf2', shade: '#6d78b4', paper: ['#5aa3d6', '#e6f1f6'], print: '#3f86bf' }),
  steel: mood({ lit: '#fff3df', shade: '#66638f', paper: ['#8da6b8', '#ecdcb9'], print: '#6d8a9f' }),
  smog: mood({ lit: '#ffe9c9', shade: '#6e5583', paper: ['#a58f86', '#f0c38c'], print: '#8b6f68' }),
  dusk: mood({ lit: '#ffc69a', shade: '#574a94', glow: 1.1, vivid: 1.3, paper: ['#3b3a7c', '#f58a5a'], print: '#24224f' }),
  night: mood({ lit: '#9db4f0', shade: '#2c2f6b', glow: 1.7, vivid: 1.3, paper: ['#0c1030', '#34337a'], print: '#070920' }),
  // indoors, under a lamp
  lounge: mood({ lit: '#fff6e6', shade: '#6a5190', from: [-0.42, -0.56, 1], glow: 1.6 }),
  study: mood({ lit: '#fff0d6', shade: '#7a5580', from: [-0.46, -0.58, 1], glow: 1.6 }),
};

/** The page everything is printed on: two colours, dots growing from one side, and (for a card table) rays from the middle. It's behind everything and costs almost nothing. */
export class Paper extends T.Mesh {
  constructor() {
    super(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({
      depthTest: false, depthWrite: false,
      uniforms: { uA: { value: new T.Color() }, uB: { value: new T.Color() }, uC: { value: new T.Color() }, uSize: { value: new T.Vector2(1, 1) }, uAt: { value: new T.Vector2(0.5, 0.5) }, uRays: { value: 0 }, uAmount: { value: 0.5 }, uTurn: { value: 0 }, uOrigin: INK.uOrigin, uPx: INK.uPx, uDot: INK.uDot },
      vertexShader: 'varying vec2 v; void main(){ v = position.xy * .5 + .5; gl_Position = vec4(position.xy, 1., 1.); }',
      fragmentShader: `varying vec2 v; uniform vec3 uA, uB, uC; uniform vec2 uSize, uAt; uniform float uRays, uAmount, uTurn; ${DOTS}
        void main(){
          vec2 q = (v - uAt) * uSize; float r = length(q) / length(uSize) * 2.;
          vec3 c = uRays > .5 ? mix(uB, uA, smoothstep(.1, 1.1, r)) : mix(uB, uA, smoothstep(.0, 1., v.y));
          if (uRays > .5) { float a = atan(q.y, q.x) + uTurn, k = a / 6.28318 * 22., f = abs(fract(k) - .5) * 2., w = fwidth(k) * 2.; w = min(w, .5); c = mix(c, mix(c, uA, .5), smoothstep(.5 - w, .5 + w, f) * smoothstep(.12, .3, r)); }
          float amount = uRays > .5 ? smoothstep(.45, 1.35, r) * uAmount : smoothstep(.25, 1.15, v.y) * uAmount;
          c = mix(c, uC, dots(amount, 2.6));
          gl_FragColor = vec4(c, 1.);
          #include <colorspace_fragment>
        }`,
    }));
    this.frustumCulled = false;
    this.renderOrder = -100;
  }

  set(m) {
    const u = this.material.uniforms;
    u.uA.value.set(m.paper[0]); u.uB.value.set(m.paper[1]); u.uC.value.set(m.print); u.uRays.value = m.rays ? 1 : 0; u.uAmount.value = m.amount;
  }
}
