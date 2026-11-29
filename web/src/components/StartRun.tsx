import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useOverview } from "../App";
import { invalidate } from "../data";
import { Modal, useToast } from "./ui";

export function StartRunButton({ primary = false }: { primary?: boolean }) {
  const [open, setOpen] = useState(false);
  const { overview } = useOverview();
  const running = !!overview?.running;
  return (
    <>
      <button className={`btn ${primary ? "primary" : ""}`} onClick={() => setOpen(true)} disabled={running}>
        {running ? "Run in progress" : "Start a run"}
      </button>
      {open ? <StartRunModal onClose={() => setOpen(false)} /> : null}
    </>
  );
}

export function StartRunModal({ onClose }: { onClose: () => void }) {
  const [budget, setBudget] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { overview, reload } = useOverview();
  const navigate = useNavigate();
  const toast = useToast();

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { run_id } = await api.startRun(budget);
      reload();
      invalidate("runs");
      toast(budget ? `Run started. It can spend up to ${budget} units.` : "Run started from the documents already held.");
      onClose();
      navigate(`/runs/${run_id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <Modal
      title="Start a run"
      onClose={onClose}
      footer={
        <>
          <button className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary" onClick={start} disabled={busy || budget < 0}>{busy ? "Starting" : "Start run"}</button>
        </>
      }
    >
      <p className="secondary">The run screens the ledger, requests documents for the strongest leads, and builds cases only where a document names the person.</p>
      <label className="label">
        Units to spend
        <input className="field" type="number" min={0} max={500} value={budget} onChange={(e) => setBudget(Math.max(0, Number(e.target.value)))} style={{ width: 120 }} />
        <span className="hint">One unit requests the documents behind one ledger entry. Use 0 to rebuild cases from the {overview?.documents ?? 0} documents already held.</span>
      </label>
      {budget > 0 ? (
        <div className="notice warning">
          Units count towards the public efficiency score for the {overview?.dataset} engagement. {overview?.usage ? `${overview.usage.metered_units} spent so far.` : ""}
        </div>
      ) : null}
      {error ? <div className="notice danger">{error}</div> : null}
    </Modal>
  );
}
