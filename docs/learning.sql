-- Learning from chats: run once in Supabase (SQL Editor > New query > Run).
--
-- contact_memory: the bot's short private notes about each person, built
-- from that person's own chat and only ever used in chats with them.
-- knowledge_suggestions: facts about Acquah taken from his own replies.
-- They wait for him to approve them before the bot uses them with anyone.

create table if not exists public.contact_memory (
  contact_id uuid primary key references public.contacts(id) on delete cascade,
  summary text not null default '',
  messages_learned integer not null default 0,
  updated_at timestamptz not null default now()
);

create table if not exists public.knowledge_suggestions (
  id uuid primary key default gen_random_uuid(),
  content text not null,
  source_contact_id uuid references public.contacts(id) on delete set null,
  status text not null default 'pending'
    check (status in ('pending', 'approved', 'rejected')),
  created_at timestamptz not null default now(),
  decided_at timestamptz
);

-- Only the backend (service key) can read or write these.
alter table public.contact_memory enable row level security;
alter table public.knowledge_suggestions enable row level security;
