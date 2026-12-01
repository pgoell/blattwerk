// What a new block is when the editor's insert buttons make it, and how a block grows when its props change. The
// editor and the MCP server (frontend/mcp) both take blocks from here, so a block Claude adds is the block a teacher
// adds. No React: Node runs this file.
import { DEFAULTS as DREIECK, heightFor as heightForDreieck, sane as saneDreieck } from "./rechendreieck";
import { DEFAULTS as STRAHL, below, sane as saneStrahl } from "./zahlenstrahl";
import { DEFAULTS as BRETT } from "./geobrett";
import { DEFAULTS as DIAGRAMM } from "./diagramm";
import { DEFAULTS as FELD } from "./hunderterfeld";
import { boxOf as karoBox, sane as saneKaro, DEFAULTS as KARO } from "./karofeld";
import { DEFAULTS as UHR, heightFor as heightForUhr, sane as saneUhr } from "./uhr";
import { DEFAULTS as SELBST, heightFor as heightForSelbst, sane as saneSelbst } from "./selbstkontrolle";
import { heightFor as heightForMauer, sane as saneMauer } from "./zahlenmauer";
import { DEFAULTS as HAUS, heightFor as heightForHaus, sane as saneHaus } from "./zahlenhaus";
import { DEFAULTS as KETTE, heightFor as heightForKette, sane as saneKette } from "./zahlenkette";
import { DEFAULTS as PFEIL, heightFor as heightForPfeil, sane as sanePfeil } from "./pfeilbild";
import { DEFAULTS as OPFELD, heightFor as heightForOpfeld, sane as saneOpfeld } from "./operatorfeld";
import { DEFAULTS as RAD, heightFor as heightForRad, sane as saneRad } from "./rechenrad";
import { DEFAULTS as TAB, heightFor as heightForTab, sane as saneTab } from "./rechentabelle";
import { DEFAULTS as MAGIC, heightFor as heightForMagic, sane as saneMagic } from "./magischesquadrat";
import { DEFAULTS as MALQ, heightFor as heightForMalq, sane as saneMalq } from "./malquadrat";
import { DEFAULTS as ZERL, heightFor as heightForZerl, sane as saneZerl } from "./zerlegungsfeld";
import { DEFAULTS as HALB, heightFor as heightForHalb, sane as saneHalb, widthFor as widthForHalb } from "./halbschriftlich";
import { DEFAULTS as ZEHN, heightFor as heightForZehn, sane as saneZehn, widthFor as widthForZehn } from "./zehnerfeld";
import { DEFAULTS as SWB, heightFor as heightForSwb, sane as saneSwb, widthFor as widthForSwb } from "./stellenwertbild";
import { DEFAULTS as ZAHL, heightFor as heightForZahl, sane as saneZahl, widthFor as widthForZahl } from "./zahlzerlegung";
import { DEFAULTS as NACHBAR, heightFor as heightForNachbar, sane as saneNachbar, widthFor as widthForNachbar } from "./nachbarzahlen";
import { DEFAULTS as STAFEL, heightFor as heightForStafel, sane as saneStafel, widthFor as widthForStafel } from "./stellenwerttafel";
import { DEFAULTS as TEXTAUFGABE, heightFor as heightForText, sane as saneText } from "./textaufgabe";
import { DEFAULTS as LOESUNG } from "./loesungsfeld";
import { MARGIN, dir, lowest, tall, type Block, type Box, type Doc, type Kind } from "./sheet";

// A new block's type and settings with its size; `add` in the editor gives it its place.
export type Fresh<B = Block> = B extends Block ? Pick<B, "type" | "props"> & { w: number; h: number } : never;

const round = (n: number) => Math.round(n * 100) / 100;

// The shapes that frame a text: they hold it inside their outline (#128).
// The outlines the format panel offers. The rest of the framed shapes are inserted from "Weitere Formen".
export const FRAMES: Kind[] = ["rect", "rounded", "circle", "triangle", "star", "bubble"];
const HOLDS_TEXT: Kind[] = [...FRAMES, "diamond", "polygon", "thought", "pie", "bars"];
// A new shape's width in mm, where it is not 60. An arc is shorter than a frame; a fraction bar is a strip.
const WIDTHS: Partial<Record<Kind, number>> = { circle: 40, triangle: 40, star: 40, diamond: 40, polygon: 40, pie: 40 };
const HEIGHTS: Partial<Record<Kind, number>> = { arc: 30, bow: 30, bars: 18 };

