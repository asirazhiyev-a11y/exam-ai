-- EXAM.AI V15: cloud Telegram bridge, phase 1
-- Run once in the EXISTING EXAM.AI Supabase project (SQL Editor).
-- Additive and transactional; existing exam_* tables are not modified.
-- Do not add exam_tg_private to the Data API exposed schemas.
begin;
-- Fail before changes if the existing planner schema does not match V14.
select slot,data->'title' from public.exam_planner_v9
 where owner = null::uuid and false limit 0;

create schema if not exists exam_tg_private;
revoke all on schema exam_tg_private from public, anon, authenticated;

create table if not exists exam_tg_private.bridge_secret (
    singleton boolean primary key default true check (singleton),
    secret_hash bytea not null check (octet_length(secret_hash) = 32)
);
create table if not exists exam_tg_private.codes (
    chat bigint primary key check (chat > 0),
    digest bytea not null unique check (octet_length(digest) = 32),
    expires_at timestamptz not null
);
create table if not exists exam_tg_private.links (
    owner uuid primary key references auth.users(id) on delete cascade,
    chat bigint not null unique check (chat > 0),
    link_id uuid not null unique default gen_random_uuid(),
    linked_at timestamptz not null default now(),
    sent_day date
);
alter table exam_tg_private.bridge_secret enable row level security;
alter table exam_tg_private.codes enable row level security;
alter table exam_tg_private.links enable row level security;
revoke all on all tables in schema exam_tg_private from public, anon, authenticated;

-- A logged-in website user can manage ONLY their own link.
-- Owner is derived from the signed Supabase session, never a caller argument.
create or replace function exam_tg_private.site_action(p_action text, p_code text)
returns jsonb
language plpgsql security definer set search_path = ''
as $fn$
declare
    uid uuid := auth.uid();
    v_chat bigint;
    v_link uuid;
begin
    if uid is null then raise exception 'Authentication required' using errcode = '42501'; end if;
    case p_action
        when 'status' then
            select link_id into v_link from exam_tg_private.links where owner = uid;
            return jsonb_build_object('linked', v_link is not null);
        when 'unlink' then
            delete from exam_tg_private.links where owner = uid;
            return jsonb_build_object('linked', false);
        when 'link' then
            if p_code is null or p_code !~ '^[0-9a-f]{20}$' then
                return jsonb_build_object('linked', false);
            end if;
            select chat into v_chat from exam_tg_private.codes
              where digest = sha256(convert_to(p_code,'UTF8')) and expires_at > now()
              for update;
            if v_chat is null then return jsonb_build_object('linked', false); end if;
            insert into exam_tg_private.links(owner, chat) values (uid, v_chat)
              on conflict do nothing returning link_id into v_link;
            if v_link is null then return jsonb_build_object('linked', false); end if;
            delete from exam_tg_private.codes where chat = v_chat;
            return jsonb_build_object('linked', true);
        else
            raise exception 'Unknown website action';
    end case;
end;
$fn$;
revoke all on function exam_tg_private.site_action(text,text) from public, anon, authenticated;
grant usage on schema exam_tg_private to anon, authenticated;
grant execute on function exam_tg_private.site_action(text,text) to authenticated;

-- Public RPC wrapper executes with caller privileges; private implementation
-- checks authentication and limits row access to the caller's owner.
create or replace function public.exam_tg_site(p_action text, p_code text default null)
returns jsonb
language sql security invoker set search_path = ''
as $fn$ select exam_tg_private.site_action(p_action, p_code); $fn$;
revoke all on function public.exam_tg_site(text,text) from public, anon, authenticated;
grant execute on function public.exam_tg_site(text,text) to authenticated;

-- Bot-only RPC: dedicated high-entropy secret (hash stored in private schema).
-- Does not accept owner IDs or arbitrary table names.
create or replace function exam_tg_private.bot_action(
    p_secret text, p_action text, p_chat bigint, p_code text, p_link uuid
)
returns jsonb
language plpgsql security definer set search_path = ''
as $fn$
declare
    v_owner uuid;
    v_link uuid;
    v_rows jsonb;
    v_today date := (now() at time zone 'Asia/Almaty')::date;
