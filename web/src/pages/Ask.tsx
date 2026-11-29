import { FormEvent, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AskResult, api } from "../api";
import { Spinner } from "../components/ui";

const number = new Intl.NumberFormat("en-US");
const isNumber = (v: unknown) => typeof v === "number";

export function Ask() {
  const [examples, setExamples] = useState<string[]>([]);
  const [available, setAvailable] = useState(true);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<AskResult[]>([]);
  const [shown, setShown] = useState<AskResult | null>(null);
  const [params] = useSearchParams();
  const asked = useRef("");

  useEffect(() => {
    api.askExamples().then((r) => { setExamples(r.examples); setAvailable(r.available); }).catch(() => setAvailable(false));
  }, []);

  // A question from the command menu (/ask?q=...) is asked straight away.
  useEffect(() => {
    const q = params.get("q") ?? "";
    if (q && q !== asked.current) { asked.current = q; submit(q); }
  }, [params]);

  async function submit(text: string, e?: FormEvent) {
    e?.preventDefault();
    if (!text.trim() || busy) return;
    setQuestion(text);
    setBusy(true);
    setError(null);
    try {
      const result = await api.ask(text);
      setShown(result);
      setHistory((h) => [result, ...h.filter((x) => x.question !== result.question)].slice(0, 12));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Ask the ledger</h1>
          <p>Ask in plain English. Gemini writes one read-only query and ClickHouse runs it over every journal line.</p>
        </div>
      </div>

      {!available ? (
        <div className="panel empty">
          <strong>Ask the ledger is not set up</strong>
          <span>It needs a Gemini key and the ClickHouse reader settings in .env. See docs/operations.md.</span>
        </div>
      ) : (
        <form className="panel ask-form" onSubmit={(e) => submit(question, e)}>
          <div className="row">
            <input className="field ask-input" value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={500}
                   placeholder="Which suppliers were paid within 2 days although they are usually paid after a month?" aria-label="Question" />
            <button className="btn primary" type="submit" disabled={busy || question.trim().length < 3}>Ask</button>
          </div>
          {examples.length > 0 && (
            <div className="ask-examples">
              <span className="tertiary">Try</span>
              {examples.map((q) => <button key={q} type="button" className="link-button" onClick={() => submit(q)}>{q}</button>)}
            </div>
          )}
        </form>
      )}

      {busy && <div className="panel panel-body"><Spinner label="Writing the query and running it on ClickHouse" /></div>}
      {error && !busy && <div className="panel panel-body"><strong>No answer.</strong> <span className="secondary">{error}</span></div>}
      {shown && !busy && <Answer result={shown} />}

      {history.length > 1 && (
        <div className="panel">
          <div className="panel-head"><h2>Earlier questions</h2></div>
          <div className="ask-history">
            {history.filter((h) => h !== shown).map((h) => (
              <button key={h.question} type="button" className="link-button" onClick={() => setShown(h)}>{h.question}</button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Answer({ result }: { result: AskResult }) {
  const numeric = result.columns.map((_, i) => result.rows.length > 0 && result.rows.every((r) => r[i] === null || isNumber(r[i])));
  return (
    <div className="panel">
      <div className="panel-head ask-head">
        <h2>{result.question}</h2>
        <span className="spacer" />
        <span className="ask-stats">
          <strong>{result.elapsed_ms} ms</strong> on ClickHouse, <strong>{number.format(result.rows_read)}</strong> rows read,{" "}
          {result.rows.length === 1 ? "1 row" : `${result.rows.length} rows`} returned
        </span>
      </div>
      {result.rows.length === 0 ? (
        <div className="panel-body secondary">The query ran and found nothing. Check the query below, or rephrase the question.</div>
      ) : (
        <div className="ask-table">
          <table className="table">
            <thead><tr>{result.columns.map((c, i) => <th key={c} className={numeric[i] ? "num" : ""}>{c.replace(/_/g, " ")}</th>)}</tr></thead>
            <tbody>
              {result.rows.map((row, r) => (
                <tr key={r}>{row.map((v, i) => <td key={i} className={numeric[i] ? "num" : ""}>{isNumber(v) ? number.format(v as number) : String(v ?? "")}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <details className="ask-sql" open>
        <summary>Query</summary>
        <pre>{result.sql}</pre>
      </details>
    </div>
  );
}
