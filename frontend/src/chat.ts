// The chat assistant in the editor: what the server sends of a run, and how a proposal is laid over the sheet.
import type { Block, Doc, Page } from "./sheet";

// A step of a run: a tool the model called, or what it thought before one.
export type Step = { id: string; tool?: string; think?: string; failed?: boolean; state?: "start" | "done" | "failed" };
export type Group = { name: string; blocks: string[] };
// What changed between the sheet and the model's copy, by block id; "sheet" stands for all that is no block.
export type Changes = Record<string, "added" | "changed" | "removed">;
export type Proposal = { run: number; version: number; doc: Doc; changes: Changes; groups: Group[]; thread?: number };
// One message and what came of it.
export type Turn = { id: number; ask: string; answer: string; steps: Step[]; groups: Group[]; state: string; error?: string; local?: boolean; seconds?: number };
export type Thread = { id: number; title: string; updated: string; runs: number };
export type Meter = { cost: number; runs: number; unpriced: number; model: string; window: number; used: number; parts: Record<string, number> };
export type Event =
  | { type: "run"; run: number; thread: number }
  | { type: "step"; id: string; tool?: string; state: "start" | "done" | "failed" }
  | { type: "think"; id: string; text: string }
  | { type: "answer"; text: string }
  | ({ type: "preview" } & Proposal)
  | { type: "error"; message: string }
  | { type: "done"; state: string };

// What a tool did, as a teacher would say it.
const TOOLS: Record<string, string> = {
  get_sheet: "Blatt gelesen",
  replace_doc: "Blatt neu aufgebaut",
  add_block: "Block hinzugefügt",
  update_block: "Block geändert",
  move_block: "Block verschoben",
  delete_block: "Block gelöscht",
  add_page: "Seite hinzugefügt",
  set_page: "Seite eingestellt",
  set_words: "Lernwörter gesetzt",
  render_preview: "Ergebnis angesehen",
  upload_picture: "Bild geholt",
  send_feedback: "Rückmeldung geschickt",
  read_doc: "Anleitung gelesen",
};
export const stepName = (step: Step) => (step.think !== undefined ? "Überlegt" : (TOOLS[step.tool ?? ""] ?? step.tool ?? "Schritt"));

// One message to the assistant. Gives the refusal's status and words where the server took none, and calls `hear`
// for each event of the run otherwise. `signal` ends the reading: the server then stops the run.
export async function converse(sheet: number, body: { text: string; version: number; thread_id?: number }, hear: (event: Event) => void, signal: AbortSignal): Promise<{ status: number; detail?: string } | undefined> {
  const res = await fetch(`/api/sheets/${sheet}/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  if (!res.ok || !res.body) {
    const told = await res.json().catch(() => undefined);
    return { status: res.status, detail: typeof told?.detail === "string" ? told.detail : undefined };
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    rest += value;
    // An event is a line "data: …" and an empty line after it.
    const lines = rest.split("\n\n");
    rest = lines.pop() ?? "";
    for (const line of lines) if (line.startsWith("data: ")) hear(JSON.parse(line.slice(6)) as Event);
  }
}

const blocksOf = (doc: Doc) => new Map(doc.pages.flatMap((p, n) => p.blocks.map((b) => [b.id, { b, n }] as const)));
const bare = ({ blocks: _blocks, ...rest }: Page) => rest;

// The sheet `base` with the changes of `draft` whose ids are in `take`, and the other blocks as they were. A block
// taken keeps its place among the page's blocks where it had one, and comes last where it is new to the page. What
// is no block (the pages' settings, the words, the grid) comes from the draft only with the id "sheet"; a block
// taken on a page the sheet does not have brings that page along.
export function laid(base: Doc, draft: Doc, changes: Changes, take: Set<string>): Doc {
  const drafted = blocksOf(draft);
  const whole = take.has("sheet") && changes.sheet;
  const { pages: _pages, ...rest } = whole ? draft : base;
  const frames = (whole ? draft : base).pages.map(bare);
  const taken = (id: string) => take.has(id) && changes[id];
  const last = Math.max(frames.length - 1, ...[...drafted].filter(([id]) => taken(id)).map(([, at]) => at.n));
  for (let n = frames.length; n <= last; n++) frames.push(bare(draft.pages[n]));
  const pages = frames.map((frame, n) => {
    const blocks: Block[] = [];
    const here = new Set<string>();
    for (const b of base.pages[n]?.blocks ?? []) {
      const kind = taken(b.id);
      const now = drafted.get(b.id);
      if (!kind) blocks.push(b);
      else if (kind === "changed" && now?.n === n) blocks.push(now.b);
      // Removed, or moved to another page: not here.
      here.add(b.id);
    }
    for (const b of draft.pages[n]?.blocks ?? []) if (taken(b.id) && taken(b.id) !== "removed" && !here.has(b.id)) blocks.push(b);
    return { ...frame, blocks };
  });
  // A page the sheet loses with "sheet" may hold blocks nobody asked to remove: they stay, on the last page left.
  if (whole) {
    const kept = new Set(pages.flatMap((p) => p.blocks.map((b) => b.id)));
    const lost = base.pages.slice(pages.length).flatMap((p) => p.blocks.filter((b) => !kept.has(b.id) && !taken(b.id)));
    if (lost.length) pages[pages.length - 1] = { ...pages[pages.length - 1], blocks: [...pages[pages.length - 1].blocks, ...lost] };
  }
  return { ...rest, pages } as Doc;
}

// The teacher's word on each change: yes, no, or none yet.
export type Votes = Record<string, boolean | undefined>;
// What the sheet shows while a proposal is open: every change not refused, and a block the model removed still in
// its place until that is accepted, so she sees what would go.
export function shownDoc(base: Doc, p: Proposal, votes: Votes): Doc {
  const take = new Set(Object.keys(p.changes).filter((id) => (p.changes[id] === "removed" ? votes[id] === true : votes[id] !== false)));
  return laid(base, p.doc, p.changes, take);
}
export const accepted = (p: Proposal, votes: Votes) => Object.keys(p.changes).filter((id) => votes[id] === true);
export const open = (p: Proposal, votes: Votes) => Object.keys(p.changes).filter((id) => votes[id] === undefined);
