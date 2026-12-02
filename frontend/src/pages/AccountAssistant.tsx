import { useEffect, useRef, useState } from "react";
import { api, post, type Refusal } from "../api";
import { EFFORT, KEY, PROVIDER, cached, cost, count, put, tokens, type Choice, type Key, type Sum, type Usage } from "../assistant";
import { attempt, status } from "../fault";
import { signed } from "../saves";

const day = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("de-DE", { day: "numeric", month: "short", timeZone: "UTC" });

// Three numbers side by side: what the chats cost, how many there were, and how much the model read and wrote.
export function Stats({ sum, title }: { sum: Sum; title: string }) {
  return (
    <dl className="stats" aria-label={title}>
      <div>
        <dt>Kosten</dt>
        <dd>{cost(sum.cost)}</dd>
      </div>
      <div>
        <dt>Anfragen</dt>
        <dd>{count(sum.runs)}</dd>
      </div>
      <div>
        <dt>Token</dt>
        <dd>{tokens(sum)}</dd>
      </div>
      <div>
        <dt>Aus dem Cache</dt>
        <dd>{cached(sum)} %</dd>
      </div>
    </dl>
  );
}

// The Konto page's card for an account that has the chat assistant: its key, its model and effort, and what it used.
export default function AccountAssistant() {
  const [key, setKey] = useState<Key | null>(null);
  const [choice, setChoice] = useState<Choice | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [agreed, setAgreed] = useState<boolean>();
  // Under the key's field: why the key was not taken. Gone with the next typing.
  const [fieldNote, setFieldNote] = useState("");
  const field = useRef<HTMLInputElement>(null);
  const busy = useRef(false);

  // The model and effort hang on the key: one of OpenRouter runs other models than one of Anthropic.
  const loadChoice = () => signed(api<Choice>("/assistant/settings")).then(setChoice, () => {});

  useEffect(() => {
    // Quiet when one fails: the card shows what came.
    signed(api<Key>("/assistant/key")).then(setKey, () => {});
    signed(api<Usage>("/assistant/usage")).then(setUsage, () => {});
    signed(api<{ agreed: boolean }>("/assistant/consent")).then((got) => setAgreed(got.agreed), () => {});
    loadChoice();
  }, []);

  function save(e: React.FormEvent) {
    e.preventDefault();
    if (busy.current) return;
    const typed = (field.current?.value ?? "").trim();
    if (!KEY.test(typed)) return setFieldNote("Das ist kein Schlüssel von Anthropic oder OpenRouter: er beginnt mit sk-ant- oder sk-or-.");
    busy.current = true;
    attempt(
      "Der Schlüssel konnte nicht gespeichert werden.",
      async () => {
        try {
          setKey(await signed(put<Key>("/assistant/key", { key: typed })));
          if (field.current) field.current.value = "";
          setFieldNote("");
          await loadChoice();
        } finally {
          busy.current = false;
        }
      },
      // The server's own refusal: the same try would end the same.
      (s, e) => (s === "422" ? "Der Schlüssel wurde nicht angenommen. Kopiere ihn noch einmal ganz." : s === "503" ? (e as Refusal).detail : undefined),
    );
  }

  function remove() {
    attempt("Der Schlüssel konnte nicht entfernt werden.", async () => {
      setKey(await signed(api<Key>("/assistant/key", { method: "DELETE" })));
      await loadChoice();
    });
  }

  function choose(next: { model: string; effort: string }) {
    attempt(
      "Die Auswahl konnte nicht gespeichert werden.",
      async () => setChoice(await signed(put<Choice>("/assistant/settings", next))),
      (s) => {
        // The admin took the model off the list meanwhile: the list as it is now says so.
        if (s === "422") loadChoice();
        return s === "422" ? "Dieses Modell steht nicht mehr zur Wahl." : undefined;
      },
    );
  }

  return (
    <div className="card assistant">
      <label>Assistent</label>
      <p className="hint">Der Assistent ist der Chat im Editor. Er ändert dein Blatt, wenn du es bestätigst, und erklärt dir Blattomat.</p>
      {agreed !== undefined && (
        <>
          <strong>Zustimmung</strong>
          {agreed ? (
            <ul className="rows">
              <li>
                <span className="hint">Du hast zugestimmt, dass deine Nachrichten und das geöffnete Blatt an den Anbieter des KI-Modells gehen.</span>
                <button type="button" className="plain" onClick={() => attempt("Die Zustimmung konnte nicht zurückgezogen werden.", async () => setAgreed((await signed(post<{ agreed: boolean }>("/assistant/consent", { on: false }))).agreed))}>
                  Zustimmung zurückziehen
                </button>
              </li>
            </ul>
          ) : (
            <p className="hint">Du hast noch nicht zugestimmt, dass deine Nachrichten und das geöffnete Blatt an den Anbieter des KI-Modells gehen. Der Assistent fragt dich im Editor danach.</p>
          )}
          <p>
            <a href="/datenschutz#assistent" target="_blank" rel="noopener">
              Was an den Anbieter geht: Datenschutz, Abschnitt 10
            </a>
          </p>
        </>
      )}
      {key && (
        <>
          <strong>Schlüssel</strong>
          {key.own ? (
            <ul className="rows">
              <li>
                <span>
                  Dein Schlüssel von {PROVIDER[key.provider]}
                  <br />
                  <span className="hint">endet auf <code>{key.hint}</code>. Was der Assistent für dich tut, zahlst du selbst bei {PROVIDER[key.provider]}.</span>
                </span>
                <button type="button" className="plain" onClick={remove}>Entfernen</button>
              </li>
            </ul>
          ) : (
            <p className="hint">
              {key.server ? "Du nutzt den Schlüssel von Blattomat. Mit einem eigenen zahlst du selbst und wählst zwischen Anthropic und OpenRouter." : "Der Assistent braucht einen Schlüssel von Anthropic oder OpenRouter. Ohne ihn antwortet er nicht."}
            </p>
          )}
          <form onSubmit={save}>
            <label htmlFor="ai-key">{key.own ? "Anderen Schlüssel eintragen" : "Eigenen Schlüssel eintragen"}</label>
            <input ref={field} id="ai-key" type="password" autoComplete="off" spellCheck={false} placeholder="sk-ant-… oder sk-or-…" aria-describedby="ai-key-note" onChange={() => setFieldNote("")} />
            <p className="hint">Blattomat speichert ihn verschlüsselt und zeigt ihn nie wieder, nur seine letzten vier Zeichen.</p>
            <button type="submit">Schlüssel speichern</button>
            <p id="ai-key-note" className="hint" role="status">{fieldNote}</p>
          </form>
        </>
      )}
      {choice && (
        <>
          <strong>Modell und Aufwand</strong>
          <div className="pair">
            {choice.models.length > 0 && (
              <div>
                <label htmlFor="ai-model">Modell</label>
                <select id="ai-model" value={choice.models.includes(choice.model) ? choice.model : ""} onChange={(e) => choose({ model: e.target.value, effort: choice.effort })}>
                  <option value="">Vorgabe</option>
                  {choice.models.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </div>
            )}
            <div>
              <label htmlFor="ai-effort">Aufwand</label>
              <select id="ai-effort" value={choice.effort} onChange={(e) => choose({ model: choice.model, effort: e.target.value })}>
                <option value="">Vorgabe</option>
                {EFFORT.map(([value, name]) => (
                  <option key={value} value={value}>{name}</option>
                ))}
              </select>
            </div>
          </div>
          <p className="hint">
            {choice.now.model ? <>Gerade antwortet <code>{choice.now.model}</code>. </> : "Für OpenRouter ist noch kein Modell eingestellt. "}
            Mehr Aufwand denkt länger nach und kostet mehr.
          </p>
        </>
      )}
      {usage && (
        <>
          <strong>Verbrauch in diesem Monat</strong>
          <Stats sum={usage.month} title="Verbrauch in diesem Monat" />
          {usage.budget.limit > 0 && !key?.own && (
            <p className="hint">
              Auf dem Schlüssel von Blattomat hast du {cost(usage.budget.spent)} von {cost(usage.budget.limit)} verbraucht.
              {usage.budget.spent >= usage.budget.limit && " Der Assistent antwortet erst im nächsten Monat wieder, oder gleich mit deinem eigenen Schlüssel."}
            </p>
          )}
          {usage.month.unpriced > 0 && <p className="hint">Für {count(usage.month.unpriced)} Anfragen hat der Anbieter keinen Preis genannt: sie fehlen in den Kosten.</p>}
          {usage.days.length > 0 && (
            <details>
              <summary>Die letzten 30 Tage</summary>
              <table className="usage">
                <thead>
                  <tr>
                    <th>Tag</th>
                    <th>Anfragen</th>
                    <th>Token</th>
                    <th>Kosten</th>
                  </tr>
                </thead>
                <tbody>
                  {usage.days.map((one) => (
                    <tr key={one.day}>
                      <td>{day(one.day)}</td>
                      <td>{count(one.runs)}</td>
                      <td>{tokens(one)}</td>
                      <td>{cost(one.cost)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td>Seit Beginn</td>
                    <td>{count(usage.all.runs)}</td>
                    <td>{tokens(usage.all)}</td>
                    <td>{cost(usage.all.cost)}</td>
                  </tr>
                </tfoot>
              </table>
            </details>
          )}
        </>
      )}
    </div>
  );
}
