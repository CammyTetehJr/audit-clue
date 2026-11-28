import { useEffect, useState } from "react";
import { api, DocumentMeta } from "../api";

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

function CsvTable({ text }: { text: string }) {
  const rows = text.trim().split("\n").map(parseCsvLine);
  return (
    <table>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}

export function DocumentViewer({ documentId }: { documentId: string | null }) {
  const [meta, setMeta] = useState<DocumentMeta | null>(null);
  const [csv, setCsv] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMeta(null);
    setCsv(null);
    setError(null);
    if (!documentId) return;
    api.documentMeta(documentId).then(setMeta).catch((e) => setError(e.message));
  }, [documentId]);

  useEffect(() => {
    if (meta?.format === "csv") fetch(`/api/documents/${meta.document_id}`).then((r) => r.text()).then(setCsv);
  }, [meta]);

  if (!documentId) {
    return <div className="doc-empty">Select a document reference to read the original here, exactly as the company supplied it.</div>;
  }
  if (error) return <div className="doc-empty">This document could not be opened: {error}</div>;
  if (!meta) return <div className="doc-empty">Opening {documentId}</div>;

  const src = `/api/documents/${meta.document_id}`;
  return (
    <>
      <div className="doc-head">
        <span className="title">{meta.type.replace(/_/g, " ")}</span>
        <span className="ref muted">{meta.document_id} &nbsp; {meta.filename}</span>
        <a className="ref blue" href={src} target="_blank" rel="noreferrer">Open the original in a new tab</a>
      </div>
      <div className="doc-body">
        {meta.format === "jpg" || meta.format === "png" ? <img src={src} alt={`${meta.type} ${meta.ref}`} /> : null}
        {meta.format === "html" || meta.format === "pdf" ? <iframe src={src} title={meta.filename} /> : null}
        {meta.format === "csv" && csv !== null ? <CsvTable text={csv} /> : null}
      </div>
    </>
  );
}