// What each insert button adds. The maths block (its exercises come from the server) and the picture (from an upload)
// are made where they are added.
export const INSERTS = {
  text: (): Fresh => ({ w: 80, h: 12, type: "text", props: { text: "", size: 14, align: "left" } }),
  formula: (): Fresh => ({ w: 40, h: 18, type: "formula", props: { source: "3/4", size: 18, align: "center" } }),
  heading: (): Fresh => ({ w: 180, h: 14, type: "text", props: { text: "", size: 24, align: "center", bold: true } }),
  symbol: (): Fresh => ({ w: 20, h: 20, type: "symbol", props: { code: "270F" } }),
  table: (): Fresh => ({ w: 180, h: 30, type: "table", props: { cells: Array.from({ length: 3 }, () => ["", "", ""]), cols: [1, 1, 1], size: 14, align: "center", line: "#222222" } }),
  ruling: (): Fresh => ({ w: 180, h: 60, type: "ruling", props: { kind: "l1", color: "#555555" } }),
  name: (): Fresh => ({ w: 180, h: 10, type: "name", props: {} }),
  points: (): Fresh => ({ w: 40, h: 12, type: "points", props: { max: 10 } }),
  suchsel: (seed: number): Fresh => ({ w: 120, h: 140, type: "suchsel", props: { words: [], cols: 10, rows: 10, ways: "down", caps: true, umlauts: true, show: "words", seed } }),
  zahlenmauer: (seed: number): Fresh => ({ w: 180, h: 60, type: "zahlenmauer", props: { base: 3, count: 4, columns: 2, max: 20, op: "+", given: "base", empty: false, seed } }),
  zahlenhaus: (seed: number): Fresh => ({ w: 120, h: 55, type: "zahlenhaus", props: { ...HAUS, seed } }),
  zahlenkette: (seed: number): Fresh => ({ w: 180, h: 39, type: "zahlenkette", props: { ...KETTE, seed } }),
  pfeilbild: (seed: number): Fresh => {
    const props = { ...PFEIL, seed };
    return { w: 180, h: round(heightForPfeil(sanePfeil(props), 180)), type: "pfeilbild", props };
  },
  operatorfeld: (seed: number): Fresh => {
    const props = { ...OPFELD, seed };
    return { w: 180, h: round(heightForOpfeld(saneOpfeld(props), 180)), type: "operatorfeld", props };
  },
  rechenrad: (seed: number): Fresh => {
    const props = { ...RAD, seed };
    return { w: 180, h: round(heightForRad(saneRad(props), 180)), type: "rechenrad", props };
  },
  rechentabelle: (seed: number): Fresh => {
    const props = { ...TAB, seed };
    return { w: 180, h: round(heightForTab(saneTab(props), 180)), type: "rechentabelle", props };
  },
  magischesquadrat: (seed: number): Fresh => {
    const props = { ...MAGIC, seed };
    return { w: 180, h: round(heightForMagic(saneMagic(props), 180)), type: "magischesquadrat", props };
  },
  malquadrat: (seed: number): Fresh => {
    const props = { ...MALQ, seed };
    return { w: 180, h: round(heightForMalq(saneMalq(props), 180)), type: "malquadrat", props };
  },
  zerlegungsfeld: (seed: number): Fresh => {
    const props = { ...ZERL, seed };
    return { w: 180, h: round(heightForZerl(saneZerl(props), 180)), type: "zerlegungsfeld", props };
  },
  halbschriftlich: (seed: number): Fresh => {
    const props = { ...HALB, seed };
    const w = round(widthForHalb(props));
    return { w, h: round(heightForHalb(saneHalb(props), w)), type: "halbschriftlich", props };
  },
  textaufgabe: (seed: number): Fresh => {
    const props = { ...TEXTAUFGABE, seed };
    return { w: 180, h: round(heightForText(saneText(props), 180)), type: "textaufgabe", props };
  },
  zehnerfeld: (seed: number): Fresh => {
    const props = { ...ZEHN, seed };
    const w = round(widthForZehn(props));
    return { w, h: round(heightForZehn(saneZehn(props), w)), type: "zehnerfeld", props };
  },
  stellenwertbild: (seed: number): Fresh => {
    const props = { ...SWB, seed };
    const w = round(widthForSwb(props));
    return { w, h: round(heightForSwb(saneSwb(props), w)), type: "stellenwertbild", props };
  },
  nachbarzahlen: (seed: number): Fresh => {
    const props = { ...NACHBAR, seed };
    const w = round(widthForNachbar(props));
    return { w, h: round(heightForNachbar(saneNachbar(props), w)), type: "nachbarzahlen", props };
  },
  zahlzerlegung: (seed: number): Fresh => {
    const props = { ...ZAHL, seed };
    const w = round(widthForZahl(props));
    return { w, h: round(heightForZahl(saneZahl(props), w)), type: "zahlzerlegung", props };
  },
  stellenwerttafel: (seed: number): Fresh => {
    const props = { ...STAFEL, seed };
    const w = round(widthForStafel(props));
    return { w, h: round(heightForStafel(saneStafel(props), w)), type: "stellenwerttafel", props };
  },
  rechendreieck: (seed: number): Fresh => ({ w: 180, h: 50, type: "rechendreieck", props: { ...DREIECK, seed } }),
  zahlenstrahl: (seed: number): Fresh => ({ w: 180, h: 30, type: "zahlenstrahl", props: { ...STRAHL, seed } }),
  hunderterfeld: (seed: number): Fresh => ({ w: 100, h: 100, type: "hunderterfeld", props: { ...FELD, seed } }),
  geobrett: (seed: number): Fresh => ({ w: 100, h: 100, type: "geobrett", props: { ...BRETT, seed } }),
  karofeld: (seed: number): Fresh => ({ w: 80, h: 64, type: "karofeld", props: { ...KARO, seed } }),
  diagramm: (seed: number): Fresh => ({ w: 150, h: 90, type: "diagramm", props: { ...DIAGRAMM, points: DIAGRAMM.points.map((p) => ({ ...p })), seed } }),
  uhr: (seed: number): Fresh => ({ w: 180, h: 58.5, type: "uhr", props: { ...UHR, seed } }),
  selbstkontrolle: (seed: number): Fresh => ({ w: 180, h: 30, type: "selbstkontrolle", props: { ...SELBST, seed } }),
  loesungsfeld: (): Fresh => ({ w: 40, h: 12, type: "loesungsfeld", props: { kind: LOESUNG.kind, text: LOESUNG.text, blank: LOESUNG.blank, size: LOESUNG.size, even: LOESUNG.even } }),
  // "Strecke": a line with ticks.
  strecke: (): Fresh => ({ w: 50, h: 0, type: "shape", props: { kind: "line", fill: "none", stroke: "#222222", strokeWidth: 0.5, ticks: true } }),
  shape: (kind: Kind): Fresh => {
    const frame = HOLDS_TEXT.includes(kind);
    const fraction = kind === "pie" || kind === "bars";
    return {
      w: WIDTHS[kind] ?? 60,
      h: HEIGHTS[kind] ?? (frame ? 40 : 0),
      type: "shape",
      props: {
        kind,
        fill: fraction ? "#ffd43b" : "none",
        stroke: "#222222",
        strokeWidth: 0.5,
        ...(frame && { inside: true, floor: true }),
        ...(kind === "polygon" && { corners: 6 }),
        ...(fraction && { parts: 4, filled: 1 }),
        ...((kind === "arc" || kind === "bow") && { bulge: 0.65 }),
      },
    };
  },
  // "Lernwörter": writing lines that show the sheet's words to copy, a row for each word that fits and five at least,
  // so a sheet without words yet gets lines to look at.
  learn: (words: number, [, H]: number[], row: number): Fresh => ({
    w: 180,
    h: Math.max(1, Math.min(Math.max(words, 5), Math.floor((H - 2 * MARGIN) / row))) * row,
    type: "ruling",
    props: { kind: "l1", color: "#555555", list: "copy" },
  }),
};

