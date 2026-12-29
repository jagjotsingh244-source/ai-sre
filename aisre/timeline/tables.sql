-- The tables. Safe to run again: what's already there stays as it is.
create table if not exists cases (
    number        bigint generated always as identity primary key,
    -- The rule that makes the same alarm the same case: this fingerprint can be there only once.
    fingerprint   text not null unique,
    alarm         jsonb not null,
    state         text not null default 'waiting',
    created_at    timestamptz not null default now(),
    frozen_at     timestamptz,
    live_version  text
);

create table if not exists steps (
    case_number  bigint not null references cases,
    number       int not null,
    kind         text not null,
    at           timestamptz not null default now(),
    seconds      double precision not null,
    tokens       int not null,
    usd          double precision not null,
    primary key (case_number, number)
);

-- Step 3: what a step says, and which receipt it made. Steps from before that stay empty here.
alter table steps add column if not exists text text;
alter table steps add column if not exists receipt int;

-- Receipts, causes and reports, each as its filled-in form.
create table if not exists papers (
    case_number  bigint not null references cases,
    kind         text not null,
    number       int not null,
    form         jsonb not null,
    primary key (case_number, kind, number)
);

-- Step 12: whether a change helped.
-- Step 11: each yes and no to a fix, and what the Dispatcher did.
-- Step 10: the fix that was tried on a copy.
-- Step 9: what the AI filled in, so a question that was answered is never asked again. And every text the gate judged.
alter table papers drop constraint if exists papers_kind_check;
alter table papers add constraint papers_kind_check check (kind in ('receipt', 'cause', 'report', 'answer', 'judged', 'fix', 'decision', 'recovery'));

-- When a case that waits for the AI tries again.
alter table cases add column if not exists wake_at timestamptz;

-- Step 13: the server that got the alarm. Only that one works on it. Cases from before have no name, and nobody takes them.
alter table cases add column if not exists server text;

-- Questions that are out right now, with the most they can cost. The real cost replaces them. After a crash they're still here.
create table if not exists open_questions (
    number       bigint generated always as identity primary key,
    case_number  bigint not null references cases,
    at           timestamptz not null default now(),
    tokens       int not null,
    usd          double precision not null,
    small        boolean not null  -- a question to the gate's small AI, which isn't one of the 15 calls
);

-- Step 13: what the owner said about a finished case, and the hint a case started with. It has its own table, because an older version
-- of the app writes its own list of kinds into the table papers when it starts, and would then refuse new ones.
create table if not exists memory (
    number       bigint generated always as identity primary key,
    case_number  bigint not null references cases,
    kind         text not null check (kind in ('answer', 'hint')),
    form         jsonb not null,
    past         jsonb  -- what's remembered because of this answer. Empty if it's nothing
);

-- Step 14: alarms that joined a case. One that the case looked at stands in its alarm too. The same alarm can be there only once.
create table if not exists joined (
    number       bigint generated always as identity primary key,
    case_number  bigint not null references cases,
    fingerprint  text not null unique,
    alert        jsonb not null,
    why          text not null,
    late         boolean not null,
    own_case     bigint references cases
);

create or replace function only_add() returns trigger language plpgsql as
$$ begin raise exception 'Rows in % can only be added, never changed or deleted', tg_table_name; end $$;

create or replace trigger only_add before update or delete or truncate on steps execute function only_add();
create or replace trigger only_add before update or delete or truncate on papers execute function only_add();
create or replace trigger only_add before update or delete or truncate on memory execute function only_add();
