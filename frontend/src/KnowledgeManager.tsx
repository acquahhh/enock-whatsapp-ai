import { useEffect, useState } from "react";
import {
  listKnowledge,
  createKnowledge,
  updateKnowledge,
  deleteKnowledge,
  KNOWLEDGE_CATEGORIES,
  type KnowledgeDocument,
} from "./lib/api";
import SuggestionsPanel from "./SuggestionsPanel";

const emptyForm = { category: "faq", title: "", content: "" };

export default function KnowledgeManager() {
  const [items, setItems] = useState<KnowledgeDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<{ category: string; title: string; content: string }>(emptyForm);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    try {
      setItems(await listKnowledge());
    } catch {
      setError("Could not load knowledge.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleSave() {
    if (!form.title.trim() || !form.content.trim()) {
      setError("Title and content are required.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editingId) {
        await updateKnowledge(editingId, { ...form, is_active: true });
      } else {
        await createKnowledge(form);
      }
      setForm(emptyForm);
      setEditingId(null);
      await refresh();
    } catch {
      setError("Could not save. Is the backend running?");
    } finally {
      setSaving(false);
    }
  }

  function handleEdit(item: KnowledgeDocument) {
    setEditingId(item.id);
    setForm({ category: item.category, title: item.title, content: item.content });
    setError(null);
  }

  function handleCancelEdit() {
    setEditingId(null);
    setForm(emptyForm);
  }

  async function handleDelete(id: string) {
    if (!confirm("Delete this knowledge entry? This cannot be undone.")) return;
    try {
      await deleteKnowledge(id);
      await refresh();
    } catch {
      setError("Could not delete.");
    }
  }

  return (
    <div className="max-w-3xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-400">
        Knowledge Base
      </h2>
      <p className="mb-4 text-sm text-slate-500">
        Add, edit, or remove the approved information the assistant can use.
      </p>

      <SuggestionsPanel onApproved={refresh} />

      {/* Form */}
      <div className="mb-6 space-y-3 rounded-lg bg-slate-900 p-4">
        <div className="flex gap-3">
          <select
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-100"
          >
            {KNOWLEDGE_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c.replace(/_/g, " ")}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="Title"
            className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-100 placeholder-slate-500"
          />
        </div>
        <textarea
          value={form.content}
          onChange={(e) => setForm({ ...form, content: e.target.value })}
          placeholder="Approved content the assistant may share…"
          rows={3}
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-100 placeholder-slate-500"
        />
        <div className="flex gap-2">
          <button
            onClick={handleSave}
            disabled={saving}
            className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
          >
            {saving ? "Saving…" : editingId ? "Update" : "Add"}
          </button>
          {editingId && (
            <button
              onClick={handleCancelEdit}
              className="rounded-lg border border-slate-600 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
          )}
        </div>
        {error && <p className="text-sm text-red-400">{error}</p>}
      </div>

      {/* List */}
      {loading ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-slate-500">No knowledge yet. Add your first entry above.</p>
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <div
              key={item.id}
              className="rounded-lg border border-slate-800 bg-slate-900 p-3"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-700 px-2 py-0.5 text-xs text-slate-300">
                      {item.category.replace(/_/g, " ")}
                    </span>
                    <span className="font-medium text-slate-100">{item.title}</span>
                    {!item.is_active && (
                      <span className="text-xs text-amber-400">(inactive)</span>
                    )}
                  </div>
                  <p className="mt-1 text-sm text-slate-400">{item.content}</p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    onClick={() => handleEdit(item)}
                    className="text-xs text-slate-400 hover:text-emerald-400"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="text-xs text-slate-400 hover:text-red-400"
                  >
                    Delete
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}