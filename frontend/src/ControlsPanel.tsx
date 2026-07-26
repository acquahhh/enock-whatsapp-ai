import { useEffect, useState } from "react";
import { getSettings, updateSettings, type AgentSettings } from "./lib/api";

const MODES = [
  { value: "automatic", label: "Automatic", desc: "AI replies are sent automatically." },
  { value: "draft", label: "Draft", desc: "AI drafts replies for your approval before sending." },
  { value: "disabled", label: "Disabled", desc: "AI does not reply at all." },
];

export default function ControlsPanel() {
  const [, setSettings] = useState<AgentSettings | null>(null);
  const [replyMode, setReplyMode] = useState("draft");
  const [isPaused, setIsPaused] = useState(false);
  const [disclosure, setDisclosure] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSettings()
      .then((s) => {
        setSettings(s);
        setReplyMode(s.reply_mode);
        setIsPaused(s.is_paused);
        setDisclosure(s.disclosure_message);
      })
      .catch(() => setError("Could not load settings."))
      .finally(() => setLoading(false));
  }, []);

  async function handleSave() {
    setSaving(true);
    setError(null);
    setSavedMsg(null);
    try {
      const updated = await updateSettings({
        reply_mode: replyMode,
        is_paused: isPaused,
        disclosure_message: disclosure,
      });
      setSettings(updated);
      setSavedMsg("Settings saved.");
      setTimeout(() => setSavedMsg(null), 2500);
    } catch {
      setError("Could not save settings.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="max-w-2xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
        <p className="text-sm text-slate-500">Loading controls…</p>
      </div>
    );
  }

  return (
    <div className="max-w-2xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-400">
        Assistant Controls
      </h2>
      <p className="mb-4 text-sm text-slate-500">
        Govern how the assistant behaves across all conversations.
      </p>

      <div className="mb-5 flex items-center justify-between rounded-lg bg-slate-900 p-4">
        <div>
          <p className="font-medium text-slate-100">Pause all auto-replies</p>
          <p className="text-sm text-slate-500">
            When paused, the assistant will not reply to anyone.
          </p>
        </div>
        <button
          onClick={() => setIsPaused(!isPaused)}
          className={`relative h-6 w-11 rounded-full transition ${
            isPaused ? "bg-amber-500" : "bg-slate-600"
          }`}
        >
          <span
            className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition ${
              isPaused ? "left-5" : "left-0.5"
            }`}
          />
        </button>
      </div>

      <div className="mb-5">
        <p className="mb-2 font-medium text-slate-100">Reply mode</p>
        <div className="space-y-2">
          {MODES.map((m) => (
            <label
              key={m.value}
              className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${
                replyMode === m.value
                  ? "border-emerald-500 bg-emerald-500/10"
                  : "border-slate-700 bg-slate-900"
              }`}
            >
              <input
                type="radio"
                name="replyMode"
                value={m.value}
                checked={replyMode === m.value}
                onChange={(e) => setReplyMode(e.target.value)}
                className="mt-1"
              />
              <div>
                <p className="font-medium text-slate-100">{m.label}</p>
                <p className="text-sm text-slate-500">{m.desc}</p>
              </div>
            </label>
          ))}
        </div>
      </div>

      <div className="mb-5">
        <p className="mb-2 font-medium text-slate-100">Disclosure message</p>
        <p className="mb-2 text-sm text-slate-500">
          How the assistant identifies itself as an AI (never as Enock).
        </p>
        <textarea
          value={disclosure}
          onChange={(e) => setDisclosure(e.target.value)}
          rows={3}
          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        />
      </div>

      <div className="flex items-center gap-3">
        <button
          onClick={handleSave}
          disabled={saving}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
        >
          {saving ? "Saving…" : "Save settings"}
        </button>
        {savedMsg && <span className="text-sm text-emerald-400">{savedMsg}</span>}
        {error && <span className="text-sm text-red-400">{error}</span>}
      </div>
    </div>
  );
}