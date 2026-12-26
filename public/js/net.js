// WebSocket connection that never gives up: exponential backoff with jitter,
// app-level heartbeats to detect dead links (mobile networks love those),
// and instant retry when the tab becomes visible or the network comes back.

export class Net {
  constructor(url, { onOpen, onMessage, onStatus, onFast }) {
    this.url = url;
    this.onOpen = onOpen;
    this.onMessage = onMessage;
    this.onStatus = onStatus;
    this.onFast = onFast;
    this.ws = null;
    this.attempt = 0;
    this.timer = null;
    this.pingTimer = null;
    this.lastHeard = 0;
    this.everOpened = false;
    window.addEventListener('online', () => this.kick());
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') this.kick();
    });
  }

  get open() {
    return this.ws && this.ws.readyState === WebSocket.OPEN;
  }

  connect() {
    clearTimeout(this.timer);
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) return;
    this.onStatus(this.everOpened ? 'reconnecting' : 'connecting');
    let ws;
    try {
      ws = new WebSocket(this.url);
    } catch (e) {
      this.schedule();
      return;
    }
    this.ws = ws;
    ws.onopen = () => {
      this.attempt = 0;
      this.everOpened = true;
      this.lastHeard = Date.now();
      this.onStatus('open');
      this.startPing();
      this.onOpen();
    };
    ws.onmessage = (ev) => {
      this.lastHeard = Date.now();
      // "~…" is the fast lane: positions in a moving game, handed over as they are.
      if (typeof ev.data === 'string' && ev.data[0] === '~') { this.onFast?.(ev.data.slice(1)); return; }
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      this.onMessage(msg);
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.stopPing();
      this.ws = null;
      this.onStatus('reconnecting');
      this.schedule();
    };
    ws.onerror = () => { /* onclose follows */ };
  }

  schedule() {
    clearTimeout(this.timer);
    const base = Math.min(6000, 400 * 2 ** this.attempt);
    const delay = base * (0.7 + Math.random() * 0.6);
    this.attempt++;
    this.timer = setTimeout(() => this.connect(), delay);
  }

  kick() {
    if (!this.open) {
      this.attempt = 0;
      if (this.ws) { try { this.ws.close(); } catch {} this.ws = null; }
      this.connect();
    } else {
      this.send({ t: 'ping' });
    }
  }

  startPing() {
    this.stopPing();
    this.pingTimer = setInterval(() => {
      if (!this.open) return;
      if (Date.now() - this.lastHeard > 30000) {
        // Silent for too long: the socket is probably dead. Force a reconnect.
        try { this.ws.close(); } catch {}
        return;
      }
      this.send({ t: 'ping' });
    }, 10000);
  }

  stopPing() {
    clearInterval(this.pingTimer);
    this.pingTimer = null;
  }

  send(obj) {
    if (!this.open) return false;
    this.ws.send(JSON.stringify(obj));
    return true;
  }

  /** The fast lane: newest position or nothing. If the line is backed up, this one is simply skipped. */
  sendFast(text) {
    if (!this.open || this.ws.bufferedAmount > 2000) return false;
    this.ws.send(`~${text}`);
    return true;
  }
}
