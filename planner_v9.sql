begin;
create table if not exists public.exam_planner_v9 (
 owner uuid not null references auth.users(id) on delete cascade,
 slot text not null,
 data jsonb not null,
 primary key(owner,slot)
);
alter table public.exam_planner_v9 enable row level security;
revoke all on public.exam_planner_v9 from public, anon, authenticated;
grant select,insert,update,delete on public.exam_planner_v9 to authenticated;
drop policy if exists own_planner on public.exam_planner_v9;
create policy own_planner on public.exam_planner_v9 for all to authenticated
using ((select auth.uid())=owner) with check ((select auth.uid())=owner);
commit;
