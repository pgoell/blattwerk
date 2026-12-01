// The Nachbarzahlen block (#1079): Vorgänger and Nachfolger, Nachbarzehner and Nachbarhunderter, each task a row of a
// table (left neighbour | number | right neighbour). A pure function of the block's settings and its seed, so that the
// editor, the thumbnail and the PDF draw the same rows.
//
// The contract, which the generator, the drawing and the panel keep:
//
// Stored shape: a block `{ type: "nachbarzahlen", props: NachbarzahlenProps }`.
// - `count` rows (1 to 24, default 8) over `columns` tables side by side (1 to 3, default 2): table t holds the rows
//   t · per to (t + 1) · per − 1, per = ceil(count / across), across = min(columns, count).
// - `max`, the Zahlenraum: 100, 1000 or 10000 (default 1000); any other value gives 1000.
// - `kind`: "one" (Vorgänger und Nachfolger: n − 1 and n + 1), "ten" (Nachbarzehner), "hundred" (Nachbarhunderter) or
//   "mixed" (each row its own of these). "hundred" needs max 1000 or more; with max 100 it gives "ten", and "mixed"
//   draws only "one" and "ten" there. Default "one".
// - `given`: "middle" (the number shows, the pupil writes both neighbours), "side" (one neighbour shows, the pupil
//   writes the number and the other neighbour), "mixed" (each row one of the two). A neighbour alone tells the number
//   only for Vorgänger and Nachfolger: a row of "ten" or "hundred" always shows its number. Default "middle".
// - `edge` (Übergänge): every second row (index 0, 2, ...) takes a number whose neighbours cross a ten, a hundred or a
//   thousand, where children make most mistakes: for "one" a number ending in 0 or 9 (399, 400, 990), for "ten" a
//   number in the last or first ten of a hundred (395, 403), for "hundred" one in the last or first hundred of a
//   thousand (950, 1020). Default false.
// - `whole` (Volle Zehner und Hunderter): a row of "ten" or "hundred" may take a number that is a full ten or hundred
//   itself. The rule the block states: its neighbours are the ten or hundred below and above it, so the Nachbarzehner
//   of 340 are 330 and 350, and the Nachbarhunderter of 700 are 600 and 800. Without it such a number never comes.
//   Default false.
// - `seed` alone gives the rows.
//
// The neighbours of n with unit u (1, 10 or 100): u = 1, n − 1 and n + 1; else lo = floor(n / u) · u, hi = lo + u when
// n is not a multiple of u, and n − u, n + u when it is. Every number of a row lies in 0 to max: n is 1 to max − 1, and
// a full ten or hundred needs n − u ≥ 0 and n + u ≤ max.
//
// The drawn rows (`made`, memo of 50, `rng` from zahlenmauer.ts), per row i, in this order of draws:
// 1. one draw for the kind ("mixed": among the kinds the Zahlenraum takes, else the block's kind);
// 2. up to 60 tries of one draw each, n = 1 + floor(next() · (max − 1)); a try that breaks the rules above (a full
//    ten or hundred without `whole`, no crossing on an `edge` row, a number an earlier row has) is dropped, and after
//    60 tries the first number that keeps the rules, counting up from the last try, stays;
// 3. one draw for what shows ("mixed": side when next() < 1/2) and one for the side (left when next() < 1/2).
//    "side" applies to a row of "one" only; else the row shows its number.
//
// The drawing (sheet/blocks/nachbarzahlen.tsx): `div.nachbarzahlen` (`.solved` in the key) holds one svg with viewBox
// 0 0 vbW vbH. Each table `g.table[data-table=t]` at x t · (TW + CG): a head row `g.head` of three cells (with
// "mixed" a fourth, narrow one at the left, empty) filled #eeeeee with `text.head` words HEADS[kind] ("mixed": "Nachbar",
// "Zahl", "Nachbar"); then each row `g.row[data-task=i]` with its cells `rect.cell` (white, stroke #222 of 0.3),
// with "mixed" a `text.kind` in the narrow cell ("Einer", "Zehner", "Hunderter"), a shown number as `text.given` (#222)
// and in the key each other one as `text.answer` (#c0392b). Units: a cell CW = 30 wide, the narrow cell KW = 22, a
// row RH = 9 high, the head HH = 9; tables CG = 8 apart. TW = 3 · CW (+ KW with "mixed"); vbW = across · TW + (across
// − 1) · CG + 1, vbH = HH + per · RH + 1. A new block is inserted at min(vbW, 180) wide; `heightFor(p, w)` is
// vbH · min(w / vbW, 1).
//
// The panel (pages/Nachbarzahlen.tsx): steppers "Eine Aufgabe weniger" / "Eine Aufgabe mehr", "Weniger Tabellen
// nebeneinander" / "Mehr Tabellen nebeneinander"; selects "Zahlenraum", "Nachbarn" (KINDS), "Gegeben" (GIVEN); switches
// "Übergänge" and "Volle Zehner und Hunderter"; button "Neu würfeln". Every setting is one undo step.

