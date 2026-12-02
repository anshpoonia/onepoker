// Client-side shuffle verification.
//
// Before the deal the server publishes `commitment` = SHA-256 of 52 salted
// per-card hashes. After the hand it reveals {pos, card, salt} for every card
// that was shown. We check (1) the revealed hashes still produce the
// commitment we saw *before* the deal, and (2) each shown card hashes to the
// value committed at its deck position. Unshown cards stay secret.

async function sha256hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('');
}

export async function verifyHand(fairness, commitmentSeenBeforeDeal) {
  if (!globalThis.crypto || !crypto.subtle) return { ok: null, reason: 'unsupported' };
  const { root, hashes, revealed } = fairness;
  if (commitmentSeenBeforeDeal && commitmentSeenBeforeDeal !== root) {
    return { ok: false, reason: 'commitment changed during the hand' };
  }
  if (!Array.isArray(hashes) || hashes.length !== 52) return { ok: false, reason: 'bad reveal' };
  if ((await sha256hex(hashes.join(''))) !== root) return { ok: false, reason: 'hash list mismatch' };
  for (const r of revealed) {
    if ((await sha256hex(`${r.salt}:${r.card}`)) !== hashes[r.pos]) {
      return { ok: false, reason: `card at position ${r.pos} doesn't match` };
    }
  }
  return { ok: true, count: revealed.length };
}
