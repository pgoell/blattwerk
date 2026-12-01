// The Nachbarzahlen generator (#1079): every row's neighbours follow the rule the block states, the settings shape the
// rows, and the same seed gives the same rows.
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { DEFAULTS, heightFor, layout, made, neighbours, sane, widthFor, type NachbarzahlenProps } from "./nachbarzahlen";

const P = (over: Partial<NachbarzahlenProps> = {}): NachbarzahlenProps => ({ ...DEFAULTS, seed: 1, ...over });
const SETTINGS = fc.record({
  count: fc.integer({ min: 1, max: 24 }),
  max: fc.constantFrom(100, 1000, 10000),
  kind: fc.constantFrom("one", "ten", "hundred", "mixed"),
  given: fc.constantFrom("middle", "side", "mixed"),
  edge: fc.boolean(),
  whole: fc.boolean(),
  seed: fc.integer({ min: 0, max: 1_000_000 }),
});

describe("the neighbours of a number", () => {
  it("are n − 1 and n + 1 for Vorgänger and Nachfolger", () => {
    expect(neighbours("one", 400)).toEqual([399, 401]);
  });

  it("are the tens or hundreds round it", () => {
    expect(neighbours("ten", 336)).toEqual([330, 340]);
    expect(neighbours("ten", 399)).toEqual([390, 400]);
    expect(neighbours("hundred", 336)).toEqual([300, 400]);
  });

  it("of a full ten or hundred are the ones below and above it", () => {
    expect(neighbours("ten", 340)).toEqual([330, 350]);
    expect(neighbours("hundred", 700)).toEqual([600, 800]);
  });
});

describe("the rows of a block", () => {
  it("keep the rule, stay in the Zahlenraum and show what the settings say", () => {
    fc.assert(
      fc.property(SETTINGS, (s) => {
        const p = sane(P(s as Partial<NachbarzahlenProps>));
        const { rows } = made(p);
        expect(rows).toHaveLength(p.count);
        for (const row of rows) {
          const [lo, n, hi] = row.numbers;
          expect([lo, hi]).toEqual(neighbours(row.kind, n));
          expect(lo).toBeGreaterThanOrEqual(0);
          expect(hi).toBeLessThanOrEqual(p.max);
          if (p.kind !== "mixed") expect(row.kind).toBe(p.kind);
          if (p.max < 1000) expect(row.kind).not.toBe("hundred");
          const unit = { one: 1, ten: 10, hundred: 100 }[row.kind];
          if (!p.whole && unit > 1) expect(n % unit).not.toBe(0);
          expect(row.shown.filter(Boolean)).toHaveLength(1);
          if (p.given === "middle" || row.kind !== "one") expect(row.shown).toEqual([false, true, false]);
          if (p.given === "side" && row.kind === "one") expect(row.shown[1]).toBe(false);
        }
      }),
      { numRuns: 300 },
    );
  });

  it("put a crossing in every second row with Übergänge", () => {
    for (const [kind, crosses] of [
      ["one", (n: number) => n % 10 === 0 || n % 10 === 9],
      ["ten", (n: number) => n % 100 >= 90 || n % 100 < 10],
      ["hundred", (n: number) => n % 1000 >= 900 || n % 1000 < 100],
    ] as const)
      for (let seed = 0; seed < 30; seed++) {
        const { rows } = made(P({ kind, edge: true, count: 12, seed }));
        rows.forEach((row, i) => i % 2 === 0 && expect(crosses(row.numbers[1])).toBe(true));
      }
  });

  it("give full tens with Volle Zehner und Hunderter, and none without", () => {
    const full = (whole: boolean) => Array.from({ length: 40 }, (_, seed) => made(P({ kind: "ten", max: 100, count: 24, whole, seed })).rows.filter((r) => r.numbers[1] % 10 === 0).length);
    expect(full(true).some((n) => n > 0)).toBe(true);
    expect(full(false).every((n) => n === 0)).toBe(true);
  });

  it("repeat no number while the Zahlenraum has room", () => {
    for (let seed = 0; seed < 20; seed++) {
      const ns = made(P({ count: 24, seed })).rows.map((r) => r.numbers[1]);
      expect(new Set(ns).size).toBe(24);
    }
  });

  it("are the same for the same seed and change with it", () => {
    expect(made(P({ seed: 5 }))).toStrictEqual(made({ ...P({ seed: 5 }) }));
    expect(made(P({ seed: 5 })).rows).not.toEqual(made(P({ seed: 6 })).rows);
  });
});

describe("sane", () => {
  it("gives the defaults for values it does not know", () => {
    expect(sane({ count: 99, columns: 0, max: 7, kind: "x", given: "y", seed: Number.NaN } as never)).toEqual({ ...DEFAULTS, seed: 0 });
  });

  it("turns Nachbarhunderter bis 100 into Nachbarzehner", () => {
    expect(sane(P({ kind: "hundred", max: 100 })).kind).toBe("ten");
  });
});

describe("the layout", () => {
  it("shares the rows out among the tables and fits a new block to the page", () => {
    const l = layout(P());
    expect([l.across, l.per, l.TW]).toEqual([2, 4, 90]);
    expect(widthFor(P())).toBeLessThanOrEqual(180);
    expect(layout(P({ kind: "mixed" })).TW).toBe(112);
    expect(heightFor(P(), 90)).toBeCloseTo((l.vbH * 90) / l.vbW);
  });
});
