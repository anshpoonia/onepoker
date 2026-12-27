// One quiet line icon per game, drawn in the current text colour.
const svg = (body) => `<svg class="gi" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
const dot = (x, y, r = 1.05) => `<circle cx="${x}" cy="${y}" r="${r}" fill="currentColor" stroke="none"/>`;

export const ICONS = {
  // a spade
  poker: svg('<path d="M12 3.2c2.2 3.3 7.3 6 7.3 10a3.9 3.9 0 0 1-6.6 2.8c.2 1.9.8 3.4 2 4.8H9.3c1.2-1.4 1.8-2.9 2-4.8a3.9 3.9 0 0 1-6.6-2.8c0-4 5.1-6.7 7.3-10z"/>'),
  // a pawn at the wheel
  karts: svg('<path d="M2.800 16.200v-2.600l3.700-1.300h4.200l1.500-2.200h3.300l1.600 2.200 3.300.7 1 1.700v1.500h-1.600M8.800 16.200h6.200"/><circle cx="6.500" cy="16.800" r="2.300"/><circle cx="17.300" cy="16.800" r="2.300"/><circle cx="9" cy="6.600" r="1.700"/><path d="M7.500 12.200c.6-1.100.9-2.300.9-4M10.500 12c-.5-1.100-.8-2.200-.8-3.800"/>'),
  // soot: a works with its chimney smoking
  soot: svg('<path d="M3 20.500V12l5-3.500V12l5-3.500V12h2.500L16.300 6h2.400l.8 14.500zM6.500 16.500h2M11 16.500h2M17.500 3.200c.6-1.200 2-1.200 2.500-.2.900-.4 1.900.3 1.500 1.400"/>'),
  // a cairn: stones piled up to mark the way
  cairn: svg('<path d="M4 20.500c-.8-2.400.6-4 3-4h10c2.400 0 3.800 1.600 3 4zM6.500 16.500c-.6-2.200.8-3.600 2.800-3.600h5.600c2 0 3.300 1.400 2.700 3.600M8.800 12.900c-.5-1.900.6-3.200 2.200-3.200h2.300c1.600 0 2.600 1.300 2.100 3.200M10.500 9.700c-1.300-1.700-.4-4.200 1.600-4.200s2.900 2.500 1.600 4.200"/>'),
  // a walking machine
  colossus: svg('<path d="M6.5 4.5h11l2 6h-15zM7.5 10.5l-3 4.5 2 5.5M16.5 10.5l3 4.5-2 5.5M11 10.5v3.5M13 10.5v3.5"/><circle cx="12" cy="7.5" r="1.2"/>'),
  // a flag planted on a globe
  marshal: svg('<path d="M4 15.500a8.500 8.500 0 0 0 16 0M4 15.500c4.800-2.200 11.200-2.200 16 0M12 13.900V3M12 3.600h6.600l-1.900 2.500 1.900 2.500H12"/>'),
  // a ringed planet
  sovereign: svg('<circle cx="12" cy="12" r="4.6"/><path d="M16.2 9.9c3 .3 5 1 5 2.1 0 1.700-4.100 3-9.200 3s-9.200-1.300-9.200-3c0-1.100 2-1.800 5-2.100"/>'),
  // a little skyline
  tycoon: svg('<path d="M3 20.500h18M5 20.500v-8h4.500v8M9.500 20.500V4.500h5v16M14.500 20.500v-10H19v10M12 8v.01M12 11.500v.01M12 15v.01"/>'),
  // two cards, face values 21
  blackjack: svg('<rect x="3.800" y="6.200" width="9.500" height="13.300" rx="1.600" transform="rotate(-8 8.500 12.800)"/><path d="M13.700 5.300l4.900.7a1.600 1.600 0 0 1 1.400 1.800l-1.500 10.300a1.600 1.600 0 0 1-1.800 1.400l-2.600-.4"/><path d="M7 10.200l1.400 1.900-1 2.100-1.400-1.900z"/>'),
  // a fan of three cards
  bluff: svg('<path d="M8.200 19.800L4 9.300l5-2M15.800 19.800L20 9.300l-5-2"/><rect x="8" y="4" width="8" height="12.500" rx="1.400"/><path d="M12 8.300a1.300 1.300 0 1 1 .6 1.200c-.4.300-.6.500-.6 1M12 12.500v.01"/>'),
  // a compass: North, East, South, West
  bridge: svg('<circle cx="12" cy="12" r="8.800"/><path d="M12 6l1.900 4.100L18 12l-4.100 1.900L12 18l-1.900-4.100L6 12l4.100-1.900z"/>'),
  // two dice
  dice: svg(`<rect x="3.500" y="9" width="11" height="11" rx="2.400"/><path d="M9 6.200l.4-1a2.400 2.400 0 0 1 3.100-1.400l6.600 2.500a2.400 2.400 0 0 1 1.400 3.100L18 16"/>${dot(6.600, 12.100)}${dot(9, 14.500)}${dot(11.400, 16.900)}`),
  // a crescent moon over a roof
  mafia: svg('<path d="M19.500 5.800a4.600 4.600 0 1 1-5.800-3 3.700 3.700 0 0 0 5.800 3z"/><path d="M3 20.500h18M5 20.500v-6.200l5.500-4.300 5.500 4.300v6.200M9 20.500v-3.500h3v3.500"/>'),
  // a vault door
  getaway: svg('<rect x="3.500" y="3.500" width="17" height="17" rx="2.600"/><circle cx="12" cy="12" r="4.600"/><path d="M12 5.800v3M12 15.200v3M5.800 12h3M15.200 12h3"/>'),
  // a nib
  inkling: svg('<path d="M4 20l2-6.800L15.200 4a2.400 2.400 0 0 1 3.400 0l1.400 1.400a2.400 2.400 0 0 1 0 3.400L10.800 18z"/><path d="M4 20l6-6M13 6.200l4.800 4.800"/>'),
  // a 2×2 grid of cards, one of them about to go off
  kabom: svg('<rect x="4" y="3" width="6.500" height="8.500" rx="1.200"/><rect x="4" y="13" width="6.500" height="8.500" rx="1.200"/><rect x="13" y="13" width="6.500" height="8.500" rx="1.200"/><path d="M16.500 2.500v3M16.500 9.500v2M12.500 7.200h2M18.800 7.200h2.200M13.700 4.200l1.300 1.300M19.500 4.200l-1.300 1.300"/>'),
  // a conical hat over a card
  sam: svg('<path d="M12 3L2.500 10.800c2.600 1.500 5.900 2.200 9.500 2.200s6.900-.7 9.500-2.200z"/><path d="M7.500 12.700v6.800a1.400 1.400 0 0 0 1.400 1.400h6.200a1.400 1.400 0 0 0 1.400-1.400v-6.800M12 15.200v3"/>'),
};
