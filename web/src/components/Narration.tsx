import { Fragment, useMemo } from "react";
import { Narrative } from "../api";
import { useOpenDocument } from "./documents";
import { Skeleton } from "./ui";

const CITATION = /\[(doc-[0-9a-f]+(?:\s*,\s*doc-[0-9a-f]+)*)\]/g;

// Turns "[doc-a, doc-b]" citations into numbered source markers with a source list underneath.
export function Narration({ narrative, note }: { narrative: Narrative | null; note: string }) {
  const open = useOpenDocument();

  const { parts, sources } = useMemo(() => {
    const sources: string[] = [];
    const parts: (string | number[])[] = [];
    if (!narrative) return { parts, sources };
    let last = 0;
    for (const match of narrative.text.matchAll(CITATION)) {
      parts.push(narrative.text.slice(last, match.index).replace(/\s+$/, ""));
      parts.push(match[1].split(/\s*,\s*/).map((id) => (sources.includes(id) ? sources.indexOf(id) : sources.push(id) - 1) + 1));
      last = (match.index ?? 0) + match[0].length;
    }
    parts.push(narrative.text.slice(last));
    return { parts, sources };
  }, [narrative]);

  if (!narrative) return <Skeleton lines={5} />;
  const labels = narrative.labels ?? {};
  return (
    <div className="stack" style={{ ["--gap" as string]: "10px" }}>
      <p className="narration">
        {parts.map((part, i) =>
          typeof part === "string" ? <Fragment key={i}>{part}</Fragment> : (
            <sup key={i} className="cite">
              {part.map((n) => <button key={n} onClick={() => open(sources[n - 1])} aria-label={`Open source ${n}: ${labels[sources[n - 1]] ?? "document"}`}>{n}</button>)}
            </sup>
          ),
        )}
      </p>
      {sources.length ? (
        <ol className="sources">
          {sources.map((id) => <li key={id}><button className="link-btn" onClick={() => open(id)}>{labels[id] ?? "Document"}</button></li>)}
        </ol>
      ) : null}
      <p className="narration-source">{note.replace("{source}", narrative.source)}</p>
    </div>
  );
}
