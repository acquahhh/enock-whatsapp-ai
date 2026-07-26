// Central API helper. Reads the backend base URL from the Vite env var.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export interface HealthResponse {
  status: string;
  service: string;
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/api/health`);
  if (!res.ok) {
    throw new Error(`Backend returned ${res.status}`);
  }
  return res.json();
}
// ---- Assistant test endpoint ----

export interface MatchedKnowledge {
  title: string;
  similarity: number;
}

export interface AssistantDecision {
  action: "reply" | "escalate";
  reply_text: string;
  reason: string;
  matched_knowledge: MatchedKnowledge[];
}

export async function testAssistant(message: string): Promise<AssistantDecision> {
  const res = await fetch(`${API_BASE_URL}/api/assistant/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  if (!res.ok) {
    throw new Error(`Backend returned ${res.status}`);
  }
  return res.json();
}