import { rng } from "./zahlenmauer";

export type NachbarzahlenProps = {
  /** Number of tasks, one row each, over the tables side by side. Default 8.
   * @minimum 1
   * @maximum 24
   */
  count: number;
  /** Number of tables side by side; the rows are shared out among them. Default 2.
   * @minimum 1
   * @maximum 3
   */
  columns: number;
  /** The Zahlenraum: 100, 1000 or 10000. Every number of a row lies in 0 to max. Any other value gives 1000. Default 1000. */
  max: number;
  /** Which neighbours: "one" Vorgänger and Nachfolger (399 | 400 | 401), "ten" Nachbarzehner (330 | 336 | 340), "hundred" Nachbarhunderter (300 | 336 | 400), "mixed" each row one of them, named at its left. "hundred" needs max 1000 or more, else it gives "ten". Default "one". */
  kind: "one" | "ten" | "hundred" | "mixed";
  /** What shows: "middle" the number (the pupil writes both neighbours), "side" one neighbour (the pupil writes the number and the other neighbour; only for Vorgänger and Nachfolger, a row of Nachbarzehner or Nachbarhunderter shows its number), "mixed" each row one of the two. The answer key fills every gap. Default "middle". */
  given: "middle" | "side" | "mixed";
  /** Übergänge: every second row takes a number whose neighbours cross a ten, a hundred or a thousand (399, 400, 990; Nachbarzehner of 395; Nachbarhunderter of 950). Default false. */
  edge?: boolean;
  /** Volle Zehner und Hunderter: a row of Nachbarzehner or Nachbarhunderter may take a full ten or hundred; its neighbours are the ten or hundred below and above it (Nachbarzehner of 340: 330 and 350). Without it such a number never comes. Default false. */
  whole?: boolean;
  /** Seed for the random numbers. The same seed always gives the same rows. */
  seed: number;
};

export type RowKind = "one" | "ten" | "hundred";
// A row: its kind, its three numbers (left neighbour, number, right neighbour) and which of them shows.
export type Row = { kind: RowKind; numbers: [number, number, number]; shown: [boolean, boolean, boolean] };
export type Made = { rows: Row[] };

export const DEFAULTS: Omit<NachbarzahlenProps, "seed"> = { count: 8, columns: 2, max: 1000, kind: "one", given: "middle" };
// The panel's words.
export const KINDS: [NachbarzahlenProps["kind"], string][] = [
  ["one", "Vorgänger und Nachfolger"],
  ["ten", "Nachbarzehner"],
  ["hundred", "Nachbarhunderter"],
  ["mixed", "Gemischt"],
];
export const GIVEN: [NachbarzahlenProps["given"], string][] = [
  ["middle", "Die Zahl"],
  ["side", "Ein Nachbar"],
  ["mixed", "Gemischt"],
];
// The words of the head row, and the name of a row's kind in a mixed table.
export const HEADS: Record<NachbarzahlenProps["kind"], [string, string, string]> = {
  one: ["Vorgänger", "Zahl", "Nachfolger"],
  ten: ["Nachbarzehner", "Zahl", "Nachbarzehner"],
  hundred: ["Nachbarhunderter", "Zahl", "Nachbarhunderter"],
  mixed: ["Nachbar", "Zahl", "Nachbar"],
};
export const KIND_NAMES: Record<RowKind, string> = { one: "Einer", ten: "Zehner", hundred: "Hunderter" };
const UNIT: Record<RowKind, number> = { one: 1, ten: 10, hundred: 100 };

const pick = <T>(list: readonly [T, string][], x: unknown, fallback: T): T => (list.some(([v]) => v === x) ? (x as T) : fallback);

