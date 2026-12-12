// Central API helper. Reads the backend base URL from the Vite env var.
const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

// ---- Admin key ----
// The backend only answers dashboard requests that carry the admin key.
// It is typed once into the dashboard and kept in this browser only.

const ADMIN_KEY_STORAGE = "enock-admin-key";

export function getAdminKey(): string {
  return localStorage.getItem(ADMIN_KEY_STORAGE) ?? "";
}

export function setAdminKey(key: string): void {
  localStorage.setItem(ADMIN_KEY_STORAGE, key.trim());
}

export function clearAdminKey(): void {
  localStorage.removeItem(ADMIN_KEY_STORAGE);
}

// fetch() plus the admin key header, for every dashboard call.
function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-Admin-Key", getAdminKey());
  return fetch(url, { ...init, headers });
}

// Returns true when the saved admin key is accepted by the backend.
export async function checkAdminKey(): Promise<boolean> {
  const res = await apiFetch(`${API_BASE_URL}/api/settings`);
  return res.ok;
}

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
  const res = await apiFetch(`${API_BASE_URL}/api/assistant/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  if (!res.ok) {
    throw new Error(`Backend returned ${res.status}`);
  }
  return res.json();
}

// ---- Knowledge management ----

export interface KnowledgeDocument {
  id: string;
  category: string;
  title: string;
  content: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeInput {
  category: string;
  title: string;
  content: string;
  is_active?: boolean;
}

export async function listKnowledge(): Promise<KnowledgeDocument[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/knowledge`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function createKnowledge(input: KnowledgeInput): Promise<KnowledgeDocument> {
  const res = await apiFetch(`${API_BASE_URL}/api/knowledge`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function updateKnowledge(
  id: string,
  input: KnowledgeInput
): Promise<KnowledgeDocument> {
  const res = await apiFetch(`${API_BASE_URL}/api/knowledge/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function deleteKnowledge(id: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/knowledge/${id}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

export const KNOWLEDGE_CATEGORIES = [
  "personal_public",
  "education_experience",
  "a_and_tee_explore",
  "eduher_africa",
  "software_projects",
  "volunteer",
  "faq",
  "communication_style",
  "restricted_confidential",
] as const;

// ---- Agent settings ----

export interface AgentSettings {
  id: string;
  reply_mode: "automatic" | "draft" | "disabled";
  is_paused: boolean;
  disclosure_message: string;
  updated_at: string;
}

export interface AgentSettingsInput {
  reply_mode: string;
  is_paused: boolean;
  disclosure_message: string;
}

export async function getSettings(): Promise<AgentSettings> {
  const res = await apiFetch(`${API_BASE_URL}/api/settings`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function updateSettings(input: AgentSettingsInput): Promise<AgentSettings> {
  const res = await apiFetch(`${API_BASE_URL}/api/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

// ---- Contacts ----

export interface Contact {
  id: string;
  wa_id: string;
  display_name: string | null;
  created_at: string;
  human_takeover: boolean;
  excluded_from_auto: boolean;
}

export interface ContactSettingsInput {
  human_takeover: boolean;
  excluded_from_auto: boolean;
}

export async function listContacts(): Promise<Contact[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/contacts`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function updateContactSettings(
  contactId: string,
  input: ContactSettingsInput
): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/contacts/${contactId}/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

// ---- Drafts ----

export interface Draft {
  id: string;
  body: string;
  created_at: string;
  contact_id: string;
  conversation_id: string;
  contact_name: string | null;
  contact_wa_id: string | null;
  question: string | null;
}

export async function listDrafts(): Promise<Draft[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/drafts`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function editDraft(id: string, body: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/drafts/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

export async function approveDraft(id: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/drafts/${id}/approve`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

export async function discardDraft(id: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/drafts/${id}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

// ---- Escalations ----

export interface Escalation {
  id: string;
  reason: string;
  status: string;
  created_at: string;
  contact_id: string;
  contact_name: string | null;
  contact_wa_id: string | null;
  message_body: string | null;
}

export async function listEscalations(): Promise<Escalation[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/escalations`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function resolveEscalation(
  id: string,
  status: "resolved" | "dismissed"
): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/escalations/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}
// ---- Conversation records ----

export interface ConversationSummary {
  contact_id: string;
  wa_id: string;
  display_name: string | null;
  message_count: number;
  last_message: string | null;
  last_direction: "inbound" | "outbound" | null;
  last_at: string | null;
}

export interface ChatMessage {
  id: string;
  contact_id: string;
  direction: "inbound" | "outbound";
  sender: string;
  body: string | null;
  status: string;
  created_at: string;
  display_name?: string | null;
  wa_id?: string | null;
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/conversations`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function getConversationMessages(contactId: string): Promise<ChatMessage[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/conversations/${contactId}/messages`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function searchMessages(query: string): Promise<ChatMessage[]> {
  const res = await apiFetch(
    `${API_BASE_URL}/api/conversations/search?q=${encodeURIComponent(query)}`
  );
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

// Downloads a CSV of every chat, or of one contact's chat. The file comes
// through apiFetch so the admin key goes with it; a plain link couldn't.
export async function downloadConversationsCsv(contactId?: string): Promise<void> {
  const query = contactId ? `?contact_id=${encodeURIComponent(contactId)}` : "";
  const res = await apiFetch(`${API_BASE_URL}/api/conversations/export.csv${query}`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = contactId ? `whatsapp-chat-${contactId.slice(0, 8)}.csv` : "whatsapp-chats.csv";
  link.click();
  URL.revokeObjectURL(url);
}

// ---- What the bot learns from chats ----

export interface KnowledgeSuggestion {
  id: string;
  content: string;
  created_at: string;
}

export async function listSuggestions(): Promise<KnowledgeSuggestion[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/learning/suggestions`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  return res.json();
}

export async function approveSuggestion(id: string, category: string, content: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/learning/suggestions/${id}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ category, content }),
  });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

export async function rejectSuggestion(id: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/learning/suggestions/${id}/reject`, { method: "POST" });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}

export async function getContactMemory(contactId: string): Promise<string> {
  const res = await apiFetch(`${API_BASE_URL}/api/learning/memory/${contactId}`);
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
  const data: { summary: string } = await res.json();
  return data.summary;
}

export async function forgetContactMemory(contactId: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/learning/memory/${contactId}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Backend returned ${res.status}`);
}
