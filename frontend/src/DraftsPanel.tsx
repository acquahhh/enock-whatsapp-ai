import { useEffect, useState } from "react";
import {
  listDrafts,
  editDraft,
  approveDraft,
  discardDraft,
  type Draft,
} from "./lib/api";

export default function DraftsPanel() {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    try {
      setDrafts(await listDrafts());
    } catch {
      setError("Could not load drafts.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  function startEdit(d: Draft) {
    setEditingId(d.id);
    setEditText(d.body);
  }

  async function saveEdit(id: string) {
    setBusyId(id);
    try {
      await editDraft(id, editText);
      setEditingId(null);
      await refresh();
    } catch {
      setError("Could not save edit.");
    } finally {
      setBusyId(null);
    }
  }

  async function approve(id: string) {
    setBusyId(id);
    try {
      await approveDraft(id);
      await refresh();
    } catch {
      setError("Could not approve.");
    } finally {
      setBusyId(null);
    }
  }

  async function discard(id: string) {
    if (!confirm("Discard this draft? It will not be sent.")) return;
    setBusyId(id);
    try {
      await discardDraft(id);
      await refresh();
    } catch {
      setError("Could not discard.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="max-w-3xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
            Pending Drafts
          </h2>
          <p className="text-sm text-slate-500">
            AI-drafted replies awaiting your approval before sending.
          </p>
        </div>
        <span className="rounded-full bg-slate-700 px-2.5 py-0.5 text-xs text-slate-300">
          {drafts.length}
        </span>
      </div>

      {error && <p className="mb-3 text-sm text-red-400">{error}</p>}

      {loading ? (
        <p className="text-sm text-slate-500">Loading drafts…</p>
      ) : drafts.length === 0 ? (
        <p className="text-sm text-slate-500">
          No pending drafts. When the assistant is in draft mode, replies appear
          here for approval.
        </p>
      ) : (
        <div className="space-y-3">
          {drafts.map((d) => (
            <div
              key={d.id}
              className="rounded-lg border border-slate-800 bg-slate-900 p-4"
            >
              <div className="mb-2 flex items-center gap-2 text-xs text-slate-500">
                <span className="font-medium text-slate-300">
                  {d.contact_name || "Unknown"}
                </span>
                <span>· {d.contact_wa_id}</span>
              </div>

              {d.question && (
                <p className="mb-3 rounded bg-slate-800 px-3 py-2 text-sm text-slate-400">
                  <span className="text-slate-500">They asked: </span>
                  {d.question}
                </p>
              )}

              {editingId === d.id ? (
                <textarea
                  value={editText}
                  onChange={(e) => setEditText(e.target.value)}
                  rows={3}
                  className="mb-3 w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-100"
                />
              ) : (
                <p className="mb-3 text-slate-100">{d.body}</p>
              )}

              <div className="flex flex-wrap gap-2">
                {editingId === d.id ? (
                  <>
                    <button
                      onClick={() => saveEdit(d.id)}
                      disabled={busyId === d.id}
                      className="rounded-lg bg-emerald-500 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
                    >
                      Save edit
                    </button>
                    <button
                      onClick={() => setEditingId(null)}
                      className="rounded-lg border border-slate-600 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800"
                    >
                      Cancel
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      onClick={() => approve(d.id)}
                      disabled={busyId === d.id}
                      className="rounded-lg bg-emerald-500 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
                    >
                      {busyId === d.id ? "Sending…" : "Approve & send"}
                    </button>
                    <button
                      onClick={() => startEdit(d)}
                      className="rounded-lg border border-slate-600 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800"
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => discard(d.id)}
                      disabled={busyId === d.id}
                      className="rounded-lg border border-red-800 px-3 py-1.5 text-sm text-red-400 hover:bg-red-950 disabled:opacity-50"
                    >
                      Discard
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}