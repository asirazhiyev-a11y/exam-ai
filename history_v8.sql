-- EXAM.AI v8. Apply once after v7. Existing tables and Storage stay unchanged.
begin;
create table public.exam_sessions_v8 (
    id uuid primary key,
    owner uuid not null references auth.users(id) on delete cascade,
    kind text not null check (kind in ('quiz','deck')),
    title text not null check (length(title) between 1 and 512),
    source_key text,
    payload jsonb not null check (jsonb_typeof(payload)='object'),
    answers jsonb not null default '{}'::jsonb check (jsonb_typeof(answers)='object'),
    position integer not null default 0 check (position >= 0),
    grade smallint check (grade between 0 and 100),
    revision integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index exam_sessions_v8_by_user on public.exam_sessions_v8(owner,updated_at desc);
alter table public.exam_sessions_v8 enable row level security;
revoke all on public.exam_sessions_v8 from public,anon,authenticated;
grant select,insert,delete on public.exam_sessions_v8 to authenticated;
grant update(answers,position,grade,revision,updated_at) on public.exam_sessions_v8 to authenticated;
create policy own_sessions_v8 on public.exam_sessions_v8 for all to authenticated
using ((select auth.uid())=owner) with check ((select auth.uid())=owner);
commit;
