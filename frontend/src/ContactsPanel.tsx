import { useEffect, useState } from "react";
import { listContacts, updateContactSettings, type Contact } from "./lib/api";

export default function ContactsPanel() {
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    try {
      setContacts(await listContacts());
    } catch {
      setError("Could not load contacts.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function toggle(
    contact: Contact,
    field: "human_takeover" | "excluded_from_auto"
  ) {
    const updated = { ...contact, [field]: !contact[field] };
    setSavingId(contact.id);
    setContacts((prev) => prev.map((c) => (c.id === contact.id ? updated : c)));
    try {
      await updateContactSettings(contact.id, {
        human_takeover: updated.human_takeover,
        excluded_from_auto: updated.excluded_from_auto,
      });
    } catch {
      setError("Could not save. Reverting.");
      await refresh();
    } finally {
      setSavingId(null);
    }
  }

  return (
    <div className="max-w-3xl rounded-xl border border-slate-800 bg-slate-800/50 p-5">
      <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-slate-400">
        Contacts
      </h2>
      <p className="mb-4 text-sm text-slate-500">
        Per-contact controls. Human takeover silences the AI for that person;
        exclusion stops all automatic replies to them.
      </p>

      {error && <p className="mb-3 text-sm text-red-400">{error}</p>}

      {loading ? (
        <p className="text-sm text-slate-500">Loading contacts…</p>
      ) : contacts.length === 0 ? (
        <p className="text-sm text-slate-500">
          No contacts yet. They appear here once someone messages the assistant.
        </p>
      ) : (
        <div className="space-y-2">
          {contacts.map((c) => (
            <div
              key={c.id}
              className="rounded-lg border border-slate-800 bg-slate-900 p-3"
            >
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <p className="font-medium text-slate-100">
                    {c.display_name || "Unknown"}
                  </p>
                  <p className="text-xs text-slate-500">{c.wa_id}</p>
                </div>
                {savingId === c.id && (
                  <span className="text-xs text-slate-500">Saving…</span>
                )}
              </div>

              <div className="flex flex-wrap gap-6">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggle(c, "human_takeover")}
                    className={`relative h-5 w-9 rounded-full transition ${
                      c.human_takeover ? "bg-amber-500" : "bg-slate-600"
                    }`}
                  >
                    <span
                      className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all ${
                        c.human_takeover ? "left-[18px]" : "left-0.5"
                      }`}
                    />
                  </button>
                  <span className="text-sm text-slate-300">Human takeover</span>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggle(c, "excluded_from_auto")}
                    className={`relative h-5 w-9 rounded-full transition ${
                      c.excluded_from_auto ? "bg-red-500" : "bg-slate-600"
                    }`}
                  >
                    <span
                      className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all ${
                        c.excluded_from_auto ? "left-[18px]" : "left-0.5"
                      }`}
                    />
                  </button>
                  <span className="text-sm text-slate-300">
                    Excluded from auto-replies
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}