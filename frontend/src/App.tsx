import { useEffect, useState } from "react";
import { getHealth } from "./lib/api";
import AssistantTester from "./AssistantTester";
import KnowledgeManager from "./KnowledgeManager";
import ControlsPanel from "./ControlsPanel";
import ContactsPanel from "./ContactsPanel";
import DraftsPanel from "./DraftsPanel";
import EscalationPanel from "./EscalationPanel";

type Status = "checking" | "online" | "offline";

function App() {
  const [status, setStatus] = useState<Status>("checking");
  const [service, setService] = useState<string>("");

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
              Could not reach the backend. Is uvicorn running on port 8000?
            </p>
          )}
        </div>
        <div className="mt-6">
          <ControlsPanel />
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
      </main>
    </div>
  );
}

export default App;