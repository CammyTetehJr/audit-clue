import { Link } from "react-router-dom";
import { duration, RunProgress, stageText } from "../api";
import { useElapsed } from "../hooks";
import { Spinner } from "./ui";

// Shown in the sidebar on every page while a run is going.
export function RunIndicator({ progress }: { progress: RunProgress }) {
  const elapsed = useElapsed(progress.started);
  return (
    <Link to={`/runs/${progress.run_id}`} className="run-indicator" aria-live="polite">
      <span className="row"><Spinner label="Run in progress" /> <strong>Run in progress</strong></span>
      <small>{stageText(progress.stage, progress)}, {duration(elapsed)}</small>
    </Link>
  );
}
