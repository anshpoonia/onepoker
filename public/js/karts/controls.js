// Keyboard, touch and gamepad, all turned into the same four pedals.
import { clamp } from './world.js';

const KEYS = {
  ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right', ArrowUp: 'gas', KeyW: 'gas', ArrowDown: 'brake', KeyS: 'brake',
  ShiftLeft: 'drift', ShiftRight: 'drift', KeyX: 'drift', KeyC: 'back',
};
const typing = (e) => /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName) || e.target?.isContentEditable;

export class Controls {
  /** act(name): 'play' | 'play1'…'play3' | 'reset' | 'next' · active(): are we driving? */
  constructor(root, { act, active }) {
    this.root = root;
    this.act = act;
    this.active = active;
    this.down = new Set();
    this.pad = { x: 0, id: null };
    this.touch = new Set();
    this.auto = false; // keep the foot down (always, on a touch screen)
    this.used = matchMedia('(pointer: coarse)').matches ? 'touch' : 'keys';
    this.off = new AbortController();
    const on = (t, e, fn, o = {}) => t.addEventListener(e, fn, { signal: this.off.signal, ...o });
    on(window, 'keydown', (e) => this.key(e, true));
    on(window, 'keyup', (e) => this.key(e, false));
    on(root, 'pointerdown', (e) => { if (e.pointerType === 'touch') this.used = 'touch'; }, { capture: true });
    on(window, 'blur', () => { this.down.clear(); this.touch.clear(); this.pad.x = 0; });
    this.on = on;
    this.padState = {};
  }

  key(e, down) {
    const k = KEYS[e.code];
    if (!down) { if (k) this.down.delete(k); return; }
    if (typing(e) || e.metaKey || e.ctrlKey || e.altKey || !this.active()) return;
    if (k) { this.down.add(k); this.used = 'keys'; e.preventDefault(); return; }
    if (e.repeat) { if (e.code === 'Space') e.preventDefault(); return; }
    const act = { Space: 'play', Enter: 'play', Digit1: 'play1', Digit2: 'play2', Digit3: 'play3', KeyR: 'reset', Tab: 'next' }[e.code];
    if (act && this.act(act)) { e.preventDefault(); if (document.activeElement?.tagName === 'BUTTON') document.activeElement.blur(); }
  }

  /** Wire up the on-screen controls once they exist. */
  bind({ steer, knob, drift, brake }) {
    const on = this.on;
    const move = (e) => {
      const b = steer.getBoundingClientRect();
      this.pad.x = clamp((e.clientX - this.pad.at) / Math.min(62, b.width * 0.3), -1, 1);
      knob.style.transform = `translateX(${this.pad.x * 46}px)`;
    };
    on(steer, 'pointerdown', (e) => {
      e.preventDefault();
      this.used = 'touch';
      this.pad.id = e.pointerId;
      const b = steer.getBoundingClientRect();
      this.pad.at = b.left + b.width / 2;
      try { steer.setPointerCapture(e.pointerId); } catch { /* already gone */ }
      move(e);
    });
    on(steer, 'pointermove', (e) => { if (e.pointerId === this.pad.id) move(e); });
    for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) on(steer, n, (e) => { if (e.pointerId === this.pad.id) { this.pad.id = null; this.pad.x = 0; knob.style.transform = ''; } });
    for (const [el, name] of [[drift, 'drift'], [brake, 'brake']]) {
      on(el, 'pointerdown', (e) => { e.preventDefault(); this.used = 'touch'; this.touch.add(name); el.classList.add('on'); try { el.setPointerCapture(e.pointerId); } catch { /* already gone */ } });
      for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) on(el, n, () => { this.touch.delete(name); el.classList.remove('on'); });
    }
    for (const el of [steer, drift, brake]) on(el, 'contextmenu', (e) => e.preventDefault());
  }

  gamepad() {
    const g = [...(navigator.getGamepads?.() || [])].find((p) => p?.connected && p.mapping === 'standard');
    if (!g) return null;
    const b = (i) => !!g.buttons[i]?.pressed;
    const x = Math.abs(g.axes[0]) > 0.14 ? g.axes[0] : b(14) ? -1 : b(15) ? 1 : 0;
    const now = { gas: b(0) || g.buttons[7]?.value > 0.2, brake: b(1) || g.buttons[6]?.value > 0.2, drift: b(5) || b(4), back: b(3), play: b(2) };
    if (now.play && !this.padState.play && this.active()) this.act('play');
    this.padState = now;
    if (x || now.gas || now.brake || now.drift) this.used = 'pad';
    return { x, ...now };
  }

  /** What the driver wants right now, written into `out`. Before the start only a real foot on the gas counts. */
  read(out, started = true) {
    const d = this.down;
    const g = this.gamepad();
    out.steer = clamp((d.has('right') ? 1 : 0) - (d.has('left') ? 1 : 0) + this.pad.x + (g?.x || 0), -1, 1);
    out.brake = d.has('brake') || this.touch.has('brake') || !!g?.brake;
    out.drift = d.has('drift') || this.touch.has('drift') || !!g?.drift;
    out.gas = d.has('gas') || !!g?.gas || (started && (this.auto || this.used === 'touch') && !out.brake);
    this.back = d.has('back') || !!g?.back;
    return out;
  }

  close() { this.off.abort(); }
}
