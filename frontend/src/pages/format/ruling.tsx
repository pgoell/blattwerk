// A Lineatur's rows, its width across the page, and the Lernwörter it writes.
import { round } from "../../arrange";
import { MARGIN, RULINGS, RULING_SCALE, bandColorOf, bandOf, boxed, cursive, dir, foldsOf, fontOf, houseOf, houseTintOf, kindOf, listOf, lowest, rowsNeeded, rowsOf, rulingOf, rulingScale, shade, tall, type Block, type Box, type Doc, type ListMode, type Ruling, type RulingBlock } from "../../sheet";
import { filled, room, unshown } from "../../words";
import type { Picked } from "../Field";
import { FontSelect, unknownFont } from "./font";
import { Letters } from "./letters";
import { Syllables } from "./syllables";
import { TraceControls } from "./trace";
import { Tracking } from "./tracking";
import { syllabled } from "./words";
import { Switch } from "../../components/Switch";
import { Pane } from "./pane";
import { WordList, type Listing } from "./wordlist";

export function RulingPanel({
  sel, style, place, words, lineaturen, list, listing, part, look, mendWord, doc, traced, W, H,
}: {
  sel: Block[];
  style: (type: Block["type"], props: object, key?: string, only?: string[]) => void;
  place: (boxes: [string, Partial<Box>][], key?: string) => void;
  words: string[];
  lineaturen: RulingBlock[];
  list: (mode?: ListMode) => void;
  listing: Listing;
  part?: Picked;
  look: (props: object, key?: string) => void;
  mendWord: (keys: string[], counts: number[] | undefined, id: string) => void;
  doc: Doc;
  traced: (props: object) => void;
  W: number;
  H: number;
}) {
  const fixed = sel.some((b) => b.locked);
  const rulings = sel.filter((b): b is RulingBlock => b.type === "ruling");
  if (!rulings.length) return null;
  const text = sel.map(boxed).find((p) => p);
  const tables = sel.filter((b) => b.type === "table");
  const mode = rulings.every((b) => listOf(b)) ? listOf(rulings[0]) : undefined;
  const n = unshown(rulings, words, lineaturen);
  // A ruling keeps its rows when its type changes, and grows to the rows its text needs, up to the foot of the page.
  // A kind change keeps its rows and takes rows away only where the page foot cuts them short; the buttons give the rows themselves.
  const rule = (kind: Ruling, rows?: number) => {
    style("ruling", { kind }, "ruling");
    place(
      rulings.map((b) => {
        const next = { ...b, props: { ...b.props, kind } };
        const { row } = rulingOf(next);
        if (rows !== undefined) return [b.id, tall(b, round(Math.max(1, rows) * row))];
        // Past the foot it keeps the rows that still fit, measured by its lowest corner, so a turned one as it lies.
        let n = Math.max(rowsOf(b), rowsNeeded(next));
        while (n > 1 && lowest({ ...b, ...tall(b, round(n * row)) }) > H - MARGIN + 0.01) n--;
        return [b.id, tall(b, round(Math.max(1, n) * row))];
      }),
      "ruling",
    );
  };
  // The lines and the letters of each Lineatur on lines grow or shrink together, as `rule` does: it keeps its rows, and
  // takes more where its text needs them, up to the foot of the page. Karo keeps its squares.
  const lined = rulings.filter((b) => RULINGS[kindOf(b.props.kind)].at);
  const scale = lined.length ? rulingScale(lined[0]) : 1;
  const sized = (to: number) => {
    const s = Math.round(Math.min(RULING_SCALE.max, Math.max(RULING_SCALE.min, to)) * 10) / 10;
    style("ruling", { scale: s === 1 ? undefined : s }, "scale", lined.map((b) => b.id));
    place(
      lined.map((b) => {
        const next = { ...b, props: { ...b.props, scale: s } };
        const { row } = rulingOf(next);
        let n = Math.max(rowsOf(b), rowsNeeded(next));
        while (n > 1 && lowest({ ...b, ...tall(b, round(n * row)) }) > H - MARGIN + 0.01) n--;
        return [b.id, tall(b, round(Math.max(1, n) * row))];
      }),
      "scale",
    );
  };
  // A ruling fills the room between the margins along the way it lies: both ends go out from its centre until a
  // corner would cross a margin. A slanted one stays as it is when it lies past a margin along its way and has
  // less room there than it is high.
  const wide = (b: RulingBlock): Partial<Box> => {
    const [c, s] = dir(b);
    // The middle of each long edge.
    const mids = [-1, 1].map((side) => [b.x + (b.w - side * b.h * s) / 2, b.y + (b.h + side * b.h * c) / 2]);
    const [back, on] = [-1, 1].map((way) => Math.min(...mids.flatMap(([x, y]) => [room(x, way * c, W), room(y, way * s, H)])));
    // Rounded down, so that no corner crosses.
    const w = Math.floor((back + on) * 100 + 1e-6) / 100;
    // A slanted one that fills the room to a hair stays too: its place is rounded, so a second press would find
    // a little room again, and the more of it the closer the block lies to level or upright. So its place is
    // rounded finer, to keep that hair thin.
    const hair = 0.02 + 0.0001 / Math.min(Math.abs(c), Math.abs(s));
    const slanted = Math.abs(c * s) > 1e-9;
    const fine = (n: number) => (slanted ? Math.round(n * 1e4) / 1e4 : round(n));
    if (!(w > 0 && w < Infinity) || (slanted && (((back < 0 || on < 0) && w < b.h) || [back, on].every((end) => Math.abs(end - b.w / 2) < hair)))) return {};
    // A level block keeps its y as it is.
    return { w, x: fine(b.x + (b.w - w + (on - back) * c) / 2), ...(Math.abs(s) > 1e-9 && { y: fine(b.y + ((on - back) * s) / 2) }) };
  };
  return (
    <>
      <Pane tab="Aussehen">
          <h2>Lineatur</h2>
          <select aria-label="Art der Lineatur" value={kindOf(rulings[0].props.kind)} onChange={(e) => rule(e.target.value as Ruling)}>
            {Object.entries(RULINGS).map(([kind, { name }]) => (
              <option key={kind} value={kind}>
                {name}
              </option>
            ))}
          </select>
          <div className="seg">
            <button aria-label="Eine Zeile weniger" disabled={fixed} onClick={() => rule(rulings[0].props.kind, rowsOf(rulings[0]) - 1)}>−</button>
            <output>{rowsOf(rulings[0]) === 1 ? "1 Zeile" : `${rowsOf(rulings[0])} Zeilen`}</output>
            <button aria-label="Eine Zeile mehr" disabled={fixed} onClick={() => rule(rulings[0].props.kind, rowsOf(rulings[0]) + 1)}>＋</button>
          </div>
          <label>
            Farbe
            <input type="color" value={rulings[0].props.color} onChange={(e) => style("ruling", { color: e.target.value }, "color")} />
          </label>
          {/* The house and the band: only the kinds with zones have them. A press is one undo step, and a drag over the colour is one. */}
          {RULINGS[kindOf(rulings[0].props.kind)].zones && (
            <>
              <Switch label="Häuschen" on={houseOf(rulings[0])} onChange={() => style("ruling", { house: !houseOf(rulings[0]) })} />
              {houseOf(rulings[0]) && (
                <select aria-label="Häuschen einfärben" value={houseTintOf(rulings[0]) ?? "none"} onChange={(e) => style("ruling", { houseTint: e.target.value === "none" ? undefined : e.target.value })}>
                  <option value="none">Nicht eingefärbt</option>
                  <option value="room">Zimmer eingefärbt</option>
                  <option value="all">Dach, Zimmer und Keller eingefärbt</option>
                </select>
              )}
              <Switch label="Mittelband einfärben" on={bandOf(rulings[0])} onChange={() => style("ruling", { band: !bandOf(rulings[0]) })} />
              {bandOf(rulings[0]) && (
                <label>
                  Farbe des Mittelbands
                  <input type="color" value={bandColorOf(rulings[0]) ?? shade(rulings[0].props.color)} onChange={(e) => style("ruling", { bandColor: e.target.value }, "bandColor")} />
                </label>
              )}
            </>
          )}
          <div className="row">
            <button disabled={fixed} onClick={() => place(rulings.map((b) => [b.id, wide(b)]))}>Seitenbreite</button>
            <button disabled={fixed} onClick={() => place(rulings.map((b) => [b.id, filled(b, W, H)]))}>Bis Seitenende</button>
          </div>
      </Pane>
      <Pane tab="Aufgaben">
          {/* A Lineatur shows its own text or the sheet's Lernwörter. The switch is on only when every picked Lineatur
              shows them; then the list stands here, and under it what the children do with the words. Picked beside
              a text or a shape, which has the same switch, each says whose it is. */}
          <Switch label={text ? "Lernwörter des Blatts in der Lineatur" : "Lernwörter des Blatts"} on={!!mode} onChange={() => list(mode ? undefined : "copy")} />
          {mode && (
            <>
              <WordList doc={doc} listing={listing} short={n} />
              <label className="over">
                Die Kinder sollen
                <select aria-label="Die Kinder sollen" value={mode} onChange={(e) => list(e.target.value as ListMode)}>
                  <option value="copy">abschreiben</option>
                  <option value="trace">nachspuren</option>
                  <option value="row">ganze Zeile nachspuren</option>
                  <option value="fold">Knickblatt</option>
                </select>
              </label>
            </>
          )}
          {mode === "fold" && (
            <div className="seg">
              {[2, 3].map((n) => (
                <button key={n} className={foldsOf(rulings[0]) === n ? "on" : ""} aria-label={`${n} Spalten zum Schreiben`} aria-pressed={foldsOf(rulings[0]) === n} onClick={() => style("ruling", { folds: n }, "folds")}>
                  {n}
                </button>
              ))}
            </div>
          )}
          {!mode && n > 0 && (
            <p className="hint" role="status">
              {n === 1 ? "1 Wort passt nicht in die Zeilen." : `${n} Wörter passen nicht in die Zeilen.`}
            </p>
          )}
          {!mode && <p className="hint">Lineatur anklicken und lostippen, um auf die Zeilen zu schreiben.</p>}
      </Pane>
      <Pane tab="Aussehen">
          {RULINGS[kindOf(rulings[0].props.kind)].at && (
            <>
              <FontSelect label="Schriftart auf den Zeilen" value={fontOf(rulings[0].props.font)} unknown={unknownFont(rulings.map((b) => b.props.font))} onChange={(font) => style("ruling", { font })} />
              <div className="seg">
                <button aria-label="Schrift und Zeilen kleiner" disabled={fixed || scale <= RULING_SCALE.min} onClick={() => sized(scale - RULING_SCALE.step)}>−</button>
                <output>Größe {Math.round(scale * 100)} %</output>
                <button aria-label="Schrift und Zeilen größer" disabled={fixed || scale >= RULING_SCALE.max} onClick={() => sized(scale + RULING_SCALE.step)}>＋</button>
              </div>
              <Tracking value={rulings[0].props.tracking} warn={rulings.some((b) => RULINGS[kindOf(b.props.kind)].at && cursive(b.props.font))} onChange={(n) => style("ruling", { tracking: n }, "tracking", rulings.filter((b) => RULINGS[kindOf(b.props.kind)].at).map((b) => b.id))} />
            </>
          )}
      </Pane>
      <Pane tab="Aufgaben">
          {!mode && (
            <TraceControls props={rulings[0].props} font={RULINGS[kindOf(rulings[0].props.kind)].at ? fontOf(rulings[0].props.font) : "andika"} onChange={traced} />
          )}
          {!text && !tables.length && <Syllables key={sel.find(syllabled)?.id} sel={sel} part={part} look={look} style={style} mendWord={mendWord} doc={doc} words={words} />}
          {!text && !tables.length && <Letters sel={sel} look={look} style={style} />}
      </Pane>
    </>
  );
}
