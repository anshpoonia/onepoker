// The door to the 3D layer. A game asks for a view (a file in ./three) on one of
// its elements; it loads after the game is already playable, and if the device
// can't do it, or "Simple graphics" is on, the flat version just stays.
//
//   fx = open3D(element, 'mirror', {…});   fx.sync(data);   fx.close();
import { onLook, simple } from './look.js';

let can = null;
export function webgl() {
  if (can === null) {
    try {
      const gl = document.createElement('canvas').getContext('webgl2');
      can = !!gl;
      gl?.getExtension('WEBGL_lose_context')?.loseContext();
    } catch { can = false; }
  }
  return can;
}

// Changes that move nothing: the countdown rings and ticking clocks.
const noise = (m) => m.target instanceof SVGElement || (m.type === 'childList' && [...m.addedNodes, ...m.removedNodes].every((n) => n.nodeType === 3));

export function open3D(host, name, opts = {}) {
  let view = null;
  let dead = false;
  let turn = 0;
  let data;
  let queued = false;

  function stop() {
    view?.dispose();
    view = null;
    host.classList.remove('fx');
  }
  function sync() {
    if (!view) return;
    try { view.sync(data); } catch (e) { console.warn('3D switched off:', e); stop(); }
    changes?.takeRecords(); // what the view itself just touched isn't news
  }
  function soon() {
    if (queued) return;
    queued = true;
    queueMicrotask(() => { queued = false; sync(); });
  }
  async function start() {
    const mine = ++turn;
    stop();
    if (simple() || !webgl()) return;
    try {
      const mod = await import(`./three/${name}.js`);
      if (dead || mine !== turn) return;
      view = new mod.View(host, { ...opts, lost: () => { if (!dead) stop(); } });
      host.classList.add('fx');
      sync();
    } catch (e) {
      console.warn('3D unavailable:', e);
      if (mine === turn) stop();
    }
  }

  const unlisten = onLook(start);
  const size = new ResizeObserver(() => { view?.resize(); sync(); });
  size.observe(host);
  // Views that follow the page (opts.watch) are re-read whenever it changes or finishes moving.
  const changes = opts.watch ? new MutationObserver((list) => { if (!list.every(noise)) soon(); }) : null;
  changes?.observe(host, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'style', 'data-n'] });
  const settled = opts.watch ? ['transitionend', 'animationend'] : [];
  for (const e of settled) host.addEventListener(e, soon);
  start();

  return {
    get live() { return !!view; },
    get view() { return view; },
    sync(d) { data = d; sync(); },
    close() {
      dead = true;
      unlisten();
      size.disconnect();
      changes?.disconnect();
      for (const e of settled) host.removeEventListener(e, soon);
      stop();
    },
  };
}
