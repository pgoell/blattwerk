// The assistant's drawer beside the sheet: the chat, the steps of a run, the proposal, the earlier chats.
import { useEffect, useRef, useState } from "react";
import { ArrowUp, Check, ChevronRight, History, Plus, Sparkles, Square, Trash2, Undo2, X } from "lucide-react";
import { cost } from "../../assistant";
import { attempt } from "../../fault";
import { open as openOf, stepName, type Group, type Proposal, type Turn, type Votes } from "../../chat";
import type { Block, Doc } from "../../sheet";
import { NAMES } from "./palette";
import { COMMANDS, useAssistant } from "./useAssistant";

type Session = ReturnType<typeof useAssistant>;
const IDEAS = ["Mach die Aufgaben etwas schwerer.", "Füg eine Selbstkontrolle hinzu.", "Wie drucke ich die Lösungen?"];
const PARTS: [string, string][] = [["guide", "Anleitung"], ["tools", "Werkzeuge"], ["asks", "Deine Nachrichten"], ["results", "Blatt und Ergebnisse"], ["answers", "Antworten des Modells"]];
const when = (utc: string) => new Date(`${utc.replace(" ", "T")}Z`).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" });

// A changed block as the list names it: its kind, and the start of its words where it has some.
function told(id: string, proposal: Proposal, base: Doc) {
  if (id === "sheet") return { name: "Blatt", more: "Seiten und Einstellungen" };
  const find = (doc: Doc) => doc.pages.flatMap((p) => p.blocks).find((b) => b.id === id);
  const b = (find(proposal.doc) ?? find(base)) as (Block & { props: { text?: string; title?: string } }) | undefined;
  const words = (b?.props.text || b?.props.title || "").replace(/\s+/g, " ").trim();
  const kind = proposal.changes[id] === "added" ? "neu" : proposal.changes[id] === "removed" ? "entfällt" : "geändert";
  return { name: b ? (NAMES[b.type] ?? "Block") : "Block", more: words ? `${kind}: „${words.length > 28 ? `${words.slice(0, 27)}…` : words}“` : kind };
}

function Votes2({ ids, votes, decide, name }: { ids: string[]; votes: Votes; decide: Session["decide"]; name: string }) {
  const all = (vote: boolean | undefined) => ids.every((id) => votes[id] === vote);
  if (all(true) || all(false))
    return (
      <span className={all(true) ? "said yes" : "said no"}>
        {all(true) ? "übernommen" : "verworfen"}
        <button type="button" className="ib" aria-label={`Wieder offen: ${name}`} onClick={() => decide(ids, undefined)}>
          <Undo2 size={13} aria-hidden />
        </button>
      </span>
    );
  return (
    <span className="votes">
      <button type="button" className="take" aria-label={`Übernehmen: ${name}`} onClick={() => decide(ids.filter((id) => votes[id] === undefined), true)}>
        <Check size={14} strokeWidth={2.5} aria-hidden />
      </button>
      <button type="button" className="drop" aria-label={`Verwerfen: ${name}`} onClick={() => decide(ids.filter((id) => votes[id] === undefined), false)}>
        <X size={14} strokeWidth={2.5} aria-hidden />
      </button>
    </span>
  );
}

