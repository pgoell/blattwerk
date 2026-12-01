// A table's rows, its pen and the borders that pen draws.
import { useEffect, useState } from "react";
import { Scissors, TextAlignCenter, TextAlignEnd, TextAlignStart, type LucideIcon } from "lucide-react";
import { rectOf, slotsIn, spanAt, widthsOf, type Rect } from "../../cells";
import { PAD_MOST, lookAt, padOf, type CellLook, type Pad } from "../../looks";
import type { Border } from "../../borders";
import type { LineStyle, Pen } from "../../edges";
import { boxed, fontOf, sum, type Align, type Block, type TableBlock } from "../../sheet";
import type { Picked } from "../Field";
import { FormulaInsert } from "./formula";
import { FontSelect, unknownFont } from "./font";
import { Gaps } from "./gaps";
import { Num } from "./num";
import { Letters } from "./letters";
import { Syllables } from "./syllables";
import { TraceControls } from "./trace";
import { syllabled, worded } from "./words";
import type { Doc } from "../../sheet";
import { Switch } from "../../components/Switch";
import { Fold, Pane } from "./pane";

const ALIGNS: [Align, string, LucideIcon][] = [["left", "Links", TextAlignStart], ["center", "Mitte", TextAlignCenter], ["right", "Rechts", TextAlignEnd]];

// The one size that the lines from `from` to `to` share, or undefined where they differ by more than 0.005 mm.
const alike = (sizes: number[], from: number, to: number) => {
  const picked = sizes.slice(from, to + 1);
  return picked.every((s) => Math.abs(s - picked[0]) <= 0.005) ? picked[0] : undefined;
};

// The width and height in mm that the panel shows: the open cell's own, or the picked cells' shared sizes.
function sizeFields(t: TableBlock, cell: number, reach: number | undefined, laid: number[]): { width?: number; height?: number } {
  const [r, c, h, w] = spanAt(t.props, cell);
  const [r0, c0, r1, c1]: Rect = reach === undefined ? [r, c, r + h - 1, c + w - 1] : rectOf(t.props, cell, reach);
  const widths = widthsOf(t.props.cols, t.w);
  const width = reach === undefined ? sum(widths.slice(c0, c1 + 1)) : alike(widths, c0, c1);
  const height = !laid.length ? undefined : reach === undefined ? sum(laid.slice(r0, r1 + 1)) : alike(laid, r0, r1);
  return { width, height };
}

// What the panel's cell format calls: set a look on the picked cells, set font or size for whole tables, pick the
// open cell's row or column.
export type CellLooks = {
  cells: (patch: { [K in keyof NonNullable<CellLook>]: NonNullable<CellLook>[K] | undefined }, key?: string) => void;
  tables: (patch: { font: string } | { size: number }) => void;
  line: (axis: "row" | "col") => void;
};
const FLAGS = [["bold", "Fett"], ["italic", "Kursiv"], ["underline", "Unterstrichen"]] as const;
const SIDES = ["oben", "rechts", "unten", "links"] as const;

// The border buttons of the panel, each with the border it draws.
const BORDERS: [Border, string][] = [
  ["all", "Alle"],
  ["inner", "Innen"],
  ["outer", "Außen"],
  ["top", "Oben"],
  ["bottom", "Unten"],
  ["left", "Links"],
  ["right", "Rechts"],
  ["across", "Innen waagerecht"],
  ["down", "Innen senkrecht"],
];

