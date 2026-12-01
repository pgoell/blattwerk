// What the insert buttons make, checked against literal values taken from the editor on master (not computed by insert.ts).
import { describe, expect, it } from "vitest";
import { INSERTS, MATHS, grown, topZ } from "./insert";
import type { Block, Doc } from "./sheet";

const NO_DOC = {} as Doc;

describe("INSERTS", () => {
  it("text, heading, symbol, table, ruling, name, points", () => {
    expect(INSERTS.text()).toEqual({ w: 80, h: 12, type: "text", props: { text: "", size: 14, align: "left" } });
    expect(INSERTS.formula()).toEqual({ w: 40, h: 18, type: "formula", props: { source: "3/4", size: 18, align: "center" } });
    expect(INSERTS.heading()).toEqual({ w: 180, h: 14, type: "text", props: { text: "", size: 24, align: "center", bold: true } });
    expect(INSERTS.symbol()).toEqual({ w: 20, h: 20, type: "symbol", props: { code: "270F" } });
    expect(INSERTS.table()).toEqual({ w: 180, h: 30, type: "table", props: { cells: [["", "", ""], ["", "", ""], ["", "", ""]], cols: [1, 1, 1], size: 14, align: "center", line: "#222222" } });
    expect(INSERTS.ruling()).toEqual({ w: 180, h: 60, type: "ruling", props: { kind: "l1", color: "#555555" } });
    expect(INSERTS.name()).toEqual({ w: 180, h: 10, type: "name", props: {} });
    expect(INSERTS.points()).toEqual({ w: 40, h: 12, type: "points", props: { max: 10 } });
    expect(INSERTS.loesungsfeld()).toEqual({ w: 40, h: 12, type: "loesungsfeld", props: { kind: "text", text: "", blank: "line", size: 14, even: false } });
  });

  it("the seeded blocks take their seed", () => {
    expect(INSERTS.suchsel(7)).toEqual({ w: 120, h: 140, type: "suchsel", props: { words: [], cols: 10, rows: 10, ways: "down", caps: true, umlauts: true, show: "words", seed: 7 } });
    expect(INSERTS.zahlenmauer(7)).toMatchObject({ w: 180, h: 60, type: "zahlenmauer", props: { base: 3, count: 4, columns: 2, max: 20, op: "+", given: "base", empty: false, seed: 7 } });
    expect(INSERTS.zahlenhaus(7)).toMatchObject({ w: 120, h: 55, type: "zahlenhaus", props: { count: 4, columns: 4, floors: 4, max: 10, given: "side", seed: 7 } });
    expect(INSERTS.zahlenkette(7)).toMatchObject({ w: 180, h: 39, type: "zahlenkette", props: { count: 4, columns: 2, rings: 6, max: 20, op: "+", showStep: false, given: "start", seed: 7 } });
    expect(INSERTS.pfeilbild(7)).toMatchObject({ w: 180, type: "pfeilbild", props: { count: 4, columns: 2, boxes: 4, max: 20, ops: ["+", "-"], arrows: "one", given: "start", drawOps: true, seed: 7 } });
    expect(INSERTS.operatorfeld(7)).toMatchObject({ w: 180, type: "operatorfeld", props: { count: 2, columns: 2, boxes: 4, centre: false, max: 20, ops: ["+", "-"], only: "none", given: "start", drawOps: true, seed: 7 } });
    expect(INSERTS.rechenrad(7)).toMatchObject({ w: 180, type: "rechenrad", props: { count: 2, columns: 2, rings: 2, segments: 8, max: 20, op: "+", task: "outer", seed: 7 } });
    expect(INSERTS.rechentabelle(7)).toMatchObject({ w: 180, type: "rechentabelle", props: { count: 2, columns: 2, rows: 4, cols: 4, op: "+", max: 20, carry: ["either", "either"], tint: "none", seed: 7 } });
    expect(INSERTS.magischesquadrat(7)).toMatchObject({ w: 180, type: "magischesquadrat", props: { count: 2, columns: 2, size: 3, max: 20, given: 4, showSum: false, seed: 7 } });
    expect(INSERTS.malquadrat(7)).toMatchObject({ w: 180, type: "malquadrat", props: { count: 2, columns: 2, size: 3, op: "*", reihen: [2, 3, 4, 5, 6, 7, 8, 9], max: 20, task: "factors", seed: 7 } });
    expect(INSERTS.zerlegungsfeld(7)).toMatchObject({ w: 180, type: "zerlegungsfeld", props: { count: 6, columns: 3, op: "+", max: 20, step: "zehner", big: false, task: "task", seed: 7 } });
    expect(INSERTS.halbschriftlich(7)).toMatchObject({ type: "halbschriftlich", props: { count: 6, columns: 2, op: "+", max: 1000, digits: 3, einer: "any", zehner: "any", seed: 7 } });
    expect(INSERTS.zehnerfeld(7)).toMatchObject({ type: "zehnerfeld", props: { count: 4, columns: 2, field: "zwanzig", op: "+", task: "dots", max: 20, cross: "any", lines: true, colors: "color", manual: false, seed: 7 } });
    expect(INSERTS.stellenwertbild(7)).toMatchObject({ type: "stellenwertbild", props: { count: 4, columns: 2, max: 1000, task: "read", table: true, zero: false, bundle: false, seed: 7 } });
    expect(INSERTS.stellenwerttafel(7)).toMatchObject({ type: "stellenwerttafel", props: { count: 4, columns: 2, max: 1000, task: "read", dots: 9, zero: false, seed: 7 } });
    expect(INSERTS.nachbarzahlen(7)).toMatchObject({ type: "nachbarzahlen", props: { count: 8, columns: 2, max: 1000, kind: "one", given: "middle", seed: 7 } });
    expect(INSERTS.zahlzerlegung(7)).toMatchObject({ type: "zahlzerlegung", props: { count: 6, columns: 2, max: 1000, task: "split", seed: 7 } });
    expect(INSERTS.textaufgabe(7)).toMatchObject({ w: 180, h: 83, type: "textaufgabe", props: { count: 2, themes: ["sach"], ops: ["+"], steps: 1, max: 20, numbers: "whole", carry: "any", frage: true, rechnung: false, antwort: false, sketch: false, rows: "auto", manual: false, zeit: "both", seed: 7 } });
    expect(INSERTS.rechendreieck(7)).toMatchObject({ w: 180, h: 50, type: "rechendreieck", props: { seed: 7 } });
    expect(INSERTS.zahlenstrahl(7)).toMatchObject({ w: 180, h: 30, type: "zahlenstrahl", props: { seed: 7 } });
    expect(INSERTS.hunderterfeld(7)).toMatchObject({ w: 100, h: 100, type: "hunderterfeld", props: { seed: 7 } });
    expect(INSERTS.geobrett(7)).toMatchObject({ w: 100, h: 100, type: "geobrett", props: { cols: 5, rows: 5, bands: [], task: "leer", seed: 7 } });
    expect(INSERTS.karofeld(7)).toMatchObject({ w: 80, h: 64, type: "karofeld", props: { cols: 10, rows: 8, size: 8, look: "karos", seed: 7 } });
    expect(INSERTS.diagramm(7)).toMatchObject({ w: 150, h: 90, type: "diagramm", props: { kind: "saeulen", legend: true, values: "aussen", axes: "beide", grid: "haupt", seed: 7 } });
    expect(INSERTS.uhr(7)).toMatchObject({ w: 180, h: 58.5, type: "uhr", props: { count: 4, cols: 4, seed: 7 } });
    expect(INSERTS.selbstkontrolle(7)).toMatchObject({ w: 180, h: 30, type: "selbstkontrolle", props: { seed: 7 } });
  });

  it("Strecke is a line with ticks, 50 mm wide and no height", () => {
    expect(INSERTS.strecke()).toEqual({ w: 50, h: 0, type: "shape", props: { kind: "line", fill: "none", stroke: "#222222", strokeWidth: 0.5, ticks: true } });
  });

  it("a framed shape is 40 mm high and holds its text; a line is 0 high", () => {
    expect(INSERTS.shape("rect")).toEqual({ w: 60, h: 40, type: "shape", props: { kind: "rect", fill: "none", stroke: "#222222", strokeWidth: 0.5, inside: true, floor: true } });
    expect(INSERTS.shape("line")).toEqual({ w: 60, h: 0, type: "shape", props: { kind: "line", fill: "none", stroke: "#222222", strokeWidth: 0.5 } });
  });

  // Edge: a triangle is 40 mm wide, not 60.
  it("a triangle is 40 mm wide", () => {
    expect(INSERTS.shape("triangle")).toMatchObject({ w: 40, h: 40, props: { kind: "triangle", inside: true } });
  });

  it("the Lernwörter: a row per word, five rows at least, and no more than the page holds", () => {
    // Edge: no words still gives five rows (row 20 mm, page 210 x 297, margin 15).
    expect(INSERTS.learn(0, [210, 297], 20)).toMatchObject({ w: 180, h: 100, type: "ruling", props: { kind: "l1", list: "copy" } });
    expect(INSERTS.learn(7, [210, 297], 20)).toMatchObject({ w: 180, h: 140 });
    expect(INSERTS.learn(40, [210, 297], 20)).toMatchObject({ w: 180, h: 260 });
  });
});

