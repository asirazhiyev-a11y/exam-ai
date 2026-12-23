-- Run once in a new Supabase project.
begin;
create table public.exam_profiles (
 owner uuid primary key references auth.users(id) on delete cascade,
 details text[] not null check (cardinality(details)=4)
);
create table public.exam_scores (
 id uuid primary key,
 owner uuid not null references auth.users(id) on delete cascade,
 study_day date not null,
 material varchar(500) not null,
 mode text not null check (mode in ('Тест','Экзамен')),
 score integer not null check (score between 0 and 100),
 created_at timestamptz not null default now()
);
create index exam_owner_time on public.exam_scores(owner,created_at desc);
alter table public.exam_profiles enable row level security;
alter table public.exam_scores enable row level security;
revoke all on public.exam_profiles, public.exam_scores from public, anon, authenticated;
grant select,insert,update on public.exam_profiles to authenticated;
grant select,insert on public.exam_scores to authenticated;
create policy own_profile on public.exam_profiles for all to authenticated
 using ((select auth.uid())=owner) with check ((select auth.uid())=owner);
create policy own_results on public.exam_scores for select to authenticated using ((select auth.uid())=owner);
create policy add_result on public.exam_scores for insert to authenticated with check ((select auth.uid())=owner);
commit;
