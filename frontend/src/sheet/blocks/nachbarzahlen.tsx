// Draws one Nachbarzahlen block.

import { HEADS, KIND_NAMES, layout, made, sane } from "../../nachbarzahlen";
import { SvgInk } from "../places";
import type { NachbarzahlenBlock } from "../tasks";

// Nachbarzahlen: tables of three columns (left neighbour | number | right neighbour), one row per task. The key writes
// the numbers that do not show. A long head word ("Nachbarhunderter") is pressed into its cell. Its layout is the contract's at the top of nachbarzahlen.ts.
export function Nachbarzahlen({ block, solved }: { block: NachbarzahlenBlock; solved: boolean }) {
  const p = sane(block.props);
  const { rows } = made(p);
  const { CW, KW, RH, HH, CG, TW, mixed, across, per, vbW, vbH } = layout(p);
  const x0 = mixed ? KW : 0;
  const cell = (x: number, y: number, w: number, h: number, fill = "white") => <rect className="cell" x={x} y={y} width={w} height={h} fill={fill} stroke="#222" strokeWidth={0.3} />;
  return (
    <div className={`nachbarzahlen${solved ? " solved" : ""}`}>
      <svg viewBox={`0 0 ${vbW} ${vbH}`} preserveAspectRatio="xMidYMin meet">
        <g transform="translate(0.5 0.5)">
          {Array.from({ length: across }, (_, t) => (
            <g key={t} className="table" data-table={t} transform={`translate(${t * (TW + CG)} 0)`}>
              <g className="head">
                {mixed && cell(0, 0, KW, HH, "#eeeeee")}
                {HEADS[p.kind].map((word, j) => (
                  <g key={j}>
                    {cell(x0 + j * CW, 0, CW, HH, "#eeeeee")}
                    <text className="head" x={x0 + j * CW + CW / 2} y={6} fontSize={j === 1 ? 4.5 : 3.4} fill="#222" textAnchor="middle" {...(word.length > 13 ? { textLength: CW - 2, lengthAdjust: "spacingAndGlyphs" } : {})}>
                      {word}
                    </text>
                  </g>
                ))}
              </g>
              {rows.slice(t * per, (t + 1) * per).map((row, r) => {
                const i = t * per + r;
                const y = HH + r * RH;
                return (
                  <g key={i} className="row" data-task={i}>
                    {mixed && (
                      <>
                        {cell(0, y, KW, RH)}
                        <text className="kind" x={KW / 2} y={y + 6} fontSize={3.6} fill="#222" textAnchor="middle">
                          {KIND_NAMES[row.kind]}
                        </text>
                      </>
                    )}
                    {row.numbers.map((n, j) => (
                      <g key={j}>
                        {cell(x0 + j * CW, y, CW, RH)}
                        {(row.shown[j] || solved) && (
                          <text className={row.shown[j] ? "given" : "answer"} x={x0 + j * CW + CW / 2} y={y + 6.5} fontSize={5.5} fill={row.shown[j] ? "#222" : "#c0392b"} textAnchor="middle">
                            <SvgInk text={String(n)} />
                          </text>
                        )}
                      </g>
                    ))}
                  </g>
                );
              })}
            </g>
          ))}
        </g>
      </svg>
    </div>
  );
}
