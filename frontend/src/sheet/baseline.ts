// Where a browser puts the baseline of a line of text, and what brings the screen's to the print's.

// WebKit keeps the fraction of a line's baseline, Chromium (the print) puts it on a whole pixel: the text of a
// Lineatur then lies up to a pixel lower on the screen than in the print (issue #499). Measured once.
export let keepsFraction: boolean | undefined;
// Each font's whole-pixel ascent and descent by the canvas font string, from a canvas.
export const metrics = new Map<string, [number, number]>();
// A font's descent over its size, measured large so a whole pixel of rounding is a small share of it.
const descentRatio = new Map<string, number>();
export function keepsFractions() {
  if (keepsFraction === undefined) {
    if (typeof document === "undefined") return false;
    // Monospace: the measure does not wait for a font to load.
    const p = document.createElement("p");
    p.style.cssText = "position:absolute;visibility:hidden;margin:0;white-space:pre;font:48.0113px monospace;line-height:75.5906px";
    const strut = document.createElement("span");
    strut.style.cssText = "display:inline-block;width:1px;height:0";
    p.append(strut, "a");
    document.body.append(p);
    const at = strut.getBoundingClientRect().top - p.getBoundingClientRect().top;
    p.remove();
    keepsFraction = at !== Math.floor(at);
  }
  return keepsFraction;
}
// How many whole pixels Chromium borrows from the ascent. On Linux, with geometricPrecision, Blink rounds
// Skia's descent to a whole pixel and, when that rounded it down, takes the pixel back from the ascent
// (AscentDescentWithHacks). WebKit does not. A descent a few thousandths past a whole pixel can still go
// the other way: the canvas ratio is only good to half a pixel at the size it was measured.
function borrowed(family: string, size: number, weight: number, italic: boolean) {
  const key = `${italic}|${weight}|${family}`;
  let ratio = descentRatio.get(key);
  if (ratio === undefined) {
    if (document.fonts.status !== "loaded") return 0;
    const ctx = document.createElement("canvas").getContext("2d")!;
    ctx.font = `${italic ? "italic" : "normal"} ${weight} 6400px "${family}"`;
    const descent = ctx.measureText("n").fontBoundingBoxDescent;
    ratio = descent > 0 ? descent / 6400 : 0;
    descentRatio.set(key, ratio);
  }
  const down = ratio * size;
  // 24 pt lands a binary hair under a half, which would borrow a pixel the print does not (#504).
  const half = Math.round(down * 2) / 2;
  const at = Math.abs(down - half) < 1e-4 ? half : down;
  return Math.floor(at + 0.5) < at ? 1 : 0;
}
// How far in px to lift a line in WebKit so its baseline meets the print: the fraction past the whole pixel,
// and the pixel Chromium borrowed.
export function baselineLift(family: string | undefined, size: number, lineHeight: number, weight = 400, italic = false) {
  const face = `${italic ? "italic" : "normal"} ${weight} ${size}px "${family}"`;
  if (!family || !keepsFractions()) return 0;
  // A panel font puts the status back to loading. A measured face keeps its lift (#504).
  const seen = metrics.has(face);
  if (!seen && (document.fonts.status !== "loaded" || !(document.fonts.check(face) || document.fonts.check(`${size}px "${family}"`)))) return 0;
  if (!seen) {
    const ctx = document.createElement("canvas").getContext("2d")!;
    ctx.font = face;
    const n = ctx.measureText("n");
    metrics.set(face, [n.fontBoundingBoxAscent, n.fontBoundingBoxDescent]);
  }
  const [ascent, descent] = metrics.get(face)!;
  const baseline = lineHeight / 2 + (ascent - descent) / 2;
  // A browser whose canvas does not tell a font's ascent takes nothing off.
  return Number.isFinite(baseline) ? baseline - Math.floor(baseline) + borrowed(family, size, weight, italic) : 0;
}
// How far below a paragraph's top a browser puts its first baseline, in px, by font, size and line height: read
// from a hidden paragraph, since no formula holds (#1247). Chromium seats a line with a whole-pixel ascent and
// descent and rounds the half-leading down, which lays a baseline up to two pixels above half the line plus the
// font's own offset; WebKit keeps the fractions. The paragraph renders as a sheet's text does (`.paper` in
// paper.css), which moves Chromium's rounding, and so does the device's pixel ratio, so that is in the key.
const seats = new Map<string, number>();
// Nothing while the font's file is not in: the paragraph would measure the fallback (#504).
export function seatOf(family: string | undefined, size: number, lineHeight: number): number | undefined {
  if (!family || typeof document === "undefined") return undefined;
  const key = `${family}|${size}|${lineHeight}|${window.devicePixelRatio}`;
  const seen = seats.get(key);
  if (seen !== undefined) return seen;
  // WebKit's `check` says yes to a font still on its way, so the status is asked too.
  if (document.fonts.status !== "loaded" || !document.fonts.check(`${size}px "${family}"`)) return undefined;
  const p = document.createElement("p");
  p.style.cssText = `position:absolute;visibility:hidden;left:0;top:0;margin:0;white-space:pre;font:${size}px "${family}";line-height:${lineHeight}px;text-rendering:geometricPrecision`;
  // A box with no height stands on the baseline.
  const strut = document.createElement("span");
  strut.style.cssText = "display:inline-block;width:1px;height:0";
  p.append(strut, "n");
  document.body.append(p);
  const seat = strut.getBoundingClientRect().top - p.getBoundingClientRect().top;
  p.remove();
  seats.set(key, seat);
  return seat;
}
