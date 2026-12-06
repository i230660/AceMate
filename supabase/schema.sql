-- AceMate accounts, adult-student links and study summaries.
-- Paste into Supabase > SQL Editor > New query > Run. Safe to run once on a fresh project.
--
-- Privacy: only per-session numbers and check-in answers are stored. No camera frames,
-- landmarks or gaze samples ever leave the phone. An adult sees a student's sessions only
-- after the student accepts their link request.

-- One row per account; created automatically on sign-up with the role picked in the app
create table public.profiles (
  id uuid primary key references auth.users on delete cascade,
  role text not null check (role in ('student', 'parent', 'teacher')),
  name text not null default '',
  email text not null
);

create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, role, email)
  values (new.id, coalesce(new.raw_user_meta_data ->> 'role', 'student'), lower(new.email));
  return new;
end $$;

create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- A parent or teacher asks to follow a student; the student accepts in the app
create table public.links (
  adult_id uuid not null references public.profiles on delete cascade,
  student_id uuid not null references public.profiles on delete cascade,
  status text not null default 'pending' check (status in ('pending', 'accepted')),
  created_at timestamptz not null default now(),
  primary key (adult_id, student_id)
);

-- One finished (or left) focus-journey level or focus session
create table public.study_sessions (
  id bigint generated always as identity primary key,
  student_id uuid not null default auth.uid() references public.profiles on delete cascade,
  kind text not null check (kind in ('level', 'focus')),
  topic text,                              -- the chunk title for a level
  started_at timestamptz not null,
  minutes real not null,                   -- time actually spent
  planned_minutes real,
  completed boolean not null default false,
  watched_s real not null default 0,       -- seconds the camera focus check was running
  away_s real not null default 0,          -- of those, seconds the model judged "looking away"
  nudges int not null default 0,
  checkins jsonb not null default '[]'     -- [{ "seen": "looking-away", "said": "phone" }, ...]
);
create index on public.study_sessions (student_id, started_at desc);

-- true when the signed-in adult has an accepted link to this student
create function public.follows(student uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.links
                 where adult_id = auth.uid() and student_id = student and status = 'accepted');
$$;

-- Adults can't search the profiles table (it is private), so a request goes through this
create function public.request_link(student_email text) returns text
language plpgsql security definer set search_path = '' as $$
declare me text; sid uuid;
begin
  select role into me from public.profiles where id = auth.uid();
  if me is null or me = 'student' then return 'only parent and teacher accounts can link'; end if;
  select id into sid from public.profiles where email = lower(trim(student_email)) and role = 'student';
  if sid is null then return 'no student account with that email'; end if;
  insert into public.links (adult_id, student_id) values (auth.uid(), sid) on conflict do nothing;
  return 'ok';
end $$;

alter table public.profiles enable row level security;
alter table public.links enable row level security;
alter table public.study_sessions enable row level security;

-- profiles: yourself, and the people you are linked with (so names show on requests)
create policy "own or linked profile" on public.profiles for select using (
  id = auth.uid() or exists (select 1 from public.links l
    where (l.adult_id = auth.uid() and l.student_id = profiles.id)
       or (l.student_id = auth.uid() and l.adult_id = profiles.id)));
create policy "update own profile" on public.profiles for update using (id = auth.uid());
revoke update on public.profiles from authenticated;
grant update (name) on public.profiles to authenticated;   -- the role can't be changed later

-- links: both sides see them; only the student accepts; either side can remove
create policy "see own links" on public.links for select
  using (adult_id = auth.uid() or student_id = auth.uid());
create policy "student accepts" on public.links for update
  using (student_id = auth.uid()) with check (student_id = auth.uid());
revoke update on public.links from authenticated;
grant update (status) on public.links to authenticated;
create policy "either side removes" on public.links for delete
  using (adult_id = auth.uid() or student_id = auth.uid());

-- sessions: the student writes their own; accepted adults read them
create policy "student writes own" on public.study_sessions for insert
  with check (student_id = auth.uid());
create policy "student or follower reads" on public.study_sessions for select
  using (student_id = auth.uid() or public.follows(student_id));

-- ---------------------------------------------------------------------------------------------
-- Added for "Continue with Google". If you already ran the part above, run only from here.
-- A Google sign-up can't carry the role picked in the app, so the account starts as a student
-- and may switch role once, while it is still new (no name saved yet).
create or replace function public.set_role_once(new_role text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if new_role not in ('student', 'parent', 'teacher') then raise exception 'unknown role'; end if;
  update public.profiles set role = new_role where id = auth.uid() and name = '';
end $$;

-- ---------------------------------------------------------------------------------------------
-- Table access for signed-in users. Newer Supabase projects don't grant this automatically
-- ("permission denied for table profiles"). If you already ran the parts above, run only this.
-- Row level security above still decides WHICH rows each account sees; this only allows the
-- operations at all. Nothing is granted to signed-out (anon) users.
grant usage on schema public to authenticated;
grant select on public.profiles to authenticated;
grant update (name) on public.profiles to authenticated;
grant select, delete on public.links to authenticated;
grant update (status) on public.links to authenticated;
grant select, insert on public.study_sessions to authenticated;
grant execute on function public.request_link(text), public.set_role_once(text), public.follows(uuid) to authenticated;

-- ---------------------------------------------------------------------------------------------
-- Study behaviour per level: pauses, paused seconds, times the full text/example was reopened,
-- and whether it was resumed from saved progress. Run this once; until then the app saves
-- sessions without it.
alter table public.study_sessions add column if not exists behaviour jsonb;