function ProposalCard({ s: session, proposal }: { s: Session; proposal: Proposal }) {
  const { votes, decide, decideAll } = session;
  const base = session.live.current.doc;
  const [opened, setOpened] = useState<number[]>([]);
  const count = Object.keys(proposal.changes).length;
  const left = openOf(proposal, votes).length;
  const show = (id: string) => document.querySelector(`[data-mark="${id}"], .sheet [data-id="${id}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  const row = (group: Group, n: number) => {
    const one = group.blocks.length === 1 ? told(group.blocks[0], proposal, base) : undefined;
    const wide = opened.includes(n);
    return (
      <li key={n}>
        <div className="group">
          {one ? <i /> : (
            <button type="button" className="ib fold" aria-expanded={wide} aria-label={`${group.name}: Blöcke zeigen`} onClick={() => setOpened(wide ? opened.filter((o) => o !== n) : [...opened, n])}>
              <ChevronRight size={14} aria-hidden />
            </button>
          )}
          <button type="button" className="told" onClick={() => show(group.blocks[0])}>
            <strong>{group.name}</strong>
            <small>{one ? `${one.name}, ${one.more}` : `${group.blocks.length} Blöcke, gehören zusammen`}</small>
          </button>
          <Votes2 ids={group.blocks} votes={votes} decide={decide} name={group.name} />
        </div>
        {!one && wide && (
          <ul>
            {group.blocks.map((id) => {
              const { name, more } = told(id, proposal, base);
              return (
                <li key={id} className="one">
                  <button type="button" className="told" onClick={() => show(id)}>
                    <span>
                      <b>{name}</b> {more}
                    </span>
                  </button>
                  <Votes2 ids={[id]} votes={votes} decide={decide} name={name} />
                </li>
              );
            })}
          </ul>
        )}
      </li>
    );
  };
  return (
    <section className="proposal" aria-label="Vorschlag">
      <h3>
        Vorschlag: {count === 1 ? "1 Änderung" : `${count} Änderungen`}
        {left < count && <small>{left} offen</small>}
      </h3>
      <ul>{proposal.groups.map(row)}</ul>
      <div className="row">
        <button type="button" className="primary" onClick={() => decideAll(true)}>{left < count ? "Rest übernehmen" : "Alle übernehmen"}</button>
        <button type="button" onClick={() => decideAll(false)}>{left < count ? "Rest verwerfen" : "Alle verwerfen"}</button>
      </div>
      <p className="hint">Haken und Kreuz gelten für die Gruppe oder für einen Block, hier und neben dem Block auf dem Blatt. Bis du entschieden hast, ruht das Blatt.</p>
    </section>
  );
}

function Steps({ turn }: { turn: Turn }) {
  const busy = turn.state === "running";
  const last = turn.steps.at(-1);
  if (!busy && !turn.steps.length) return null;
  return (
    <details className="steps">
      <summary>
        <ChevronRight size={14} aria-hidden />
        {busy ? (
          <span role="status">{last ? (last.state === "start" ? `${stepName(last)} …` : "Denkt nach …") : "Liest dein Blatt …"}</span>
        ) : (
          <span>
            {turn.steps.length === 1 ? "1 Schritt" : `${turn.steps.length} Schritte`}
            {turn.seconds !== undefined && `, ${turn.seconds === 1 ? "1 Sekunde" : `${turn.seconds} Sekunden`}`}
          </span>
        )}
      </summary>
      <ol>
        {turn.steps.map((step) => (
          <li key={step.id} className={step.failed ? "failed" : undefined}>
            {stepName(step)}
            {step.failed && " (nicht geklappt, neu versucht)"}
            {step.think && <p>{step.think}</p>}
          </li>
        ))}
      </ol>
    </details>
  );
}

const ENDS: Record<string, string> = { accepted: "Übernommen. Rückgängig in der Leiste nimmt es zurück.", discarded: "Verworfen. Das Blatt ist wie zuvor.", stopped: "Gestoppt. Das Blatt ist wie zuvor." };

export default function ChatDrawer({ s: session }: { s: Session }) {
  const { turns, running, proposal, listing, threads, thread, meter, user } = session;
  const [text, setText] = useState("");
  const [metered, setMetered] = useState(false);
  const talk = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  // The newest words stay in view as they come.
  useEffect(() => void talk.current?.scrollTo({ top: talk.current.scrollHeight }), [turns, proposal, listing]);
  useEffect(() => field.current?.focus(), []);
  const offered = text.startsWith("/") && !text.includes(" ") ? COMMANDS.filter(([word]) => word.startsWith(text.toLowerCase())) : [];
  const go = (what = text) => {
    if (running || proposal) return;
    setText("");
    void session.send(what);
  };
  const share = meter?.window ? Math.min(1, meter.used / meter.window) : 0;
  return (
    <aside className="chat" aria-label="Assistent">
      <header>
        <h2>
          <Sparkles size={15} aria-hidden /> Assistent
        </h2>
        {user.admin && meter && (
          <button type="button" className="gauge" aria-expanded={metered} aria-label={`Kosten und Kontext: ${cost(meter.cost)}, ${Math.round(share * 100)} % gefüllt`} onClick={() => setMetered(!metered)}>
            <span>{cost(meter.cost)}</span>
            <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden>
              <circle cx="9" cy="9" r="7" fill="none" stroke="var(--line)" strokeWidth="2.5" />
              <circle cx="9" cy="9" r="7" fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" strokeDasharray={`${share * 44} 44`} transform="rotate(-90 9 9)" />
            </svg>
          </button>
        )}
        <button type="button" className="ib" aria-label="Neuer Chat" disabled={running || !!proposal} onClick={session.fresh}>
          <Plus size={16} aria-hidden />
        </button>
        <button type="button" className={`ib${listing ? " on" : ""}`} aria-label="Frühere Chats" aria-pressed={listing} disabled={running || !!proposal} onClick={() => (listing ? session.setListing(false) : void session.loadThreads().then(() => session.setListing(true), () => {}))}>
          <History size={16} aria-hidden />
        </button>
        <button type="button" className="ib" aria-label="Assistent schließen" onClick={() => session.setChatting(false)}>
          <X size={16} aria-hidden />
        </button>
      </header>
      {metered && meter && (
        <section className="meter" aria-label="Kosten und Kontext">
          <p>
            <b>{cost(meter.cost)}</b> in {meter.runs === 1 ? "1 Anfrage" : `${meter.runs} Anfragen`} dieses Chats
            {meter.unpriced > 0 && ", ohne die Anfragen ohne Preis"}. <code>{meter.model}</code>
          </p>
          <p>
            Im Kontext: {meter.used.toLocaleString("de-DE")}
            {meter.window ? ` von ${meter.window.toLocaleString("de-DE")}` : ""} Token
          </p>
          <ul>
            {PARTS.map(([key, name]) => (
              <li key={key}>
                <span>{name}</span>
                <i style={{ width: `${meter.used ? (100 * (meter.parts[key] ?? 0)) / meter.used : 0}%` }} />
                <span>{(meter.parts[key] ?? 0).toLocaleString("de-DE")}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="talk" ref={talk}>
        {listing ? (
          <>
            <h3>Frühere Chats zu diesem Blatt</h3>
            {threads.length === 0 && <p className="hint">Noch keiner.</p>}
            <ul className="threads">
              {threads.map((t) => (
                <li key={t.id} className={t.id === thread ? "on" : undefined}>
                  <button type="button" className="told" onClick={() => void session.resume(t.id).catch(() => {})}>
                    <strong>{t.title}</strong>
                    <small>
                      {when(t.updated)}, {t.runs === 1 ? "1 Nachricht" : `${t.runs} Nachrichten`}
                    </small>
                  </button>
                  <button type="button" className="ib" aria-label={`Chat löschen: ${t.title}`} onClick={() => void session.forget(t.id).catch(() => {})}>
                    <Trash2 size={14} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : session.agreed === false ? (
          <div className="hello">
            <h3>Bevor es losgeht</h3>
            <p>Der Assistent schickt, was du ihm schreibst, und dieses Blatt (Titel, Texte, Aufgaben, Lernwörter und Bilder der Seiten) an den Anbieter des KI-Modells in den USA: Anthropic oder, mit einem Schlüssel von dort, OpenRouter.</p>
            <p>Schreib keine Namen oder anderen Angaben von Schülerinnen und Schülern auf das Blatt oder in den Chat.</p>
            <p>Blattomat speichert den Chat bei deinem Blatt, bis du ihn löschst. Deine Zustimmung nimmst du unter Konto zurück.</p>
            <p>
              <a href="/datenschutz#assistent" target="_blank" rel="noopener">Datenschutz, Abschnitt 10</a>
            </p>
            <button type="button" className="primary" onClick={() => attempt("Die Zustimmung konnte nicht gespeichert werden.", session.agree)}>Einverstanden</button>
          </div>
        ) : turns.length === 0 ? (
          <div className="hello">
            <p>Sag, was auf dem Blatt anders sein soll, oder frag, wie etwas in Blattomat geht. Jede Änderung siehst du erst als Vorschlag.</p>
            {IDEAS.map((idea) => (
              <button type="button" key={idea} onClick={() => go(idea)}>{idea}</button>
            ))}
          </div>
        ) : (
          turns.map((turn, i) => (
            <article key={turn.id}>
              <p className="me">{turn.ask}</p>
              <Steps turn={turn} />
              {turn.answer && <p className="it">{turn.answer}</p>}
              {turn.error && <p className="it err" role="alert">{turn.error}</p>}
              {proposal && i === turns.length - 1 ? <ProposalCard s={session} proposal={proposal} /> : ENDS[turn.state] && <p className="outcome">{ENDS[turn.state]}</p>}
            </article>
          ))
        )}
      </div>
      <form
        className="ask"
        onSubmit={(e) => {
          e.preventDefault();
          go();
        }}
      >
        {offered.length > 0 && (
          <ul className="commands" role="listbox" aria-label="Befehle">
            {offered.map(([word, what]) => (
              <li key={word} role="option" aria-selected={false}>
                <button type="button" onClick={() => go(word)}>
                  <code>{word}</code> {what}
                </button>
              </li>
            ))}
          </ul>
        )}
        <div>
          <textarea
            ref={field}
            rows={1}
            aria-label="Nachricht an den Assistenten"
            placeholder={proposal ? "Entscheide erst über den Vorschlag" : turns.length ? "Oder sag, was anders sein soll" : "Frag etwas oder sag, was anders sein soll"}
            maxLength={4000}
            disabled={!!proposal || !session.agreed}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              // The keys are the field's: the sheet's own take none of them.
              e.stopPropagation();
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                go(offered.length === 1 ? offered[0][0] : text);
              }
            }}
          />
          {running ? (
            <button type="button" className="stop" aria-label="Stopp" onClick={session.stopRun}>
              <Square size={12} fill="currentColor" aria-hidden />
            </button>
          ) : (
            <button type="submit" className="primary" aria-label="Senden" disabled={!text.trim() || !!proposal}>
              <ArrowUp size={16} strokeWidth={2.5} aria-hidden />
            </button>
          )}
        </div>
      </form>
    </aside>
  );
}
