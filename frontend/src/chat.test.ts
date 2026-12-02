// How a proposal of the assistant is laid over the sheet: only what she took, and every other block as it was.
import { describe, expect, it } from "vitest";
import { accepted, laid, open, shownDoc, type Changes, type Proposal } from "./chat";
import type { Block, Doc } from "./sheet";

const text = (id: string, words: string) => ({ id, type: "text", x: 20, y: 20, w: 100, h: 20, z: 1, locked: false, props: { text: words } }) as unknown as Block;
const doc = (...pages: Block[][]): Doc => ({ pages: pages.map((blocks) => ({ blocks })), guides: { x: [], y: [] }, grid: 0 });
const ids = (d: Doc) => d.pages.map((p) => p.blocks.map((b) => b.id));
const words = (d: Doc) => Object.fromEntries(d.pages.flatMap((p) => p.blocks.map((b) => [b.id, (b.props as { text: string }).text])));

const base = doc([text("a", "Hallo"), text("b", "Bleibt"), text("c", "Geht")]);
const draft = doc([text("a", "Minus"), text("b", "Bleibt"), text("n", "Neu")]);
const changes: Changes = { a: "changed", n: "added", c: "removed" };
const proposal: Proposal = { run: 1, version: 1, doc: draft, changes, groups: [] };

describe("laid", () => {
  it("with nothing taken is the sheet", () => expect(laid(base, draft, changes, new Set())).toStrictEqual(base));

  it("with all taken has the draft's blocks", () => {
    const all = laid(base, draft, changes, new Set(["a", "n", "c"]));
    expect(ids(all)).toStrictEqual([["a", "b", "n"]]);
    expect(words(all)).toStrictEqual({ a: "Minus", b: "Bleibt", n: "Neu" });
  });

  it("takes one change and leaves the others", () => {
    expect(words(laid(base, draft, changes, new Set(["a"])))).toStrictEqual({ a: "Minus", b: "Bleibt", c: "Geht" });
    expect(ids(laid(base, draft, changes, new Set(["c"])))).toStrictEqual([["a", "b"]]);
    expect(ids(laid(base, draft, changes, new Set(["n"])))).toStrictEqual([["a", "b", "c", "n"]]);
  });

  it("keeps a block the sheet holds and the draft was not asked about", () => {
    const b = base.pages[0].blocks[1];
    expect(laid(base, draft, changes, new Set(["a", "n", "c"])).pages[0].blocks[1]).toBe(b);
  });

  it("moves a block to another page, and brings a new page along for a block taken on it", () => {
    const moved = doc([text("b", "Bleibt"), text("c", "Geht")], [text("a", "Hallo"), text("n", "Neu")]);
    const to: Changes = { a: "changed", n: "added", sheet: "changed" };
    expect(ids(laid(base, moved, to, new Set(["a"])))).toStrictEqual([["b", "c"], ["a"]]);
    expect(ids(laid(base, moved, to, new Set(["sheet"])))).toStrictEqual([["a", "b", "c"], []]);
    expect(ids(laid(base, moved, to, new Set()))).toStrictEqual([["a", "b", "c"]]);
  });

  it("keeps the blocks of a page the sheet loses", () => {
    const two = doc([text("a", "Hallo")], [text("b", "Bleibt")]);
    const one = doc([text("a", "Hallo")]);
    expect(ids(laid(two, one, { sheet: "changed" }, new Set(["sheet"])))).toStrictEqual([["a", "b"]]);
    expect(ids(laid(two, one, { sheet: "changed", b: "removed" }, new Set(["sheet", "b"])))).toStrictEqual([["a"]]);
  });
});

describe("a proposal on the sheet", () => {
  it("shows every change not refused, and a block to go until that is accepted", () => {
    expect(ids(shownDoc(base, proposal, {}))).toStrictEqual([["a", "b", "c", "n"]]);
    expect(words(shownDoc(base, proposal, { a: false })).a).toBe("Hallo");
    expect(ids(shownDoc(base, proposal, { c: true, n: false }))).toStrictEqual([["a", "b"]]);
  });

  it("counts what is taken and what is open", () => {
    expect(accepted(proposal, { a: true, n: false })).toStrictEqual(["a"]);
    expect(open(proposal, { a: true, n: false })).toStrictEqual(["c"]);
  });
});
