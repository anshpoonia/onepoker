// Client-side verification of the server's commitments (shuffles, dice rolls).
//
// Before play the server publishes `root` = SHA-256 over one salted hash per
// item. Afterwards it reveals {pos, value|card, salt} for every item that was
// shown. We check (1) the revealed hash list still produces the root we saw
// *before* play, and (2) each shown item hashes to the value committed at its
// position. Items nobody saw stay secret.

export async function sha256hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('');
}

export async function verifyCommitment(fairness, rootSeenBefore, expectedLength = null) {
  if (!globalThis.crypto || !crypto.subtle) return { ok: null, reason: 'unsupported' };
  const { root, hashes, revealed } = fairness || {};
  if (rootSeenBefore && rootSeenBefore !== root) return { ok: false, reason: 'commitment changed during play' };
  if (!Array.isArray(hashes) || (expectedLength != null && hashes.length !== expectedLength)) return { ok: false, reason: 'bad reveal' };
  if ((await sha256hex(hashes.join(''))) !== root) return { ok: false, reason: 'hash list mismatch' };
  for (const r of revealed || []) {
    const value = r.value ?? r.card;
    if ((await sha256hex(`${r.salt}:${value}`)) !== hashes[r.pos]) {
      return { ok: false, reason: `item at position ${r.pos} doesn't match` };
    }
  }
  return { ok: true, count: (revealed || []).length };
}

// Poker: a 52-card deck.
export const verifyHand = (fairness, seen) => verifyCommitment(fairness, seen, 52);