// The settings as the block takes them, whatever a stored sheet holds.
export function sane(p: NachbarzahlenProps): NachbarzahlenProps {
  const max = p.max === 100 || p.max === 10000 ? p.max : 1000;
  const kind = pick(KINDS, p.kind, DEFAULTS.kind);
  return {
    count: Number.isInteger(p.count) && p.count >= 1 && p.count <= 24 ? p.count : DEFAULTS.count,
    columns: Number.isInteger(p.columns) && p.columns >= 1 && p.columns <= 3 ? p.columns : DEFAULTS.columns,
    max,
    kind: kind === "hundred" && max < 1000 ? "ten" : kind,
    given: pick(GIVEN, p.given, DEFAULTS.given),
    ...(p.edge === true ? { edge: true } : {}),
    ...(p.whole === true ? { whole: true } : {}),
    seed: Number.isFinite(p.seed) ? p.seed : 0,
  };
}

// The left and right neighbour of n with the unit of `kind`.
export function neighbours(kind: RowKind, n: number): [number, number] {
  const u = UNIT[kind];
  if (u === 1 || n % u === 0) return [n - u, n + u];
  const lo = Math.floor(n / u) * u;
  return [lo, lo + u];
}

// Whether n keeps the rules of a row: in the Zahlenraum with both neighbours, a full ten or hundred only with `whole`,
// and on an edge row a crossing.
function fits(p: NachbarzahlenProps, kind: RowKind, n: number, edge: boolean): boolean {
  if (n < 1 || n > p.max - 1) return false;
  const u = UNIT[kind];
  if (u > 1 && n % u === 0 && !p.whole) return false;
  const [lo, hi] = neighbours(kind, n);
  if (lo < 0 || hi > p.max) return false;
  if (!edge) return true;
  // The digit of n one place up from the unit: a crossing when it is the last or the first of its kind.
  const r = n % (u * 10);
  return kind === "one" ? r === 0 || r === 9 : r >= 9 * u || r < u;
}

const memo = new Map<string, Made>();

export function made(props: NachbarzahlenProps): Made {
  const p = sane(props);
  const key = JSON.stringify(p);
  const old = memo.get(key);
  if (old) return old;
  const next = rng(p.seed);
  const kinds: RowKind[] = p.max >= 1000 ? ["one", "ten", "hundred"] : ["one", "ten"];
  const used = new Set<number>();
  const rows: Row[] = [];
  for (let i = 0; i < p.count; i++) {
    const k = next();
    const kind: RowKind = p.kind === "mixed" ? kinds[Math.floor(k * kinds.length)] : p.kind;
    const edge = !!p.edge && i % 2 === 0;
    const ok = (n: number) => fits(p, kind, n, edge) && !used.has(n);
    let n = 0;
    let last = 1;
    for (let t = 0; t < 60 && !n; t++) {
      last = 1 + Math.floor(next() * (p.max - 1));
      if (ok(last)) n = last;
    }
    // Counting up from the last try, round the Zahlenraum: a number that keeps the rules, a repeat if need be.
    for (let d = 0; !n && d < 2 * p.max; d++) {
      const m = 1 + ((last - 1 + d) % (p.max - 1));
      if (d < p.max ? ok(m) : fits(p, kind, m, edge)) n = m;
    }
    used.add(n);
    const side = p.given === "side" || (p.given === "mixed" && next() < 0.5);
    const left = next() < 0.5;
    const [lo, hi] = neighbours(kind, n);
    const shown: Row["shown"] = side && kind === "one" ? [left, false, !left] : [false, true, false];
    rows.push({ kind, numbers: [lo, n, hi], shown });
  }
  const out = { rows };
  memo.set(key, out);
  if (memo.size > 50) memo.delete(memo.keys().next().value as string);
  return out;
}

export function layout(props: NachbarzahlenProps) {
  const p = sane(props);
  const [CW, KW, RH, HH, CG] = [30, 22, 9, 9, 8];
  const mixed = p.kind === "mixed";
  const TW = 3 * CW + (mixed ? KW : 0);
  const across = Math.min(p.columns, p.count);
  const per = Math.ceil(p.count / across);
  const vbW = across * TW + (across - 1) * CG + 1;
  const vbH = HH + per * RH + 1;
  return { CW, KW, RH, HH, CG, TW, mixed, across, per, vbW, vbH };
}

export function heightFor(p: NachbarzahlenProps, w: number): number {
  const l = layout(p);
  return l.vbH * Math.min(w / l.vbW, 1);
}

export function widthFor(p: NachbarzahlenProps): number {
  return Math.min(layout(p).vbW, 180);
}