begin
    if p_secret is null or p_secret !~ '^[0-9a-f]{64}$' or not exists (
        select 1 from exam_tg_private.bridge_secret
        where singleton and secret_hash = sha256(convert_to(p_secret,'UTF8'))
    ) then
        raise exception 'Bridge authentication failed' using errcode = '42501';
    end if;
    if p_action = 'ping' then return jsonb_build_object('ok', true); end if;
    if p_action = 'daily' then
        select coalesce(jsonb_agg(jsonb_build_object('chat', chat, 'link_id', link_id)), '[]'::jsonb)
          into v_rows from exam_tg_private.links where sent_day is distinct from v_today;
        return v_rows;
    end if;
    if p_chat is null or p_chat <= 0 then raise exception 'Invalid private chat'; end if;
    if p_action = 'issue' then
        if p_code is null or p_code !~ '^[0-9a-f]{20}$' then raise exception 'Invalid code'; end if;
        delete from exam_tg_private.codes where expires_at <= now();
        if exists (select 1 from exam_tg_private.links where chat = p_chat) then
            return jsonb_build_object('issued', false);
        end if;
        insert into exam_tg_private.codes(chat,digest,expires_at)
          values (p_chat,sha256(convert_to(p_code,'UTF8')),now()+interval '10 minutes')
          on conflict (chat) do update set digest=excluded.digest, expires_at=excluded.expires_at;
        return jsonb_build_object('issued', true);
    end if;
    if p_action = 'unlink' then
        delete from exam_tg_private.codes where chat = p_chat;
        delete from exam_tg_private.links where chat = p_chat;
        return jsonb_build_object('linked', false);
    end if;
    select owner,link_id into v_owner,v_link from exam_tg_private.links where chat = p_chat;
    if v_owner is null then return jsonb_build_object('linked', false); end if;
    if p_action = 'status' then
        return jsonb_build_object('linked', true, 'link_id', v_link);
    elsif p_action = 'sent' then
        update exam_tg_private.links set sent_day = v_today where chat = p_chat and link_id = p_link;
        return jsonb_build_object('ok', found);
    elsif p_action = 'get' then
        -- Only titles, dates and study tasks from the linked user's planner.
        -- No emails, passwords, profile pictures, raw documents or credentials.
        select coalesce(jsonb_object_agg(slot,
            case
                when slot like 'sub:%' then jsonb_build_object('title', data->'title')
                when slot like 'exam:%' then jsonb_build_object('day', data->'day', 'title', data->'title')
                when slot = 'schedule13' then jsonb_build_object('id', data->'id', 'tasks', data->'tasks')
                else data
            end),'{}'::jsonb)
        into v_rows
        from public.exam_planner_v9
        where owner = v_owner and (slot like 'sub:%' or slot like 'exam:%'
             or slot = 'schedule13' or slot like 'done13:%');
        return jsonb_build_object('linked', true,'link_id',v_link,'rows',v_rows);
    else
        raise exception 'Unknown bot action';
    end if;
end;
$fn$;
revoke all on function exam_tg_private.bot_action(text,text,bigint,text,uuid) from public, anon, authenticated;
grant execute on function exam_tg_private.bot_action(text,text,bigint,text,uuid) to anon;

create or replace function public.exam_tg_bot(
    p_secret text, p_action text, p_chat bigint default null,
    p_code text default null, p_link uuid default null
)
returns jsonb
language sql security invoker set search_path = ''
as $fn$ select exam_tg_private.bot_action(p_secret,p_action,p_chat,p_code,p_link); $fn$;
revoke all on function public.exam_tg_bot(text,text,bigint,text,uuid) from public, anon, authenticated;
grant execute on function public.exam_tg_bot(text,text,bigint,text,uuid) to anon;

notify pgrst, 'reload schema';
commit;
-- No bridge secret has been created yet. Bot RPC remains locked.
-- Verify without revealing any secret:
select
    to_regclass('exam_tg_private.links') is not null as cloud_links_ready,
    to_regclass('exam_tg_private.codes') is not null as linking_codes_ready,
    to_regprocedure('public.exam_tg_site(text,text)') is not null as website_rpc_ready,
    to_regprocedure('public.exam_tg_bot(text,text,bigint,text,uuid)') is not null as bot_rpc_ready;
