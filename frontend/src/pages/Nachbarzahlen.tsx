// The format panel's settings for a Nachbarzahlen block: its rows and tables, the Zahlenraum, which neighbours, what
// shows, the crossings, full tens and hundreds, and the new draw.
import type { NachbarzahlenBlock } from "../sheet";
import { draw } from "../bank";
import { Switch } from "../components/Switch";
import { GIVEN, KINDS, made, sane, type NachbarzahlenProps } from "../nachbarzahlen";

function stepper(less: string, more: string, text: string, n: number, lo: number, hi: number, down: () => void, up: () => void) {
  return (
    <div className="seg">
      <button aria-label={less} disabled={n <= lo} onClick={down}>
        −
      </button>
      <output>{text}</output>
      <button aria-label={more} disabled={n >= hi} onClick={up}>
        ＋
      </button>
    </div>
  );
}

export default function Nachbarzahlen({ block, apply }: { block: NachbarzahlenBlock; apply: (props: Partial<NachbarzahlenProps>, key?: string) => void }) {
  const p = sane(block.props);
  const tens = p.kind === "ten" || p.kind === "hundred" || p.kind === "mixed";
  return (
    <>
      <h2>Nachbarzahlen</h2>
      {stepper(
        "Eine Aufgabe weniger",
        "Eine Aufgabe mehr",
        p.count === 1 ? "1 Aufgabe" : `${p.count} Aufgaben`,
        p.count,
        1,
        24,
        () => apply({ count: p.count - 1 }, "count"),
        () => apply({ count: p.count + 1 }, "count"),
      )}
      {stepper(
        "Weniger Tabellen nebeneinander",
        "Mehr Tabellen nebeneinander",
        `${p.columns} nebeneinander`,
        p.columns,
        1,
        3,
        () => apply({ columns: p.columns - 1 }, "columns"),
        () => apply({ columns: p.columns + 1 }, "columns"),
      )}
      <label>
        Zahlenraum
        <select
          aria-label="Zahlenraum"
          value={p.max}
          // Nachbarhunderter need bis 1000: under it they leave for Nachbarzehner in the same step.
          onChange={(e) => {
            const max = Number(e.target.value);
            apply(max < 1000 && p.kind === "hundred" ? { max, kind: "ten" } : { max }, "max");
          }}
        >
          <option value={100}>bis 100</option>
          <option value={1000}>bis 1000</option>
          <option value={10000}>bis 10 000</option>
        </select>
      </label>
      <label>
        Nachbarn
        <select aria-label="Nachbarn" value={p.kind} onChange={(e) => apply({ kind: e.target.value as NachbarzahlenProps["kind"] }, "kind")}>
          {KINDS.map(([kind, word]) => (
            <option key={kind} value={kind} disabled={kind === "hundred" && p.max < 1000}>
              {word}
            </option>
          ))}
        </select>
      </label>
      <label>
        Gegeben
        <select aria-label="Gegeben" value={p.given} onChange={(e) => apply({ given: e.target.value as NachbarzahlenProps["given"] }, "given")}>
          {GIVEN.map(([given, word]) => (
            <option key={given} value={given}>
              {word}
            </option>
          ))}
        </select>
      </label>
      {p.given !== "middle" && p.kind !== "one" && <p className="hint">Ein Nachbar allein verrät die Zahl nur bei Vorgänger und Nachfolger: bei Nachbarzehnern und -hundertern steht die Zahl da.</p>}
      <Switch label="Übergänge" on={!!p.edge} onChange={(edge) => apply({ edge: edge || undefined }, "edge")} />
      {tens && (
        <>
          <Switch label="Volle Zehner und Hunderter" on={!!p.whole} onChange={(whole) => apply({ whole: whole || undefined }, "whole")} />
          {p.whole && <p className="hint">Die Nachbarzehner von 340 sind 330 und 350, die Nachbarhunderter von 700 sind 600 und 800.</p>}
        </>
      )}
      <button className="wide" onClick={() => apply({ seed: draw([{ seed: p.seed, show: (seed) => JSON.stringify(made({ ...p, seed }).rows) }]) }, "seed")}>
        Neu würfeln
      </button>
    </>
  );
}
