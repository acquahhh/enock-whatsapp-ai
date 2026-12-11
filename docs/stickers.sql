-- Run once in Supabase: SQL Editor > New query > paste > Run.
-- Creates the table for saved stickers and a private storage bucket for the files.

create table if not exists public.stickers (
  id uuid primary key default gen_random_uuid(),
  sha256 text unique not null,
  storage_path text not null,
  mime_type text not null default 'image/webp',
  animated boolean not null default false,
  context text,
  times_seen integer not null default 1,
  wa_media_id text,
  wa_media_uploaded_at timestamptz,
  created_at timestamptz not null default now()
);

-- Only the backend (service role key) can read or write it.
alter table public.stickers enable row level security;

insert into storage.buckets (id, name, public)
values ('stickers', 'stickers', false)
on conflict (id) do nothing;
