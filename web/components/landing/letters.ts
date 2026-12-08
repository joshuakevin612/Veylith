// "VEYLITH" drawn the same way as the logo: circuit traces with 45 degree corners and solder pads.
export type Point = [number, number];
export type Letter = { width: number; traces: Point[][] };

export const HEIGHT = 100;
export const GAP = 22;
const INSET = 9; // distance between the two parallel traces of a main stroke

export const LETTERS: Letter[] = [
  {
    // V
    width: 66,
    traces: [
      [[0, 0], [0, 64], [33, 100], [66, 64], [66, 0]],
      [[INSET, 8], [INSET, 60], [33, 86], [57, 60], [57, 18]],
    ],
  },
  {
    // E
    width: 54,
    traces: [
      [[54, 0], [10, 0], [0, 10], [0, 90], [10, 100], [54, 100]],
      [[INSET, 50], [42, 50]],
      [[44, INSET], [14, INSET], [INSET, 14], [INSET, 36]],
    ],
  },
  {
    // Y
    width: 64,
    traces: [
      [[0, 0], [0, 20], [32, 52], [32, 100]],
      [[64, 0], [64, 20], [32, 52]],
      [[41, 90], [41, 56], [55, 42]],
    ],
  },
  {
    // L
    width: 50,
    traces: [
      [[0, 0], [0, 90], [10, 100], [50, 100]],
      [[INSET, 12], [INSET, 86], [14, 91], [38, 91]],
    ],
  },
  {
    // I
    width: 30,
    traces: [
      [[0, 0], [30, 0]],
      [[0, 100], [30, 100]],
      [[11, 0], [11, 100]],
      [[20, 14], [20, 86]],
    ],
  },
  {
    // T
    width: 60,
    traces: [
      [[0, 0], [60, 0]],
      [[26, 0], [26, 100]],
      [[8, INSET], [17, INSET + 9], [17, 62]],
      [[35, 88], [35, INSET], [52, INSET]],
    ],
  },
  {
    // H
    width: 60,
    traces: [
      [[0, 0], [0, 100]],
      [[60, 0], [60, 100]],
      [[0, 50], [60, 50]],
      [[INSET, 10], [INSET, 32], [18, 41], [40, 41]],
    ],
  },
];

export const OFFSETS = LETTERS.map((_, i) => LETTERS.slice(0, i).reduce((sum, l) => sum + l.width + GAP, 0));
export const WIDTH = OFFSETS[OFFSETS.length - 1] + LETTERS[LETTERS.length - 1].width;
