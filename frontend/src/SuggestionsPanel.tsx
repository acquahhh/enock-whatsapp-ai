import { useEffect, useState } from "react";
import {
  listSuggestions,
  approveSuggestion,
  rejectSuggestion,
  KNOWLEDGE_CATEGORIES,
  type KnowledgeSuggestion,
} from "./lib/api";

// Facts about you that the bot picked up from replies you typed yourself.
// Nothing here is used with anyone until you approve it.
export default function SuggestionsPanel({ onApproved }: { onApproved: () => void }) {
  const [items, setItems] = useState<KnowledgeSuggestion[]>([]);
  const [drafts, setDrafts] = useState<Record<string, { content: string; category: string }>>({});
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      const list = await listSuggestions();
      setItems(list);
      setDrafts(Object.fromEntries(list.map((s) => [s.id, { content: s.content, category: "personal_public" }])));
    } catch {
      setError("Could not load suggestions. Has docs/learning.sql been run in Supabase?");
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function approve(id: string) {
    const d = drafts[id];
    try {
      await approveSuggestion(id, d.category, d.content);
      await refresh();
      onApproved();
    } catch {
      setError("Could not approve that one.");
    }
  }

  async function reject(id: string) {
    try {
      await rejectSuggestion(id);
      await refresh();
    } catch {
      setError("Could not reject that one.");
    }
  }

  if (!items.length && !error) return null;

  return (
    <div className="mb-6 rounded-lg border border-amber-700/50 bg-slate-900 p-4">
      <p className="mb-1 text-sm font-medium text-amber-300">Learned from your chats</p>
      <p className="mb-3 text-xs text-slate-500">
        Facts about you from replies you typed yourself. The bot only uses one after you approve it.
      </p>
      {error && <p className="mb-2 text-sm text-red-400">{error}</p>}
      <div className="space-y-3">
        {items.map((s) => (
          <div key={s.id} className="space-y-2 rounded-lg bg-slate-800 p-3">
            <textarea
              value={drafts[s.id]?.content ?? s.content}
              onChange={(e) => setDrafts({ ...drafts, [s.id]: { ...drafts[s.id], content: e.target.value } })}
              rows={2}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
            />
            <div className="flex gap-2">
              <select
                value={drafts[s.id]?.category ?? "personal_public"}
                onChange={(e) => setDrafts({ ...drafts, [s.id]: { ...drafts[s.id], category: e.target.value } })}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100"
              >
                {KNOWLEDGE_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.replace(/_/g, " ")}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => approve(s.id)}
                className="rounded-lg bg-emerald-700 px-3 py-1 text-xs text-white hover:bg-emerald-600"
              >
                Approve
              </button>
              <button
                type="button"
                onClick={() => reject(s.id)}
                className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-700"
              >
                Reject
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
