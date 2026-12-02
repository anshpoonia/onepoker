// Shared client bits for turn-based "match" games (Liar's Dice, Bluff):
// host controls, scoreboard text and the "you're away / out / watching" dock lines.

export function plural(n, one, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

export function matchHostButtons(st) {
  const r = st.room;
  const btns = [];
  if (r.status === 'lobby') btns.push(`<button class="btn primary small" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
  if (r.status === 'playing') {
    btns.push(r.paused ? '<button class="btn primary small" data-act="resume">Resume</button>' : '<button class="btn small" data-act="pause">Pause</button>');
    btns.push('<button class="btn danger small" data-act="end">End game</button>');
  }
  if (r.status === 'over') btns.push('<button class="btn primary small" data-act="start">Play again</button>');
  if (r.status !== 'playing' && r.game_no) btns.push('<button class="btn ghost small" data-g="reset-scores">Reset scores</button>');
  return btns.join('');
}

export function winsText(p) {
  return plural(p.wins || 0, 'win');
}

// Status line for someone who isn't on the clock. Returns [bits, buttons].
export function idleDock(st, p, inGame, outText) {
  const bits = [];
  const btns = [];
  const live = st.room.status === 'playing';
  if (st.room.status === 'lobby') {
    if (p && st.room.host === st.me) btns.push(`<button class="btn primary" data-act="start" ${st.players.length < 2 ? 'disabled' : ''}>Start game</button>`);
    else bits.push('<span>Waiting for the host to start</span>');
  } else if (live && p?.away && inGame) {
    bits.push('<span>You\'re away — the table is playing for you</span>');
    btns.push('<button class="btn primary" data-g="back">I\'m back</button>');
  } else if (live && p?.spectating) {
    bits.push('<span>You\'re watching — you\'ll play from the next game</span>');
  } else if (live && !inGame) {
    bits.push(`<span>${outText}</span>`);
  }
  return [bits, btns];
}
