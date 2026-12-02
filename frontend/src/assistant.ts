// What the Konto page and the admin page share about the chat assistant: the server's answers and how numbers read.
import { post } from "./api";

// An account's key, as far as anybody may see it: whose provider, and its last four characters. `server` says that
// Blattomat has a key of its own, which pays where the account has none.
export type Key = { own: boolean; provider: "" | "anthropic" | "openrouter"; hint: string; since: string | null; server: boolean; named: boolean };
// A sum of runs. `cost` is in US dollars and leaves out the `unpriced` runs, whose price the provider did not say.
export type Sum = { runs: number; requests: number; input_tokens: number; cache_read_tokens: number; cache_write_tokens: number; output_tokens: number; cost: number; unpriced: number; own_key: number };
// `budget`: what the account may spend a month on Blattomat's key (0 is no limit), and what it has spent there.
export type Usage = { budget: { limit: number; spent: number }; month: Sum; all: Sum; days: (Sum & { day: string })[] };
export type Choice = { model: string; effort: string; models: string[]; now: { provider: string; model: string; effort: string; thinking: string } };
export type Defaults = { model: string; router_model: string; effort: string; thinking: string; models: string[]; budget: number; known: string[]; server: string; router_server: string };
export type Row = { id: number; email: string; assistant: boolean; own: boolean; hint: string; month: Sum; all: Sum };
export type Everyone = { month: Sum; all: Sum; accounts: Row[] };

export const PROVIDER = { "": "", anthropic: "Anthropic", openrouter: "OpenRouter" };
export const EFFORT: [string, string][] = [["low", "Niedrig"], ["medium", "Mittel"], ["high", "Hoch"], ["xhigh", "Sehr hoch"], ["max", "Maximal"]];
export const THINKING: [string, string][] = [["off", "Aus"], ["minimal", "Minimal"], ...EFFORT];

// A key as its provider writes it. The server asks the same.
export const KEY = /^sk-(ant|or)-[A-Za-z0-9_-]{14,}$/;

export const put = <T,>(path: string, body: object) => post<T>(path, body, { method: "PUT" });

const dollars = new Intl.NumberFormat("de-DE", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const whole = new Intl.NumberFormat("de-DE");
const short = new Intl.NumberFormat("de-DE", { notation: "compact", maximumFractionDigits: 1 });
// Under a cent a sum still says that it is not nothing.
export const cost = (usd: number) => (usd > 0 && usd < 0.005 ? "< 0,01 $" : dollars.format(usd));
export const count = (n: number) => whole.format(n);
// Everything the model read and wrote. `input_tokens` counts the cached part too.
export const tokens = (sum: Sum) => short.format(sum.input_tokens + sum.output_tokens);
// The share of what the model read that came from the cache, in percent. A high share is a cheap chat.
export const cached = (sum: Sum) => (sum.input_tokens ? Math.round((100 * sum.cache_read_tokens) / sum.input_tokens) : 0);
