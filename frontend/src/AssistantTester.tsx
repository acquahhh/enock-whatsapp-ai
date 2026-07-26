import { useState } from "react";
import { testAssistant, type AssistantDecision } from "./lib/api";

export default function AssistantTester() {
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<AssistantDecision | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSend() {
    if (!message.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const decision = await testAssistant(message);
      setResult(decision);
    } catch {
      setError("Could not reach the assistant. Is the backend running?");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-2xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-400">
        Assistant Tester
      </h2>
      <p className="mb-4 text-sm text-slate-500">
        Type a message as if you were a WhatsApp contact. This runs the AI
        locally — nothing is sent to WhatsApp.
      </p>

      <div className="flex gap-2">
        <input
          type="text"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSend()}
          placeholder="e.g. What does Enock study?"
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
        />
        <button
          onClick={handleSend}
          disabled={loading}
          className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-white hover:bg-emerald-600 disabled:opacity-50"
        >
          {loading ? "Thinking…" : "Send"}
        </button>
      </div>

      {error && <p className="mt-4 text-sm text-red-400">{error}</p>}

      {result && (
        <div className="mt-5 space-y-3">
          <div className="flex items-center gap-2">
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                result.action === "reply"
                  ? "bg-emerald-500/20 text-emerald-300"
                  : "bg-amber-500/20 text-amber-300"
              }`}
            >
              {result.action.toUpperCase()}
            </span>
            <span className="text-xs text-slate-500">{result.reason}</span>
          </div>

          <div className="rounded-lg bg-slate-900 p-4">
            <p className="mb-1 text-xs uppercase tracking-wide text-slate-500">
              Reply
            </p>
            <p className="text-slate-100">{result.reply_text}</p>
          </div>

          {result.matched_knowledge.length > 0 && (
            <div className="text-xs text-slate-500">
              <span className="font-semibold">Knowledge used: </span>
              {result.matched_knowledge
                .map((k) => `${k.title} (${k.similarity})`)
                .join(", ")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}