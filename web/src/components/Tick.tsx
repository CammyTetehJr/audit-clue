// Audit tick marks: blue pencil for "agreed to source", red pencil for a confirmed exception,
// a grey circle for "noted, still being tested", a dash for not yet evidenced.
type Kind = "agreed" | "exception" | "noted" | "open";

const labels: Record<Kind, string> = { agreed: "Agreed to source", exception: "Exception", noted: "Noted for testing", open: "Not evidenced" };

export function Tick({ kind }: { kind: Kind }) {
  return (
    <svg className="tick" viewBox="0 0 18 18" role="img" aria-label={labels[kind]}>
      {kind === "agreed" && <path d="M3 9.5 L7.2 13.5 L15 4" fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />}
      {kind === "exception" && (
        <g fill="none" stroke="var(--red)" strokeWidth="1.8" strokeLinecap="round">
          <circle cx="9" cy="9" r="7" />
          <path d="M6 6 L12 12 M12 6 L6 12" />
        </g>
      )}
      {kind === "noted" && <circle cx="9" cy="9" r="6" fill="none" stroke="var(--pencil)" strokeWidth="1.8" />}
      {kind === "open" && <path d="M5 9 H13" stroke="var(--pencil)" strokeWidth="1.8" strokeLinecap="round" />}
    </svg>
  );
}
