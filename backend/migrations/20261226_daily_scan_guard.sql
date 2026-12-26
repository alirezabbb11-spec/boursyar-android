-- Boursyar: server-side daily scan guard
-- Apply once in Supabase SQL Editor. Does not call FundAI or alter existing signals.

create table if not exists public.scan_runs (
    scan_date date primary key,
    status text not null check (status in ('running', 'completed', 'failed')),
    started_at timestamptz not null default now(),
    completed_at timestamptz,
    scanned_count integer not null default 0,
    error_detail text
);

alter table public.scan_runs enable row level security;

-- No anon/authenticated policies are created. Access is intended only through
-- the backend using the Supabase service-role key, which bypasses RLS.
revoke all on table public.scan_runs from anon, authenticated;
grant select, insert, update on table public.scan_runs to service_role;

create index if not exists scan_runs_status_started_at_idx
    on public.scan_runs (status, started_at desc);
