import { useEffect, useState, type FormEvent } from "react";
import {
  listConversations,
  getConversationMessages,
  searchMessages,
  downloadConversationsCsv,
  getContactMemory,
  forgetContactMemory,
  type ConversationSummary,
  type ChatMessage,
} from "./lib/api";

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "";
}

function who(m: ChatMessage): string {
  if (m.direction === "inbound") return "Them";
  return m.sender === "human" ? "You" : "AI";
}

export default function ConversationsPanel() {
  const [people, setPeople] = useState<ConversationSummary[]>([]);
  const [filter, setFilter] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [memory, setMemory] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ChatMessage[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listConversations()
      .then(setPeople)
      .catch(() => setError("Could not load conversations."))
      .finally(() => setLoading(false));
  }, []);

  async function open(contactId: string) {
    setOpenId(contactId);
    setMessages([]);
    setMemory("");
    try {
      setMessages(await getConversationMessages(contactId));
    } catch {
      setError("Could not load that chat.");
    }
    getContactMemory(contactId).then(setMemory).catch(() => setMemory(""));
  }

  async function forget(contactId: string) {
    if (!confirm("Forget what the bot remembers about this person? Their messages stay.")) return;
    try {
      await forgetContactMemory(contactId);
      setMemory("");
    } catch {
      setError("Could not forget that.");
    }
  }

  async function search(event: FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2) return;
    try {
      setResults(await searchMessages(query.trim()));
    } catch {
      setError("Search failed.");
    }
  }

  async function download(contactId?: string) {
    try {
      await downloadConversationsCsv(contactId);
    } catch {
      setError("Could not download the CSV.");
    }
  }

  const shown = people.filter((p) =>
    `${p.display_name ?? ""} ${p.wa_id}`.toLowerCase().includes(filter.toLowerCase())
  );
  const openPerson = people.find((p) => p.contact_id === openId);

  return (
    <div className="max-w-5xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <div className="mb-1 flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
          Conversations
        </h2>
        <button
          type="button"
          onClick={() => download()}
          className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-700"
        >
          Download all chats (CSV)
        </button>
      </div>
      <p className="mb-4 text-sm text-slate-500">
        Everyone who has texted the assistant, with the full chat.
      </p>

      {error && <p className="mb-3 text-sm text-red-400">{error}</p>}

      <form onSubmit={search} className="mb-4 flex gap-2">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search every message…"
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={query.trim().length < 2}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium disabled:opacity-50"
        >
          Search
        </button>
        {results && (
          <button
            type="button"
            onClick={() => setResults(null)}
            className="text-sm text-slate-400 underline"
          >
            Clear
          </button>
        )}
      </form>

      {results && (
        <div className="mb-4 space-y-2">
          <p className="text-xs text-slate-500">
            {results.length} message{results.length === 1 ? "" : "s"} found
          </p>
          {results.map((m) => (
            <button
              type="button"
              key={m.id}
              onClick={() => open(m.contact_id)}
              className="block w-full rounded-lg border border-slate-800 bg-slate-900 p-3 text-left hover:border-slate-600"
            >
              <p className="text-xs text-slate-500">
                {m.display_name || m.wa_id || "Unknown"} · {who(m)} · {when(m.created_at)}
              </p>
              <p className="text-sm text-slate-200">{m.body}</p>
            </button>
          ))}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading conversations…</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-[18rem_1fr]">
          <div>
            <input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter by name or number"
              className="mb-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
            />
            <div className="max-h-[32rem] space-y-1 overflow-y-auto">
              {shown.length === 0 && (
                <p className="text-sm text-slate-500">No conversations yet.</p>
              )}
              {shown.map((p) => (
                <button
                  type="button"
                  key={p.contact_id}
                  onClick={() => open(p.contact_id)}
                  className={`block w-full rounded-lg border p-2 text-left ${
                    p.contact_id === openId
                      ? "border-emerald-600 bg-slate-900"
                      : "border-slate-800 bg-slate-900 hover:border-slate-600"
                  }`}
                >
                  <p className="text-sm font-medium text-slate-100">
                    {p.display_name || "Unknown"}{" "}
                    <span className="text-xs text-slate-500">({p.message_count})</span>
                  </p>
                  <p className="text-xs text-slate-500">{p.wa_id}</p>
                  <p className="truncate text-xs text-slate-400">{p.last_message}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-900 p-3">
            {!openPerson ? (
              <p className="text-sm text-slate-500">Pick a conversation to read it.</p>
            ) : (
              <>
                <div className="mb-3 flex items-center justify-between">
                  <div>
                    <p className="font-medium text-slate-100">
                      {openPerson.display_name || "Unknown"}
                    </p>
                    <p className="text-xs text-slate-500">{openPerson.wa_id}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => download(openPerson.contact_id)}
                    className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-700"
                  >
                    Download this chat (CSV)
                  </button>
                </div>
                {memory && (
                  <div className="mb-3 rounded-lg border border-slate-700 bg-slate-800 p-3">
                    <div className="mb-1 flex items-center justify-between">
                      <p className="text-xs font-medium text-slate-400">What the bot remembers</p>
                      <button
                        type="button"
                        onClick={() => forget(openPerson.contact_id)}
                        className="text-xs text-red-300 hover:underline"
                      >
                        Forget
                      </button>
                    </div>
                    <p className="whitespace-pre-wrap text-sm text-slate-200">{memory}</p>
                  </div>
                )}
                <div className="max-h-[32rem] space-y-2 overflow-y-auto">
                  {messages.map((m) => (
                    <div
                      key={m.id}
                      className={`flex ${m.direction === "outbound" ? "justify-end" : "justify-start"}`}
                    >
                      <div
                        className={`max-w-[75%] rounded-lg px-3 py-2 text-sm ${
                          m.direction === "outbound"
                            ? "bg-emerald-800 text-emerald-50"
                            : "bg-slate-700 text-slate-100"
                        } ${m.status !== "sent" ? "opacity-60" : ""}`}
                      >
                        <p className="whitespace-pre-wrap">{m.body}</p>
                        <p className="mt-1 text-[10px] opacity-70">
                          {who(m)} · {when(m.created_at)}
                          {m.status !== "sent" ? ` · ${m.status}` : ""}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