export function TablePanel({
  sel, style, part, look, mendWord, doc, words, cell, reach, rank, merge, unmerge, laid, sizeCells, evenCells, lines, cutting, border, cellLook, traced, gap, every,
}: {
  sel: Block[];
  style: (type: Block["type"], props: object, key?: string, only?: string[]) => void;
  part?: Picked;
  look: (props: object, key?: string) => void;
  mendWord: (keys: string[], counts: number[] | undefined, id: string) => void;
  doc: Doc;
  words: string[];
  cell?: number;
  reach?: number;
  rank: (b: TableBlock, axis: "row" | "col", i: number, add: boolean, after?: boolean) => void;
  merge: () => void;
  unmerge: () => void;
  laid: number[];
  sizeCells: (axis: "col" | "row", mm: number) => void;
  evenCells: (axis: "col" | "row") => void;
  lines: (patch: { style?: LineStyle; width?: number }, key?: string) => void;
  cutting: (on: boolean) => void;
  border?: (which: Border, pen: Pen) => void;
  cellLook: CellLooks;
  traced: (props: object) => void;
  gap: (on: boolean) => void;
  every: (n: number) => void;
}) {
  const [pen, setPen] = useState<Pen>({ style: "solid", width: 0.25 });
  const tables = sel.filter((b): b is TableBlock => b.type === "table");
  const fixed = sel.some((b) => b.locked);
  const text = sel.map(boxed).find((p) => p);
  // The pen starts at the first table's lines each time a cell opens or shuts, and for each table picked.
  const open = cell !== undefined;
  useEffect(() => {
    if (tables[0]) setPen({ style: tables[0].props.lineStyle ?? "solid", width: tables[0].props.lineWidth ?? 0.25 });
  }, [open, tables[0]?.id]);
  // Where border buttons stand, Linienart and Linienstärke choose the pen that they draw with, also for the whole
  // table: a pen that was the table's own lines left "Außen" with nothing to draw (#1210). Without them (more
  // tables, or a locked one) the two set every line of every table at once.
  const direct = !open && !border;
  const lineShown: Pen = direct && tables[0] ? { style: tables[0].props.lineStyle ?? "solid", width: tables[0].props.lineWidth ?? 0.25 } : pen;
  // The border buttons draw on the open cell's rect (or the cells picked with it), or on the whole table with no cell open.
  // A rect of one cell or of one merged cell has no inner line, and one row or one column has no line across or down.
  const grid = tables[0]?.props;
  let rect: Rect = [0, 0, 0, 0];
  if (grid && cell === undefined) rect = [0, 0, grid.cells.length - 1, grid.cols.length - 1];
  else if (grid && cell !== undefined) {
    if (reach === undefined) {
      const [r, c, h, w] = spanAt(grid, cell);
      rect = [r, c, r + h - 1, c + w - 1];
    } else rect = rectOf(grid, cell, reach);
  }
  const [r0, c0, r1, c1] = rect;
  const first = grid ? spanAt(grid, r0 * grid.cols.length + c0) : undefined;
  const single = !!first && first[0] === r0 && first[1] === c0 && first[2] === r1 - r0 + 1 && first[3] === c1 - c0 + 1;
  const off = (which: Border) => (which === "across" ? single || r0 === r1 : which === "down" ? single || c0 === c1 : which === "inner" && (single || r0 === r1 || c0 === c1));
  if (!tables.length) return null;
  // The cells a format acts on, each with its look: the picked ones, or the open one, or with none open all of them.
  // What the font and size show is the first one's; a flag is on when every one of them has it.
  const formatted = grid ? slotsIn(grid, rect).map((slot) => [Math.floor(slot / grid.cols.length), slot % grid.cols.length] as const) : [];
  const lookOf = ([r, c]: readonly [number, number]) => ({ ...lookAt(grid!, r, c), bold: lookAt(grid!, r, c).bold ?? (!!grid!.head && r === 0) });
  const shown: NonNullable<CellLook> = open && formatted.length ? lookOf(formatted[0]) : {};
  const flagged = (k: (typeof FLAGS)[number][0]) => formatted.length > 0 && formatted.every((at) => !!lookOf(at)[k]);
  const size = shown.size ?? tables[0].props.size;
  // The background and padding show the first of those cells too, also with no cell open: they act on the whole table then.
  const firstLook: NonNullable<CellLook> = formatted.length ? lookAt(grid!, ...formatted[0]) : {};
  const filled = formatted.some(([r, c]) => lookAt(grid!, r, c).fill);
  const padShown = firstLook.pad ?? padOf(firstLook.size ?? tables[0].props.size);
  // One side's padding on every cell the format acts on; the other sides take what the first cell shows.
  const setPad = (side: number, mm: number) => cellLook.cells({ pad: padShown.map((old, i) => (i === side ? Math.min(PAD_MOST, Math.max(0, mm)) : old)) as Pad });
  const putFormula = (text: string) => {
    const t = tables[0];
    if (tables.length !== 1 || cell === undefined) return;
    const cols = t.props.cols.length;
    const cells = t.props.cells.map((row) => [...row]);
    const r = Math.floor(cell / cols);
    const c = cell % cols;
    if (!cells[r]) return;
    cells[r][c] = `${cells[r][c] ?? ""}${text}`;
    style("table", { cells }, "text");
  };
  // The settings that act on the whole table with no cell open, and on the picked cells with one open: the panel
  // shows each under the heading of what it changes.
  const sizeCtl = (
          <div className="seg">
            <button aria-label="Schrift kleiner" onClick={() => (open ? cellLook.cells({ size: Math.max(8, size - 2) }) : cellLook.tables({ size: Math.max(8, size - 2) }))}>−</button>
            <output>{size} pt</output>
            <button aria-label="Schrift größer" onClick={() => (open ? cellLook.cells({ size: size + 2 }) : cellLook.tables({ size: size + 2 }))}>＋</button>
          </div>
  );
  const flagsCtl = tables.length === 1 && (
            <div className="seg">
              {FLAGS.map(([prop, label]) => (
                <button key={prop} className={`${prop}${flagged(prop) ? " on" : ""}`} aria-label={label} aria-pressed={flagged(prop)} onClick={() => cellLook.cells({ [prop]: !flagged(prop) })}>
                  {label[0]}
                </button>
              ))}
            </div>
  );
  const fillCtl = tables.length === 1 && (
            <>
              <label>
                Hintergrund
                <input type="color" value={firstLook.fill ?? "#ffffff"} disabled={fixed} onChange={(e) => cellLook.cells({ fill: e.target.value }, "fill")} />
              </label>
              <button className="wide" aria-disabled={!filled} onClick={() => filled && !fixed && cellLook.cells({ fill: undefined })}>Kein Hintergrund</button>
            </>
  );
  // Folded, with the lines below, so Aussehen fits a 1280 x 800 window: few tables change them.
  const padCtl = (which: string) => tables.length === 1 && (
            <Fold title="Innenabstand" id={`Innenabstand ${which}`}>
              <div role="group" aria-label="Innenabstand">
                {SIDES.map((side, i) => (
                  <Num key={side} label={`Abstand ${side}`} value={padShown[i]} disabled={fixed} onCommit={(n) => setPad(i, n)} />
                ))}
              </div>
            </Fold>
  );
  const penCtl = (
    <>
          <label>
            Linienart
            <select
              aria-label="Linienart"
              value={lineShown.style}
              onChange={(e) => (direct ? lines({ style: e.target.value as LineStyle }) : setPen({ ...pen, style: e.target.value as LineStyle }))}
            >
              <option value="solid">Durchgezogen</option>
              <option value="dashed">Gestrichelt</option>
              <option value="dotted">Gepunktet</option>
              <option value="none">Keine</option>
            </select>
          </label>
          <label>
            Linienstärke
            <input
              type="range"
              min={0.25}
              max={3}
              step={0.25}
              value={lineShown.width}
              onChange={(e) => (direct ? lines({ width: +e.target.value }, "lineWidth") : setPen({ ...pen, width: +e.target.value }))}
            />
          </label>
          <output>{lineShown.width.toFixed(2).replace(".", ",")} mm</output>
    </>
  );
  const bordersCtl = border && (
            <>
            <p className="hint">Linienart und Stärke wählen, dann die Linien, die sie bekommen.</p>
            <div role="group" aria-label="Rahmen" className="borders">
              {BORDERS.map(([which, label]) => (
                <button key={which} aria-disabled={off(which)} onClick={() => !off(which) && (which === "all" && !open ? lines(pen) : border(which, pen))}>
                  {label}
                </button>
              ))}
            </div>
            </>
  );
  return (
    <>
      <Pane tab="Aufgaben">
          {open ? <h2>Ausgewählte Zellen ({formatted.length})</h2> : <h2>Ganze Tabelle</h2>}
          {tables.length === 1 && cell !== undefined && <FormulaInsert onInsert={putFormula} />}
          {/* More or fewer rows and columns, for one table: each has cells of its own. They come and go at the end,
              or beside the cell being edited, as in PowerPoint. The two counts stand side by side. */}
          <div className={cell === undefined ? "ranks" : "ranks cut"}>
          {tables.length === 1 &&
            (["Zeile", "Spalte"] as const).map((name, i) => {
              const axis = i ? "col" : "row";
              const n = [tables[0].props.cells.length, tables[0].props.cols.length];
              if (cell === undefined)
                return (
                  <div key={name} className="seg">
                    <button aria-label={`Eine ${name} weniger`} disabled={fixed} onClick={() => rank(tables[0], axis, n[i] - 1, false)}>−</button>
                    <output>{n[i] === 1 ? `1 ${name}` : `${n[i]} ${name}n`}</output>
                    <button aria-label={`Eine ${name} mehr`} disabled={fixed} onClick={() => rank(tables[0], axis, n[i], true)}>＋</button>
                  </div>
                );
              const [r, c, h, w] = spanAt(tables[0].props, cell);
              const at = i ? c : r;
              const after = i ? c + w : r + h;
              return (
                <div key={name} className="acts">
                  <button onClick={() => rank(tables[0], axis, at, true)}>{name} {i ? "links" : "darüber"}</button>
                  <button onClick={() => rank(tables[0], axis, after, true, true)}>{name} {i ? "rechts" : "darunter"}</button>
                </div>
              );
            })}
          </div>
          {/* The last row or column stays. A disabled button would take the focus from the cell. */}
          {tables.length === 1 && cell !== undefined && (
            <div className="acts">
              <button aria-disabled={tables[0].props.cells.length < 2} onClick={() => rank(tables[0], "row", spanAt(tables[0].props, cell)[0], false)}>Zeile löschen</button>
              <button aria-disabled={tables[0].props.cols.length < 2} onClick={() => rank(tables[0], "col", spanAt(tables[0].props, cell)[1], false)}>Spalte löschen</button>
            </div>
          )}
          {tables.length === 1 && cell !== undefined && (
            <div className="acts">
              <button aria-disabled={reach === undefined} onClick={() => reach !== undefined && merge()}>Zellen verbinden</button>
              <button aria-disabled={!(spanAt(tables[0].props, cell)[2] * spanAt(tables[0].props, cell)[3] > 1)} onClick={() => spanAt(tables[0].props, cell)[2] * spanAt(tables[0].props, cell)[3] > 1 && unmerge()}>Zellen teilen</button>
            </div>
          )}
          {tables.length === 1 && cell !== undefined && (
            <>
              <Num label="Spaltenbreite" value={sizeFields(tables[0], cell, reach, laid).width} disabled={fixed} onCommit={(n) => n > 0 && sizeCells("col", n)} />
              <Num label="Zeilenhöhe" value={sizeFields(tables[0], cell, reach, laid).height} disabled={fixed} onCommit={(n) => n > 0 && sizeCells("row", n)} />
              <div className="acts">
                <button disabled={fixed} onClick={() => evenCells("col")}>Spalten gleichmäßig verteilen</button>
                <button disabled={fixed} onClick={() => evenCells("row")}>Zeilen gleichmäßig verteilen</button>
              </div>
            </>
          )}
          {tables.length === 1 && open && (
            <div className="acts">
              <button onClick={() => cellLook.line("row")}>Ganze Zeile</button>
              <button onClick={() => cellLook.line("col")}>Ganze Spalte</button>
            </div>
          )}
      </Pane>
      <Pane tab="Aussehen">
          <h2>Ganze Tabelle</h2>
          <p className="cap">Schriftart</p>
          <FontSelect label="Schriftart der Tabelle" value={fontOf(tables[0].props.font)} unknown={unknownFont(tables.map((b) => b.props.font))} onChange={(font) => cellLook.tables({ font })} />
          {!open && sizeCtl}
          {!open && flagsCtl}
          {!open && fillCtl}
          <div className="seg">
            {ALIGNS.map(([value, label, Icon]) => (
              <button key={value} className={tables[0].props.align === value ? "on" : ""} aria-label={label} title={label} aria-pressed={tables[0].props.align === value} onClick={() => style("table", { align: value })}>
                <Icon size={14} aria-hidden />
              </button>
            ))}
          </div>
          <label>
            Farbe
            <input type="color" value={tables[0].props.color ?? "#222222"} onChange={(e) => style("table", { color: e.target.value }, "color")} />
          </label>
          <label>
            Linien
            <input type="color" value={tables[0].props.line} onChange={(e) => style("table", { line: e.target.value }, "line")} />
          </label>
          <Switch
            label={
              <>
                <Scissors size={14} aria-hidden />
                Schneidelinien
              </>
            }
            name="Schneidelinien"
            on={!!tables[0].props.cut}
            onChange={cutting}
          />
          <Switch label="Kopfzeile" on={!!tables[0].props.head} onChange={(head) => style("table", { head })} />
          {!open && padCtl("der Tabelle")}
          {!open && (
            <Fold title="Linien und Rahmen" id="Linien und Rahmen der Tabelle">
              {penCtl}
              {bordersCtl}
            </Fold>
          )}
          {open && (
            <>
              <h2>Ausgewählte Zellen ({formatted.length})</h2>
              <p className="cap">Schriftart</p>
              <FontSelect label="Schriftart der Zellen" value={fontOf(shown.font ?? tables[0].props.font)} onChange={(font) => cellLook.cells({ font: fontOf(font) })} />
              {sizeCtl}
              {flagsCtl}
              {fillCtl}
              {padCtl("der Zellen")}
              <Fold title="Linien und Rahmen" id="Linien und Rahmen der Zellen">
                {penCtl}
                {bordersCtl}
              </Fold>
            </>
          )}
      </Pane>
      <Pane tab="Aufgaben">
          {/* With a cell picked the rows, columns and sizes come first, and these fold so the tab fits 1280 x 800. */}
          <Fold title="Nachspuren, Silben und Lücken" bare={cell === undefined && !open}>
          <TraceControls props={tables[0].props} font={tables[0].props.font} onChange={traced} />
          {!text && <Syllables key={sel.find(syllabled)?.id} sel={sel} part={part} look={look} style={style} mendWord={mendWord} doc={doc} words={words} />}
          {!text && <Letters sel={sel} look={look} style={style} />}
          {!text && <Gaps key={`gaps-${sel.find(worded)?.id}`} sel={sel} part={part} cell={cell} look={look} style={style} gap={gap} every={every} />}
          </Fold>
          <p className="hint">Doppelklick auf eine Zelle, um hineinzuschreiben.</p>
      </Pane>
    </>
  );
}
