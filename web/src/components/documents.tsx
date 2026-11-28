import { ExternalLink, X } from "lucide-react";
import { createContext, ReactNode, useContext, useEffect, useState } from "react";
import { api, DocumentMeta, sentence } from "../api";
import { Drawer, Skeleton } from "./ui";

const OpenDocument = createContext<(id: string) => void>(() => undefined);
export const useOpenDocument = () => useContext(OpenDocument);

function parseCsvLine(line: string) {
  const cells: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"' && quoted && line[i + 1] === '"') { cell += '"'; i++; }
    else if (ch === '"') quoted = !quoted;
    else if (ch === "," && !quoted) { cells.push(cell); cell = ""; }
    else cell += ch;
  }
  return [...cells, cell];
}

function DocumentBody({ meta }: { meta: DocumentMeta }) {
  const [csv, setCsv] = useState<string[][] | null>(null);
  const src = `/api/documents/${meta.document_id}`;
  useEffect(() => {
    if (meta.format === "csv") fetch(src).then((r) => r.text()).then((t) => setCsv(t.trim().split("\n").map(parseCsvLine)));
  }, [meta.document_id]);

  if (meta.format === "jpg" || meta.format === "png") return <img src={src} alt={`${sentence(meta.type)} ${meta.ref}`} />;
  if (meta.format === "csv") {
    return csv ? (
      <table><tbody>{csv.map((row, i) => <tr key={i}>{row.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table>
    ) : <div style={{ padding: 20 }}><Skeleton /></div>;
  }
  return <iframe src={src} title={meta.filename} />;
}

export function DocumentProvider({ children }: { children: ReactNode }) {
  const [id, setId] = useState<string | null>(null);
  const [meta, setMeta] = useState<DocumentMeta | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMeta(null);
    setError(null);
    if (id) api.documentMeta(id).then(setMeta).catch((e) => setError(e.message));
  }, [id]);

  return (
    <OpenDocument.Provider value={setId}>
      {children}
      {id ? (
        <Drawer
          label="Source document"
          onClose={() => setId(null)}
          head={
            <>
              <div style={{ minWidth: 0 }}>
                <h2>{meta ? sentence(meta.type) : "Opening document"}</h2>
                <div className="id">{meta ? `${meta.filename}` : id}</div>
              </div>
              <span className="spacer" />
              <a className="btn small ghost" href={`/api/documents/${id}`} target="_blank" rel="noreferrer"><ExternalLink size={15} /> Open original</a>
              <button className="btn small ghost" onClick={() => setId(null)} aria-label="Close document"><X size={16} /></button>
            </>
          }
        >
          {error ? <div className="empty" style={{ color: "#1f2328" }}>This document could not be opened. {error}</div> : null}
          {meta ? <DocumentBody meta={meta} /> : !error ? <div style={{ padding: 20 }}><Skeleton /></div> : null}
        </Drawer>
      ) : null}
    </OpenDocument.Provider>
  );
}

// Readable names for document IDs, e.g. "Goods receipt 12132", fetched once per ID.
const labelCache: Record<string, Promise<string>> = {};

export function useDocumentLabels(ids: string[]) {
  const [labels, setLabels] = useState<Record<string, string>>({});
  const key = ids.join(",");
  useEffect(() => {
    ids.forEach((id) => {
      labelCache[id] ??= api.documentMeta(id).then((m) => `${sentence(m.type)} ${m.ref}`).catch(() => "Document");
      labelCache[id].then((label) => setLabels((l) => ({ ...l, [id]: label })));
    });
  }, [key]);
  return labels;
}

export function DocumentLink({ id, label }: { id: string; label?: string }) {
  const open = useOpenDocument();
  return <button className="link-btn" onClick={() => open(id)}>{label ?? id}</button>;
}