// A new maths block: plus exercises up to 20, asked of the server with `limits`; then its props are the limits, what the
// server made and `look`, 180 mm wide and as high as `mathsHeight` says.
export const MATHS = {
  w: 180,
  limits: (seed: number) => ({ ops: ["+" as const], max: 20, a: [[0, 9], [0, 9]] as [number, number][], b: [[0, 9], [0, 9]] as [number, number][], carry: "either" as const, rest: false, format: "row" as const, count: 12, seed }),
  look: { columns: 3, size: 14 },
};

// The boxes the blocks fill on a page: a turned block counts with the box it fills, turned about its middle.
export const filled = (blocks: Box[]) =>
  blocks.map((b) => {
    const [c, s] = dir(b).map(Math.abs);
    const [w, h] = [b.w * c + b.h * s, b.w * s + b.h * c];
    return { x: b.x + (b.w - w) / 2, y: b.y + (b.h - h) / 2, w, h };
  });

// The z a new block takes on a page: above every block there.
export const topZ = (blocks: Block[]) => Math.max(0, ...blocks.map((b) => b.z)) + 1;

// The blocks that grow so that their drawing keeps the size of the default block's: the height their props need at
// width w, and the props that change it (#588, #598).
const GROWS: Partial<Record<Block["type"], [(props: any, w: number) => number, string[]]>> = {
  rechendreieck: [(p, w) => heightForDreieck(saneDreieck(p), w), ["count", "columns"]],
  zahlenmauer: [(p, w) => heightForMauer(saneMauer(p), w), ["count", "columns", "base"]],
  zahlenhaus: [(p, w) => heightForHaus(saneHaus(p), w), ["count", "columns", "floors"]],
  zahlenkette: [(p, w) => heightForKette(saneKette(p), w), ["count", "columns", "rings"]],
  pfeilbild: [(p, w) => heightForPfeil(sanePfeil(p), w), ["count", "columns", "boxes", "arrows", "given", "ops", "typedOps"]],
  operatorfeld: [(p, w) => heightForOpfeld(saneOpfeld(p), w), ["count", "columns", "centre", "given", "ops"]],
  rechenrad: [(p, w) => heightForRad(saneRad(p), w), ["count", "columns", "rings"]],
  rechentabelle: [(p, w) => heightForTab(saneTab(p), w), ["count", "columns", "rows", "cols"]],
  magischesquadrat: [(p, w) => heightForMagic(saneMagic(p), w), ["count", "columns", "size", "showSum"]],
  malquadrat: [(p, w) => heightForMalq(saneMalq(p), w), ["count", "columns", "size"]],
  zerlegungsfeld: [(p, w) => heightForZerl(saneZerl(p), w), ["count", "columns"]],
  halbschriftlich: [(p, w) => heightForHalb(saneHalb(p), w), ["count", "columns", "head", "digits", "max", "typed"]],
  zehnerfeld: [(p, w) => heightForZehn(saneZehn(p), w), ["count", "columns", "field"]],
  stellenwertbild: [(p, w) => heightForSwb(saneSwb(p), w), ["count", "columns", "max", "task", "table", "bundle"]],
  zahlzerlegung: [(p, w) => heightForZahl(saneZahl(p), w), ["count", "columns", "max", "task"]],
  nachbarzahlen: [(p, w) => heightForNachbar(saneNachbar(p), w), ["count", "columns", "kind"]],
  stellenwerttafel: [(p, w) => heightForStafel(saneStafel(p), w), ["count", "columns", "max", "task"]],
  textaufgabe: [(p, w) => heightForText(saneText(p), w), ["count", "steps", "sketch", "rows"]],
  uhr: [(p, w) => heightForUhr(saneUhr(p), w), ["count", "cols"]],
};
// A maths block grows downward when a change in its panel needs more room, to the page's foot at most (`H`, the page's
// height), in the same undo step; it never shrinks by itself. A Zahlenstrahl grows by what its line rises, so the line
// keeps its place. `doc` is the sheet a Selbstkontrolle counts its tasks in.
export function grown(b: Block, next: Block, doc: Doc, H: number): Partial<Box> {
  const foot = Math.max(b.h, H - MARGIN - b.y);
  if (b.type === "karofeld" && next.type === "karofeld") {
    const was = saneKaro(b.props);
    const now = saneKaro(next.props);
    if (was.cols === now.cols && was.rows === now.rows && was.size === now.size) return {};
    return karoBox(now);
  }
  if (b.type === "zahlenstrahl" && next.type === "zahlenstrahl") {
    const more = below(saneStrahl(next.props), b.w) - below(saneStrahl(b.props), b.w);
    if (more > 0) return tall(b, round(Math.min(b.h + more, foot)));
  }
  // A Selbstkontrolle grows with its form, its links or its word, as its content needs, and needs the sheet to count its tasks.
  if (b.type === "selbstkontrolle" && next.type === "selbstkontrolle" && (["form", "links", "word", "size", "title", "turn", "wrongs", "look"] as const).some((key) => next.props[key] !== b.props[key])) {
    const need = round(Math.min(heightForSelbst(saneSelbst(next.props), doc, b.w), foot));
    if (need > b.h) return tall(b, need);
  }
  const need = growsTo(b, next);
  return need === undefined ? {} : tall(b, need);
}