describe("MATHS", () => {
  it("the limits of a new maths block, and its look", () => {
    expect(MATHS.w).toBe(180);
    expect(MATHS.limits(9)).toEqual({ ops: ["+"], max: 20, a: [[0, 9], [0, 9]], b: [[0, 9], [0, 9]], carry: "either", rest: false, format: "row", count: 12, seed: 9 });
    expect(MATHS.look).toEqual({ columns: 3, size: 14 });
  });
});

describe("topZ", () => {
  it("is 1 on an empty page, and one above the highest block", () => {
    expect(topZ([])).toBe(1);
    expect(topZ([{ z: 3 }, { z: 7 }, { z: 5 }] as Block[])).toBe(8);
  });
});

describe("grown", () => {
  const uhr = (count: number) => ({ id: "u", x: 15, y: 20, z: 1, locked: false, ...INSERTS.uhr(1), props: { ...INSERTS.uhr(1).props, count } }) as Block;

  it("a Uhr grows when its count goes from 4 to 8", () => {
    const b = uhr(4);
    const next = { ...b, props: { ...b.props, count: 8 } } as Block;
    const r = grown(b, next, NO_DOC, 297);
    expect(r.h).toBeGreaterThan(58.5);
  });

  it("a Uhr does not shrink when its count goes from 8 to 4", () => {
    const b = uhr(8);
    const next = { ...b, props: { ...b.props, count: 4 } } as Block;
    expect(grown(b, next, NO_DOC, 297)).toEqual({});
  });
});
