// What the assistant proposes, marked on the page: a thin bar beside each changed block, and her yes or no in the margin.
import { Check, Undo2, X } from "lucide-react";
import type { Page } from "../../sheet";
import { NAMES } from "./palette";
import { useAssistant } from "./useAssistant";

export default function PreviewMarks({ s: session, p }: { s: ReturnType<typeof useAssistant>; p: Page }) {
  const { proposal, votes, decide, k } = session;
  if (!proposal) return null;
  return (
    <>
      {p.blocks.map((b) => {
        const kind = proposal.changes[b.id];
        if (!kind) return null;
        const vote = votes[b.id];
        const name = NAMES[b.type] ?? "Block";
        return (
          <div key={b.id} className={`prop ${kind}${vote === true ? " yes" : vote === false ? " no" : ""}`} data-mark={b.id} style={{ left: b.x * k, top: b.y * k, width: b.w * k, height: b.h * k }}>
            <span className="pill">
              {vote === undefined ? (
                <>
                  <button type="button" className="take" aria-label={`Übernehmen: ${name}`} onClick={() => decide([b.id], true)}>
                    <Check size={13} strokeWidth={2.5} aria-hidden />
                  </button>
                  <button type="button" className="drop" aria-label={`Verwerfen: ${name}`} onClick={() => decide([b.id], false)}>
                    <X size={13} strokeWidth={2.5} aria-hidden />
                  </button>
                </>
              ) : (
                <button type="button" aria-label={`Wieder offen: ${name}`} onClick={() => decide([b.id], undefined)}>
                  <Undo2 size={13} strokeWidth={2.2} aria-hidden />
                </button>
              )}
            </span>
          </div>
        );
      })}
    </>
  );
}
