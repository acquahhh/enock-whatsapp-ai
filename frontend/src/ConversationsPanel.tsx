import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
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

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Wraps every match of q in a highlight, ignoring upper and lower case.
function highlight(text: string, q: string): ReactNode {
  if (!q) return text;
  const parts = text.split(new RegExp(`(${escapeRegExp(q)})`, "gi"));
  return parts.map((part, i) =>
    i % 2 === 1 ? (
      <mark key={i} className="rounded bg-amber-300 px-0.5 text-slate-900">
        {part}
      </mark>
    ) : (
      part
    )
  );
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
  const [inChat, setInChat] = useState("");
  const [hit, setHit] = useState(0);
  const [allChats, setAllChats] = useState(false);
  const bubbles = useRef<Record<string, HTMLDivElement | null>>({});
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

  // words: start the in-chat search with these, e.g. from an all-chats result.
  async function open(contactId: string, words = "", messageId = "") {
    setOpenId(contactId);
    setMessages([]);
    setMemory("");
    setInChat(words);
    setHit(0);
    try {
      const chat = await getConversationMessages(contactId);
      setMessages(chat);
      if (messageId && words) {
        // Start on the message that was clicked in the all-chats results.
        const w = words.toLowerCase();
        const ids = chat.filter((m) => (m.body ?? "").toLowerCase().includes(w)).map((m) => m.id);
        setHit(Math.max(ids.indexOf(messageId), 0));
      }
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
    `${p.display_name ?? ""} ${p.wa_id}`.toLowerCase().includes(filter.trim().toLowerCase())
  );
  const openPerson = people.find((p) => p.contact_id === openId);

  // Messages in the open chat that contain the in-chat search words.
  const needle = inChat.trim().toLowerCase();
  const matches = needle
    ? messages.filter((m) => (m.body ?? "").toLowerCase().includes(needle)).map((m) => m.id)
    : [];
  const current = matches.length ? matches[Math.min(hit, matches.length - 1)] : null;

  useEffect(() => {
    if (current) bubbles.current[current]?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [current]);

  function step(by: number) {
    if (!matches.length) return;
    setHit((h) => (Math.min(h, matches.length - 1) + by + matches.length) % matches.length);
  }

  function findPerson(event: FormEvent) {
    event.preventDefault();
    if (shown.length) open(shown[0].contact_id);
  }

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

      <form onSubmit={findPerson} className="mb-2 flex gap-2">
        <input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Search by name or number…"
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={!shown.length}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium disabled:opacity-50"
        >
          Open chat
        </button>
      </form>
      <button
        type="button"
        onClick={() => {
          setAllChats(!allChats);
          setResults(null);
        }}
        className="mb-4 text-xs text-slate-400 underline"
      >
        {allChats ? "Hide search across all chats" : "Search words across all chats instead"}
      </button>

      {allChats && (
        <>
          <form onSubmit={search} className="mb-4 flex gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Words to find in every chat…"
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
                  onClick={() => open(m.contact_id, query.trim(), m.id)}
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
        </>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading conversations…</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-[18rem_1fr]">
          <div>
            <div className="max-h-[32rem] space-y-1 overflow-y-auto">
              {shown.length === 0 && (
                <p className="text-sm text-slate-500">
                  {people.length ? "Nobody matches that name or number." : "No conversations yet."}
                </p>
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
                <div className="mb-3 flex items-center gap-2">
                  <input
                    value={inChat}
                    onChange={(e) => {
                      setInChat(e.target.value);
                      setHit(0);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        step(e.shiftKey ? -1 : 1);
                      }
                    }}
                    placeholder="Search in this chat…"
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-sm"
                  />
                  {needle && (
                    <span className="whitespace-nowrap text-xs text-slate-400">
                      {matches.length ? `${Math.min(hit, matches.length - 1) + 1} of ${matches.length}` : "No matches"}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => step(-1)}
                    disabled={matches.length < 2}
                    className="rounded-lg border border-slate-700 px-2 py-1 text-xs disabled:opacity-40"
                    aria-label="Previous match"
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    onClick={() => step(1)}
                    disabled={matches.length < 2}
                    className="rounded-lg border border-slate-700 px-2 py-1 text-xs disabled:opacity-40"
                    aria-label="Next match"
                  >
                    ↓
                  </button>
                </div>
                <div className="max-h-[32rem] space-y-2 overflow-y-auto">
                  {messages.map((m) => (
                    <div
                      key={m.id}
                      ref={(el) => {
                        bubbles.current[m.id] = el;
                      }}
                      className={`flex ${m.direction === "outbound" ? "justify-end" : "justify-start"}`}
                    >
                      <div
                        className={`max-w-[75%] rounded-lg px-3 py-2 text-sm ${
                          m.direction === "outbound"
                            ? "bg-emerald-800 text-emerald-50"
                            : "bg-slate-700 text-slate-100"
                        } ${m.status !== "sent" ? "opacity-60" : ""} ${
                          m.id === current ? "ring-2 ring-amber-300" : ""
                        }`}
                      >
                        <p className="whitespace-pre-wrap">{highlight(m.body ?? "", inChat.trim())}</p>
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
