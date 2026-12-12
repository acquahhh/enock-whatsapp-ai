import { useEffect, useState, type FormEvent } from "react";
import {
  getHealth,
  getAdminKey,
  setAdminKey,
  clearAdminKey,
  checkAdminKey,
} from "./lib/api";
import AssistantTester from "./AssistantTester";
import KnowledgeManager from "./KnowledgeManager";
import ControlsPanel from "./ControlsPanel";
import ContactsPanel from "./ContactsPanel";
import ConversationsPanel from "./ConversationsPanel";
import DraftsPanel from "./DraftsPanel";
import EscalationPanel from "./EscalationPanel";

type Status = "checking" | "online" | "offline";
type KeyState = "checking" | "ok" | "needed";

function App() {
  const [status, setStatus] = useState<Status>("checking");
  const [service, setService] = useState<string>("");
  const [keyState, setKeyState] = useState<KeyState>("checking");
  const [keyInput, setKeyInput] = useState("");
  const [keyError, setKeyError] = useState("");

  // Check the admin key saved in this browser (if any).
  useEffect(() => {
    if (!getAdminKey()) {
      setKeyState("needed");
      return;
    }
    checkAdminKey()
      .then((ok) => setKeyState(ok ? "ok" : "needed"))
      .catch(() => setKeyState("needed"));
  }, []);

  async function handleKeySubmit(event: FormEvent) {
    event.preventDefault();
    setKeyError("");
    setAdminKey(keyInput);
    try {
      if (await checkAdminKey()) {
        setKeyInput("");
        setKeyState("ok");
      } else {
        clearAdminKey();
        setKeyError("That key was not accepted.");
      }
    } catch {
      setKeyError("Could not reach the backend to check the key.");
    }
  }

  function handleSignOut() {
    clearAdminKey();
    setKeyState("needed");
  }

  useEffect(() => {
    getHealth()
      .then((data) => {
        setStatus("online");
        setService(data.service);
      })
      .catch(() => setStatus("offline"));
  }, []);

  const statusStyles: Record<Status, string> = {
    checking: "bg-slate-500",
    online: "bg-emerald-500",
    offline: "bg-red-500",
  };

  const statusLabel: Record<Status, string> = {
    checking: "Checking backend…",
    online: "Backend online",
    offline: "Backend offline",
  };

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100">
      <header className="border-b border-slate-800 px-6 py-4">
        <h1 className="text-xl font-bold">Enock WhatsApp AI Assistant</h1>
        <p className="text-sm text-slate-400">Admin Dashboard</p>
      </header>

      <main className="p-6">
        <div className="max-w-md rounded-xl border border-slate-800 bg-slate-800/50 p-5">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">
            System Status
          </h2>

          <div className="flex items-center gap-3">
            <span className={`h-3 w-3 rounded-full ${statusStyles[status]}`} />
            <span className="font-medium">{statusLabel[status]}</span>
          </div>

          {status === "online" && (
            <p className="mt-3 text-sm text-slate-400">
              Connected to: <span className="text-emerald-400">{service}</span>
            </p>
          )}

          {status === "offline" && (
            <p className="mt-3 text-sm text-red-400">
              Could not reach the backend. Locally, is uvicorn running on port
              8000? Online, the server may be waking up: wait a minute and
              refresh.
            </p>
          )}
        </div>

        {keyState === "needed" && (
          <form
            onSubmit={handleKeySubmit}
            className="mt-6 max-w-md rounded-xl border border-slate-800 bg-slate-800/50 p-5"
          >
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">
              Admin key
            </h2>
            <p className="mb-3 text-sm text-slate-400">
              Enter the ADMIN_API_KEY value from the backend settings. It is
              saved in this browser only.
            </p>
            <input
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
              placeholder="Admin key"
              autoComplete="current-password"
            />
            <button
              type="submit"
              disabled={!keyInput.trim()}
              className="mt-3 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium disabled:opacity-50"
            >
              Unlock dashboard
            </button>
            {keyError && <p className="mt-3 text-sm text-red-400">{keyError}</p>}
          </form>
        )}

        {keyState === "ok" && (
          <>
          <div className="mt-6">
            <button
              onClick={handleSignOut}
              className="text-sm text-slate-400 underline hover:text-slate-200"
            >
              Lock dashboard on this browser
            </button>
          </div>
          <div className="mt-6">
            <ControlsPanel />
          </div>
          <div className="mt-6">
            <ConversationsPanel />
          </div>
          <div className="mt-6">
            <ContactsPanel />
          </div>
          <div className="mt-6">
            <EscalationPanel />
          </div>
          <div className="mt-6">
            <DraftsPanel />
          </div>
          <div className="mt-6">
            <AssistantTester />
          </div>
          <div className="mt-6">
            <KnowledgeManager />
          </div>
          </>
        )}
      </main>
    </div>
  );
}

export default App;