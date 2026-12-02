// The chat assistant of one sheet: the messages, the run under way, and the proposal that lies over the sheet.
import { useEffect, useRef, useState } from "react";
import { api, post } from "../../api";
import { accepted, converse, laid, open as openOf, shownDoc, type Event, type Meter, type Proposal, type Thread, type Turn, type Votes } from "../../chat";
import { flush, signed } from "../../saves";
import type { Doc, Sheet } from "../../sheet";
import { useTools } from "./useTools";

// What the field takes after a slash, and what each does.
export const COMMANDS: [string, string][] = [
  ["/neu", "Neuen Chat beginnen"],
  ["/verlauf", "Frühere Chats zu diesem Blatt zeigen"],
  ["/fortsetzen", "Den letzten früheren Chat fortsetzen"],
  ["/leeren", "Diesen Chat löschen und neu beginnen"],
  ["/zurück", "Die letzte Änderung am Blatt zurücknehmen"],
  ["/hilfe", "Diese Befehle zeigen"],
];
const UNSAVED = "Dein Blatt ist noch nicht gespeichert. Versuch es gleich noch einmal.";
const DOWN = "Der Assistent ist gerade nicht erreichbar. Versuch es gleich noch einmal.";

export function useAssistant(session: ReturnType<typeof useTools>) {
  const { file, user, live, asleep, setPreview } = session;
  const may = user.assistant;
  const [chatting, setChatting] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [thread, setThread] = useState<number>();
  const [threads, setThreads] = useState<Thread[]>([]);
  // The drawer's second face: the earlier chats.
  const [listing, setListing] = useState(false);
  const [running, setRunning] = useState(false);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [votes, setVotes] = useState<Votes>({});
  const [meter, setMeter] = useState<Meter | null>(null);
  // Whether she agreed that her sheet and her messages go to the model's provider. Unknown until the server says.
  const [agreed, setAgreed] = useState<boolean>();
  const agree = () => signed(post<{ agreed: boolean }>("/assistant/consent", { on: true })).then((got) => here.current && setAgreed(got.agreed));
  const run = useRef<{ id?: number; stop: AbortController; halt?: boolean } | null>(null);
  const local = useRef(0);
  const here = useRef(true);
  useEffect(() => () => void (here.current = false), []);

  // The sheet rests while the assistant has it: nothing is picked or written in, and no change lands.
  function lock(on: boolean) {
    if (on) {
      session.setEditing("");
      session.setIds([]);
    }
    asleep.current = on;
  }
  // The newest turn, changed.
  const turn = (change: (t: Turn) => Turn) => setTurns((all) => all.map((t, i) => (i === all.length - 1 ? change(t) : t)));
  const say = (ask: string, answer: string) => setTurns((all) => [...all, { id: --local.current, ask, answer, steps: [], groups: [], state: "answered", local: true }]);

  const loadThreads = () =>
    signed(api<{ threads: Thread[]; preview: Proposal | null }>(`/sheets/${file.id}/chats`)).then((got) => {
      if (here.current) setThreads(got.threads);
      return got;
    });
  const loadMeter = (id: number) => void (user.admin && signed(api<Meter>(`/chats/${id}/meter`)).then((got) => here.current && setMeter(got), () => {}));
  async function resume(id: number) {
    const got = await signed(api<{ id: number; runs: Turn[] }>(`/chats/${id}`));
    if (!here.current) return;
    setThread(got.id);
    setTurns(got.runs);
    setListing(false);
    loadMeter(got.id);
  }
  // A proposal that waited through a reload lies over the sheet again, if the sheet is still the one it was made of.
  function lay(p: Proposal) {
    lock(true);
    setVotes({});
    setProposal(p);
    setPreview(shownDoc(live.current.doc, p, {}));
  }
  useEffect(() => {
    if (!may) return;
    signed(api<{ agreed: boolean }>("/assistant/consent")).then((got) => here.current && setAgreed(got.agreed), () => {});
    loadThreads().then(async (got) => {
      const waits = got.preview;
      if (!waits || !here.current) return;
      const now = await signed(api<Sheet>(`/sheets/${file.id}`));
      // Changed since: the proposal no longer fits, and goes.
      if (now.version !== waits.version || !(await flush(file.id))) return void post(`/chat/runs/${waits.run}/close`, { taken: [] }).catch(() => {});
      if (waits.thread) await resume(waits.thread);
      if (!here.current) return;
      setChatting(true);
      lay(waits);
    }, () => {});
  }, []);

  function fresh() {
    setThread(undefined);
    setTurns([]);
    setMeter(null);
    setListing(false);
  }
  async function forget(id: number) {
    await signed(api(`/chats/${id}`, { method: "DELETE" }));
    if (id === thread) fresh();
    await loadThreads();
  }

  function command(text: string) {
    const name = text.split(/\s/)[0].toLowerCase();
    if (name === "/neu") fresh();
    else if (name === "/verlauf") void loadThreads().then(() => setListing(true), () => {});
    else if (name === "/fortsetzen") {
      const last = threads.find((t) => t.id !== thread);
      if (last) void resume(last.id).catch(() => say(text, DOWN));
      else say(text, "Zu diesem Blatt gibt es keinen früheren Chat.");
    } else if (name === "/leeren") void (thread ? forget(thread).catch(() => say(text, DOWN)) : fresh());
    else if (name === "/zurück") {
      if (session.hist.past.length) session.undo();
      say(text, session.hist.past.length ? "Die letzte Änderung ist zurückgenommen. Mit Wiederholen in der Leiste kommt sie wieder." : "Es gibt nichts zurückzunehmen.");
    } else say(text, COMMANDS.map(([word, what]) => `${word}: ${what}`).join("\n"));
  }

  async function send(typed: string) {
    const text = typed.trim();
    if (!text || running || proposal || !agreed) return;
    if (text.startsWith("/")) return command(text);
    const began = Date.now();
    const stop = new AbortController();
    run.current = { stop };
    setListing(false);
    setRunning(true);
    lock(true);
    setTurns((all) => [...all, { id: --local.current, ask: text, answer: "", steps: [], groups: [], state: "running" }]);
    const fail = (error: string) => turn((t) => ({ ...t, state: "failed", error }));
    let waits: Proposal | null = null;
    let at = thread;
    try {
      // The model works on what the server holds: the last change goes there first.
      if (!(await flush(file.id))) return fail(UNSAVED);
      const { version } = await signed(api<Sheet>(`/sheets/${file.id}`));
      const hear = (event: Event) => {
        if (!here.current) return;
        if (event.type === "run") {
          // Stopp pressed before the run had its number: it goes now.
          if (run.current?.halt) void post(`/chat/runs/${event.run}/stop`).catch(() => stop.abort());
          run.current = { id: event.run, stop };
          setThread((at = event.thread));
        } else if (event.type === "step") turn((t) => ({ ...t, steps: event.state === "start" ? [...t.steps, { id: event.id, tool: event.tool, state: "start" }] : t.steps.map((s) => (s.id === event.id ? { ...s, state: event.state, failed: event.state === "failed" } : s)) }));
        else if (event.type === "think") turn((t) => ({ ...t, steps: t.steps.some((s) => s.id === event.id) ? t.steps.map((s) => (s.id === event.id ? { ...s, think: (s.think ?? "") + event.text } : s)) : [...t.steps, { id: event.id, think: event.text }] }));
        else if (event.type === "answer") turn((t) => ({ ...t, answer: event.text }));
        else if (event.type === "preview") waits = event;
        else if (event.type === "error") fail(event.message);
        else if (event.type === "done") turn((t) => ({ ...t, state: t.state === "failed" ? "failed" : event.state, groups: waits?.groups ?? [], seconds: Math.round((Date.now() - began) / 1000) }));
      };
      const refused = await converse(file.id, { text, version, thread_id: thread }, hear, stop.signal);
      if (refused) fail(refused.detail ?? (refused.status === 401 ? "Du bist abgemeldet. Melde dich neu an." : DOWN));
    } catch (e) {
      if ((e as Error).name === "AbortError") turn((t) => ({ ...t, state: "stopped" }));
      else if ((e as Error).message !== "401" && (e as Error).message !== "stale") fail(DOWN);
    } finally {
      run.current = null;
      if (here.current) {
        setRunning(false);
        if (waits) lay(waits);
        else lock(false);
        if (at) loadMeter(at);
        void loadThreads().catch(() => {});
      }
    }
  }
  // Stopp: the server ends the run and says so in its stream, which then ends by itself.
  function stopRun() {
    const now = run.current;
    if (!now) return;
    if (now.id) void post(`/chat/runs/${now.id}/stop`).catch(() => now.stop.abort());
    else now.halt = true;
  }
  // Leaving the sheet in a run ends it. A proposal waits on the server for the next visit.
  useEffect(() => () => run.current?.stop.abort(), []);

  // Yes, no, or open again for some changes. With the last one decided the proposal ends: what she took becomes
  // one change to the sheet, saved as any other and taken back by one undo.
  function decide(ids: string[], vote: boolean | undefined) {
    if (!proposal) return;
    const next = { ...votes };
    for (const id of ids) next[id] = vote;
    if (openOf(proposal, next).length) {
      setVotes(next);
      setPreview(shownDoc(live.current.doc, proposal, next));
      return;
    }
    const taken = accepted(proposal, next);
    const made: Doc = laid(live.current.doc, proposal.doc, proposal.changes, new Set(taken));
    setProposal(null);
    setVotes({});
    setPreview(null);
    lock(false);
    if (taken.length) session.update(() => made);
    turn((t) => ({ ...t, state: taken.length ? "accepted" : "discarded" }));
    void post(`/chat/runs/${proposal.run}/close`, { taken }).catch(() => {});
  }
  const decideAll = (vote: boolean) => proposal && decide(openOf(proposal, votes), vote);

  return Object.assign(session, { may, chatting, setChatting, turns, thread, threads, listing, setListing, running, proposal, votes, meter, agreed, agree, send, stopRun, decide, decideAll, resume, forget, fresh, loadThreads });
}
