// The places you can race. Pure data: a circuit is a closed curve through these
// points [x, z, height, half-width]; everything else is placed by how far round
// the lap it is (0…1) and how far right of the middle (d).
//
// The server never sees any of this. It only knows each lap's length, gates and
// number of card boxes (games/karts/rules.py); tests/test_karts_js.py checks
// that the two agree.

const ROW = [-5.4, -2.7, 0, 2.7, 5.4];

export const TRACKS = {
  cardroom: {
    name: 'The Card Room', kind: 'race', theme: 'cards', gates: 12,
    blurb: 'Felt, brass and a runaway die',
    points: [
      [0, 92, 0, 9], [55, 91, 0, 9], [104, 76, 0, 8.5], [128, 36, 0, 8], [112, -4, 0, 8], [70, -12, 0, 8],
      [38, 14, 1.5, 8], [4, 38, 4.5, 8], [-30, 24, 5, 8], [-32, -14, 3, 8], [0, -36, 0.8, 8], [30, -56, 0, 8],
      [32, -86, 0, 8], [2, -102, 0, 8.5], [-56, -98, 0, 8.5], [-104, -78, 0, 8], [-124, -34, 0, 8], [-96, 0, 0, 8], [-100, 40, 0, 8],
      [-92, 78, 0, 8.5], [-50, 92, 0, 9],
    ],
    rows: [[0.12, ROW], [0.36, ROW], [0.62, ROW], [0.86, ROW]],
    pads: [[0.045, 0], [0.515, -3.5], [0.66, 3.5], [0.945, 0]],
    blocks: [],
    movers: [{ at: 0.565, amp: 5.2, secs: 5.5, r: 1.7, kind: 'die' }],
  },
  study: {
    name: 'The Study', kind: 'race', theme: 'study', gates: 12,
    blurb: 'A figure of eight over a bridge of books',
    points: [
      [-62, 66, 0, 9], [-22, 62, 0, 8.5], [14, 40, 0, 8], [40, 6, 0, 8], [70, -26, 0, 8], [112, -44, 0, 8],
      [146, -20, 0, 8], [146, 24, 0, 8.5], [116, 52, 1, 8], [74, 46, 4.5, 8], [40, 24, 8.4, 7.6], [4, 0, 8.8, 7.6],
      [-30, -26, 6.4, 7.6], [-62, -52, 2, 8], [-100, -72, 0, 8], [-142, -58, 0, 8], [-154, -18, 0, 8], [-126, 8, 0, 8],
      [-118, 38, 0, 8], [-96, 62, 0, 9],
    ],
    rows: [[0.13, ROW], [0.4, ROW], [0.665, ROW], [0.885, ROW]],
    pads: [[0.05, 0], [0.3, 3], [0.44, -3], [0.7, 0]],
    blocks: [],
    movers: [{ at: 0.21, amp: 5, secs: 6, r: 1.5, kind: 'marble' }, { at: 0.8, amp: 5, secs: 5, r: 1.5, phase: 0.4, kind: 'marble' }],
  },
  garden: {
    name: 'The Night Garden', kind: 'race', theme: 'garden', gates: 14,
    blurb: 'Lanterns, hills and a proper hairpin',
    points: [
      [30, 104, 0, 9], [82, 102, 0, 9], [128, 84, 1, 8.5], [148, 46, 4, 8], [122, 16, 6.5, 8], [82, 22, 4, 8],
      [48, 50, 1, 8], [6, 62, 0, 8], [-26, 40, 0, 8], [-14, 8, 1.5, 8], [46, -8, 5, 8], [92, -22, 7.5, 8],
      [134, -40, 5, 8], [142, -80, 1.5, 8], [104, -102, 0, 8.5], [54, -92, 0, 8.5], [12, -64, 0, 8], [-28, -44, 2, 8],
      [-62, -66, 5, 8], [-90, -98, 4, 8], [-130, -86, 1, 8], [-136, -42, 0, 8], [-98, -20, 0, 8], [-84, 14, 0, 8],
      [-116, 44, 0, 8], [-112, 86, 0, 8.5], [-72, 104, 0, 9], [-20, 106, 0, 9],
    ],
    rows: [[0.1, ROW], [0.32, ROW], [0.55, ROW], [0.78, ROW], [0.92, ROW]],
    pads: [[0.035, 0], [0.235, -3], [0.47, 3], [0.6, 0], [0.955, 0]],
    blocks: [],
    movers: [{ at: 0.27, amp: 5, secs: 6.5, r: 1.6, kind: 'ball' }, { at: 0.69, amp: 5, secs: 5.5, r: 1.6, phase: 0.5, kind: 'ball' }],
  },
  wheel: {
    name: 'The Wheel', kind: 'arena', theme: 'wheel',
    blurb: 'Grab chips on a turning roulette wheel. Get hit and you spill them',
    radius: 64, hub: 8, disc: 26, turn: 0.42, // the disc turns this many radians a second and carries you with it
    posts: { n: 6, at: 45, r: 3.2 },
    boxes: { n: 12, at: 55 },
  },
};
export const RACES = Object.keys(TRACKS).filter((id) => TRACKS[id].kind === 'race');
