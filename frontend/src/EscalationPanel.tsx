import { useEffect, useState } from "react";
import {
  listEscalations,
  resolveEscalation,
  type Escalation,
} from "./lib/api";

export default function EscalationPanel() {
  const [items, setItems] = useState<Escalation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    try {
      setItems(await listEscalations());
    } catch {
      setError("Could not load escalations.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handle(id: string, status: "resolved" | "dismissed") {
    setBusyId(id);
    try {
      await resolveEscalation(id, status);
      await refresh();
    } catch {
      setError("Could not update.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="max-w-3xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
            Escalation Queue
          </h2>
          <p className="text-sm text-slate-500">
            Sensitive or flagged messages that need your personal attention.
          </p>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs ${
            items.length > 0
              ? "bg-amber-500/20 text-amber-300"
              : "bg-slate-700 text-slate-300"
          }`}
        >
          {items.length}
        </span>
      </div>

      {error && <p className="mb-3 text-sm text-red-400">{error}</p>}

      {loading ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-slate-500">
          Nothing pending. Flagged messages will appear here for review.
        </p>
      ) : (
        <div className="space-y-3">
          {items.map((e) => (
            <div
              key={e.id}
              className="rounded-lg border border-amber-900/50 bg-slate-900 p-4"
            >
              <div className="mb-2 flex items-center gap-2 text-xs text-slate-500">
                <span className="font-medium text-slate-300">
                  {e.contact_name || "Unknown"}
                </span>
                <span>· {e.contact_wa_id}</span>
              </div>

              <p className="mb-2 rounded bg-slate-800 px-3 py-2 text-sm text-slate-100">
                {e.message_body || "(message unavailable)"}
              </p>

              <p className="mb-3 text-xs text-amber-400">⚠ {e.reason}</p>

              <div className="flex gap-2">
                <button
                  onClick={() => handle(e.id, "resolved")}
                  disabled={busyId === e.id}
                  className="rounded-lg bg-emerald-500 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
                >
                  Mark resolved
                </button>
                <button
                  onClick={() => handle(e.id, "dismissed")}
                  disabled={busyId === e.id}
                  className="rounded-lg border border-slate-600 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                >
                  Dismiss
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}