// The height a GROWS block takes for a change of its props, or undefined where it keeps its own. Every GROWS block may
// pass the foot: capped, its drawing would shrink to fit the room left. A change that needs no more than the props
// before it keeps the height, also on a block that master capped short of its props (#911).
function growsTo(b: Block, next: Block) {
  const grow = GROWS[b.type];
  if (!grow || b.type !== next.type || !grow[1].some((key) => (next.props as any)[key] !== (b.props as any)[key])) return undefined;
  const need = round(grow[0](next.props, b.w));
  return need > b.h && need > round(grow[0](b.props, b.w)) ? need : undefined;
}

// Whether a change of a GROWS block's props would grow it below the paper's edge, `H` mm down: what hangs there is
// not printed, so the panel refuses such a change, as it does for a maths block (#911).
export function pastPaper(b: Block, next: Block, H: number) {
  if (b.type === "karofeld" && next.type === "karofeld") {
    const was = saneKaro(b.props);
    const now = saneKaro(next.props);
    if (was.rows === now.rows && was.size === now.size) return false;
    const low = lowest({ ...b, ...tall(b, karoBox(now).h) });
    return low > H + 0.01 && low > lowest(b) + 0.01;
  }
  const need = growsTo(b, next);
  if (need === undefined) return false;
  const low = lowest({ ...b, ...tall(b, need) });
  return low > H + 0.01 && low > lowest(b) + 0.01;
}
