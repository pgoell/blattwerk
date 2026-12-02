import { useEffect, useState } from "react";
import { api, type Refusal } from "../api";
import { EFFORT, KEY, PROVIDER, THINKING, cost, count, put, tokens, type Defaults, type Everyone, type Key, type Row } from "../assistant";
import { attempt } from "../fault";
import { signed } from "../saves";
import { Stats } from "./AccountAssistant";

const ANTHROPIC = /^claude-[a-z0-9.-]+$/;
const ROUTED = /^[a-z0-9-]+\/[A-Za-z0-9._:-]+$/;

// The admin page's two cards for the chat assistant: what every account starts from, and what each one used.
export default function AdminAssistant() {
  const [defaults, setDefaults] = useState<Defaults | null>(null);
  // The form as typed: saved with its button, not with each key.
  const [form, setForm] = useState({ model: "", router_model: "", effort: "", thinking: "", models: [] as string[], more: "", budget: "0" });
  const [formNote, setFormNote] = useState("");
  const [saved, setSaved] = useState(false);
  const [everyone, setEveryone] = useState<Everyone | null>(null);
  // The account whose row shows the field for a key, what is typed there, and why it was not taken.
  const [keyFor, setKeyFor] = useState<number | null>(null);
  const [typed, setTyped] = useState("");
  const [keyNote, setKeyNote] = useState("");
  // Blattomat's own key, for every account without one, and what is typed into its field.
  const [house, setHouse] = useState<Key | null>(null);
  const [houseTyped, setHouseTyped] = useState("");
  const [houseNote, setHouseNote] = useState("");

  function fill(got: Defaults) {
    setDefaults(got);
    // The known models are boxes to tick. Any other name stands in the field below them, one a line.
    setForm({ ...got, models: got.models.filter((name) => got.known.includes(name)), more: got.models.filter((name) => !got.known.includes(name)).join("\n"), budget: String(got.budget).replace(".", ",") });
  }
  const loadUsage = () => signed(api<Everyone>("/admin/assistant/usage")).then(setEveryone);

  useEffect(() => {
    attempt("Die Einstellungen des Assistenten konnten nicht geladen werden.", () => signed(api<Defaults>("/admin/assistant/settings")).then(fill));
    attempt("Der Verbrauch des Assistenten konnte nicht geladen werden.", loadUsage);
    attempt("Der Schlüssel des Assistenten konnte nicht geladen werden.", () => signed(api<Key>("/admin/assistant/key")).then(setHouse));
  }, []);

  const edit = (change: Partial<typeof form>) => {
    setForm((old) => ({ ...old, ...change }));
    setFormNote("");
    setSaved(false);
  };

  function save(e: React.FormEvent) {
    e.preventDefault();
    const more = form.more.split(/\s+/).filter(Boolean);
    const wrong = more.find((name) => !ANTHROPIC.test(name) && !ROUTED.test(name));
    if (wrong) return setFormNote(`„${wrong}“ ist kein Name eines Modells. Anthropic: claude-…, OpenRouter: anbieter/modell.`);
    if (form.model && !ANTHROPIC.test(form.model)) return setFormNote("Das Modell für Anthropic beginnt mit claude-.");
    if (form.router_model && !ROUTED.test(form.router_model)) return setFormNote("Das Modell für OpenRouter heißt anbieter/modell, z. B. anthropic/claude-sonnet-4.5.");
    const budget = Number(form.budget.trim().replace(",", ".") || "0");
    if (!(budget >= 0 && budget <= 100000)) return setFormNote("Das Guthaben ist eine Zahl in US-Dollar, 0 für keine Grenze.");
    const body = { budget, model: form.model, router_model: form.router_model, effort: form.effort, thinking: form.thinking, models: [...form.models, ...more] };
    attempt(
      "Die Einstellungen des Assistenten konnten nicht gespeichert werden.",
      async () => {
        fill(await signed(put<Defaults>("/admin/assistant/settings", body)));
        setSaved(true);
      },
      (s, err) => (s === "422" ? `Die Einstellungen wurden nicht angenommen: ${(err as Refusal).problems?.join(", ") ?? "ein Name passt nicht."}` : undefined),
    );
  }

  function saveHouse(e: React.FormEvent) {
    e.preventDefault();
    const key = houseTyped.trim();
    if (!KEY.test(key)) return setHouseNote("Das ist kein Schlüssel von Anthropic oder OpenRouter: er beginnt mit sk-ant- oder sk-or-.");
    attempt(
      "Der Schlüssel konnte nicht gespeichert werden.",
      async () => {
        setHouse(await signed(put<Key>("/admin/assistant/key", { key })));
        setHouseTyped("");
        setHouseNote("Gespeichert.");
      },
      (s) => (s === "422" ? "Der Schlüssel wurde nicht angenommen. Kopiere ihn noch einmal ganz." : undefined),
    );
  }

  function removeHouse() {
    if (!confirm("Schlüssel von Blattomat entfernen? Konten ohne eigenen Schlüssel bekommen dann keine Antwort mehr, außer der Server nennt selbst einen.")) return;
    attempt("Der Schlüssel konnte nicht entfernt werden.", async () => {
      setHouse(await signed(api<Key>("/admin/assistant/key", { method: "DELETE" })));
      setHouseNote("");
    });
  }

  function openKey(row: Row) {
    setKeyFor(keyFor === row.id ? null : row.id);
    setTyped("");
    setKeyNote("");
  }

  function saveKey(e: React.FormEvent, row: Row) {
    e.preventDefault();
    const key = typed.trim();
    if (!KEY.test(key)) return setKeyNote("Das ist kein Schlüssel von Anthropic oder OpenRouter: er beginnt mit sk-ant- oder sk-or-.");
    attempt(
      "Der Schlüssel konnte nicht gespeichert werden.",
      async () => {
        await signed(put<Key>(`/admin/users/${row.id}/assistant-key`, { key }));
        setKeyFor(null);
        setTyped("");
        await loadUsage();
      },
      (s, err) => (s === "422" ? "Der Schlüssel wurde nicht angenommen. Kopiere ihn noch einmal ganz." : s === "503" ? (err as Refusal).detail : undefined),
    );
  }

  function removeKey(row: Row) {
    if (!confirm(`Schlüssel von ${row.email} entfernen? Das Konto nutzt dann den Schlüssel von Blattomat.`)) return;
    attempt("Der Schlüssel konnte nicht entfernt werden.", async () => {
      await signed(api(`/admin/users/${row.id}/assistant-key`, { method: "DELETE" }));
      await loadUsage();
    });
  }

  return (
    <>
      {house && (
        <form className="card assistant" onSubmit={saveHouse}>
          <label htmlFor="ai-house">Assistent: Schlüssel</label>
          <p className="hint">Mit diesem Schlüssel antwortet der Assistent jedem Konto, das keinen eigenen hat. Er kommt von Anthropic oder OpenRouter, und was die Konten verbrauchen, zahlst du dort.</p>
          {house.own ? (
            <ul className="rows">
              <li>
                <span>
                  Schlüssel von {PROVIDER[house.provider]}
                  <br />
                  <span className="hint">endet auf <code>{house.hint}</code></span>
                </span>
                <button type="button" className="plain" onClick={removeHouse}>Entfernen</button>
              </li>
            </ul>
          ) : (
            <p className="hint">{house.named ? "Gerade gilt der Schlüssel, den der Server selbst nennt. Einer von hier geht ihm vor." : "Noch ist keiner gesetzt: der Assistent antwortet nur Konten mit eigenem Schlüssel."}</p>
          )}
          <input id="ai-house" type="password" autoComplete="off" spellCheck={false} aria-label={house.own ? "Anderen Schlüssel für Blattomat eintragen" : "Schlüssel für Blattomat eintragen"} placeholder="sk-ant-… oder sk-or-…" value={houseTyped} onChange={(e) => (setHouseTyped(e.target.value), setHouseNote(""))} />
          <p className="hint">Blattomat speichert ihn verschlüsselt und zeigt ihn nie wieder, nur seine letzten vier Zeichen.</p>
          <button type="submit" className="primary">Schlüssel speichern</button>
          <p className="hint" role="status">{houseNote}</p>
        </form>
      )}
      {defaults && (
        <form className="card assistant" onSubmit={save}>
          <label>Assistent: Modell und Aufwand</label>
          <p className="hint">Was für jedes Konto gilt, das nichts anderes wählt. Ein leeres Feld nimmt die Vorgabe des Servers.</p>
          <div className="pair">
            <div>
              <label htmlFor="ai-default">Modell mit einem Schlüssel von Anthropic</label>
              <input id="ai-default" type="text" list="ai-known" spellCheck={false} placeholder={defaults.server} value={form.model} onChange={(e) => edit({ model: e.target.value.trim() })} />
              <datalist id="ai-known">
                {defaults.known.map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
            </div>
            <div>
              <label htmlFor="ai-routed">Modell mit einem Schlüssel von OpenRouter</label>
              <input id="ai-routed" type="text" spellCheck={false} placeholder={defaults.router_server || "anbieter/modell"} value={form.router_model} onChange={(e) => edit({ router_model: e.target.value.trim() })} />
            </div>
            <div>
              <label htmlFor="ai-effort-all">Aufwand</label>
              <select id="ai-effort-all" value={form.effort} onChange={(e) => edit({ effort: e.target.value })}>
                <option value="">Vorgabe des Modells</option>
                {EFFORT.map(([value, name]) => (
                  <option key={value} value={value}>{name}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="ai-thinking">Nachdenken</label>
              <select id="ai-thinking" value={form.thinking} onChange={(e) => edit({ thinking: e.target.value })}>
                <option value="">Vorgabe des Modells</option>
                {THINKING.map(([value, name]) => (
                  <option key={value} value={value}>{name}</option>
                ))}
              </select>
            </div>
          </div>
          <label htmlFor="ai-budget">Guthaben je Konto und Monat, in US-Dollar</label>
          <input id="ai-budget" type="text" inputMode="decimal" value={form.budget} onChange={(e) => edit({ budget: e.target.value })} />
          <p className="hint">Was ein Konto im Monat auf dem Schlüssel von Blattomat verbrauchen darf. 0 ist keine Grenze. Ein eigener Schlüssel zählt nicht mit.</p>
          <strong>Modelle zur Wahl</strong>
          <p className="hint">Was ein Konto auf seiner Konto-Seite wählen darf. Ohne Haken bekommt jedes Konto die Vorgabe.</p>
          <div className="ticks">
            {defaults.known.map((name) => (
              <label key={name}>
                <input type="checkbox" checked={form.models.includes(name)} onChange={(e) => edit({ models: e.target.checked ? [...form.models, name] : form.models.filter((one) => one !== name) })} /> <code>{name}</code>
              </label>
            ))}
          </div>
          <label htmlFor="ai-more">Weitere Modelle, eins je Zeile</label>
          <textarea id="ai-more" spellCheck={false} placeholder={"anthropic/claude-sonnet-4.5\ngoogle/gemini-3-pro"} value={form.more} onChange={(e) => edit({ more: e.target.value })} />
          <button type="submit" className="primary">Speichern</button>
          <p className="hint" role="status">{formNote || (saved ? "Gespeichert." : "")}</p>
        </form>
      )}
      {everyone && (
        <div className="card assistant">
          <label>Assistent: Verbrauch in diesem Monat</label>
          <Stats sum={everyone.month} title="Verbrauch aller Konten in diesem Monat" />
          <p className="hint">
            Seit Beginn: {cost(everyone.all.cost)} in {count(everyone.all.runs)} Anfragen, davon {count(everyone.all.own_key)} mit dem Schlüssel des Kontos.
            {everyone.all.unpriced > 0 && ` Für ${count(everyone.all.unpriced)} Anfragen hat der Anbieter keinen Preis genannt.`}
          </p>
          {everyone.accounts.length === 0 ? (
            <p>Noch kein Konto hat den Assistenten.</p>
          ) : (
            <table className="usage">
              <thead>
                <tr>
                  <th>Konto</th>
                  <th>Anfragen</th>
                  <th>Token</th>
                  <th>Kosten</th>
                  <th>Seit Beginn</th>
                </tr>
              </thead>
              <tbody>
                {everyone.accounts.map((row) => (
                  <tr key={row.id}>
                    <td>
                      {row.email}
                      {!row.assistant && <span className="hint"> (aus)</span>}
                      <br />
                      <span className="hint">{row.own ? <>eigener Schlüssel, endet auf <code>{row.hint}</code></> : "Schlüssel von Blattomat"}</span>
                      <span className="acts">
                        <button type="button" className="plain" aria-expanded={keyFor === row.id} aria-label={`Schlüssel setzen für ${row.email}`} onClick={() => openKey(row)}>Schlüssel setzen</button>
                        {row.own && <button type="button" className="plain" aria-label={`Schlüssel entfernen für ${row.email}`} onClick={() => removeKey(row)}>Entfernen</button>}
                      </span>
                      {keyFor === row.id && (
                        <form onSubmit={(e) => saveKey(e, row)}>
                          <input type="password" autoFocus autoComplete="off" spellCheck={false} aria-label={`Schlüssel für ${row.email}`} placeholder="sk-ant-… oder sk-or-…" value={typed} onChange={(e) => (setTyped(e.target.value), setKeyNote(""))} />
                          <button type="submit">Speichern</button>
                          <p className="hint" role="status">{keyNote}</p>
                        </form>
                      )}
                    </td>
                    <td>{count(row.month.runs)}</td>
                    <td>{tokens(row.month)}</td>
                    <td>{cost(row.month.cost)}</td>
                    <td>{cost(row.all.cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </>
  );
}
