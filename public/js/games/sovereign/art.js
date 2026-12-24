// Sovereign's line icons: House sigils, commands, resources and structures.
const svg = (body, cls = '') => `<svg class="sv-i ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;

export const SIGIL = {
  vael: svg('<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.4 2.2M12 1.8v1.7M12 20.5v1.7M1.8 12h1.7M20.5 12h1.7"/>'),
  korrin: svg('<path d="M5 20C6 13 7.5 8 11 3M10.5 21c.5-6 2-11 5.5-16M16 21c.2-4.5 1.5-8.5 4-12"/>'),
  ismere: svg('<path d="M12 2.8l7.5 2.9v5.6c0 4.9-3.1 8-7.5 9.9-4.4-1.9-7.5-5-7.5-9.9V5.7z"/><path d="M12 7.5v8.5M8.5 11h7"/>'),
  thessal: svg('<path d="M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z"/>'),
  orsa: svg('<path d="M12 3.5v17M7.5 20.5h9M5 7h14M5 7l-2.7 6.5h5.4zM19 7l-2.7 6.5h5.4z"/>'),
  cinder: svg('<path d="M12.3 2.5c.4 3.9 5.2 5.7 5.2 11a5.5 5.5 0 0 1-11 0c0-2.3 1.1-3.7 2.3-4.9.2 1.7.9 2.5 1.8 2.9-.4-3.2.2-6.5 1.7-9z"/><path d="M8 21.8h8"/>'),
  nocturne: svg('<path d="M19.5 14.6A8.3 8.3 0 1 1 9.4 4.5a6.7 6.7 0 0 0 10.1 10.1z"/><path d="M17 4.5v3M15.5 6h3"/>'),
  halcyon: svg('<circle cx="12" cy="12" r="3.6"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l2.7 2.7M16.3 16.3L19 19M19 5l-2.7 2.7M7.7 16.3L5 19"/>'),
};
export const CMD = {
  harvest: svg('<path d="M12 3v10.5M7.8 9.5l4.2 4.2 4.2-4.2M4 15.5V18a2.5 2.5 0 0 0 2.5 2.5h11A2.5 2.5 0 0 0 20 18v-2.5"/>'),
  forge: svg('<path d="M12 2.5l5.5 13L12 12.8l-5.5 2.7zM9 20h6M12 17v4.5"/>'),
  sail: svg('<path d="M3 18.5c6 0 6.5-11 16.5-11M15 3l4.7 4.5L15 12"/><circle cx="4" cy="18.5" r="1.4"/>'),
  raise: svg('<path d="M7 21V9.5L12 4l5 5.5V21M4 21h16M10 21v-5.5h4V21M12 4V1.8"/>'),
  turn: svg('<path d="M20.3 12a8.3 8.3 0 1 1-2.6-6M20.5 2.5V7H16"/><circle cx="12" cy="12" r="2.2"/>'),
};
export const RES = {
  ore: svg('<path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z"/><path d="M12 12l7.8-4.5M12 12v9M12 12L4.2 7.5"/>', 'res-ore'),
  ice: svg('<path d="M12 2.5v19M3.8 7.2l16.4 9.6M20.2 7.2L3.8 16.8M9.5 4.5L12 7l2.5-2.5M9.5 19.5L12 17l2.5 2.5"/>', 'res-ice'),
  gas: svg('<path d="M3.5 9H14a3 3 0 1 0-3-3M3.5 13.5h14a3 3 0 1 1-3 3M3.5 18h6.5"/>', 'res-gas'),
};
export const STRUCT = {
  lens: svg('<ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M2 12h6M16 8l6-3M16 12h6M16 16l6 3"/>'),
  bastion: svg('<path d="M12 2.8l7.5 2.9v5.6c0 4.9-3.1 8-7.5 9.9-4.4-1.9-7.5-5-7.5-9.9V5.7z"/>'),
  siphon: svg('<path d="M12 3s5.5 6 5.5 10.3a5.5 5.5 0 0 1-11 0C6.5 9 12 3 12 3zM9 21.5h6"/>'),
  gate: svg('<path d="M4.5 21V11.5a7.5 7.5 0 0 1 15 0V21M9 21v-9a3 3 0 0 1 6 0v9M3 21h18"/>'),
};
export const ICON = {
  star: '<svg class="sv-i sv-fill" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 1.5l2.6 7.9L22.5 12l-7.9 2.6L12 22.5l-2.6-7.9L1.5 12l7.9-2.6z"/></svg>',
  ship: '<svg class="sv-i sv-fill" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2l7.5 19L12 16.5 4.5 21z"/></svg>',
  shield: svg('<path d="M12 2.8l7.5 2.9v5.6c0 4.9-3.1 8-7.5 9.9-4.4-1.9-7.5-5-7.5-9.9V5.7z"/>'),
  flame: SIGIL.cinder,
  swap: svg('<path d="M4 8.5h14M14 4l4.5 4.5L14 13M20 15.5H6M10 11l-4.5 4.5L10 20"/>'),
  goal: svg('<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r=".8"/>'),
  center: svg('<circle cx="12" cy="12" r="3"/><path d="M12 2.5V6M12 18v3.5M2.5 12H6M18 12h3.5"/>'),
};
