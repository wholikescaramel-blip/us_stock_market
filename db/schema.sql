-- Anchorline pilot schema (Postgres / Neon). Safe to run repeatedly.

create table if not exists kv (
  key text primary key,
  value jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists sources (
  key text primary key,
  name text not null,
  kind text not null,              -- filing | press_release | newswire | macro
  prior real not null,
  alpha real not null,
  beta real not null,
  trust real not null,
  updated_at timestamptz not null default now()
);

create table if not exists source_trust_history (
  id bigserial primary key,
  source_key text not null references sources(key),
  trust real not null,
  alpha real not null,
  beta real not null,
  trade_id bigint,
  outcome text,                    -- success | failure | prior
  at timestamptz not null default now()
);

create table if not exists news_items (
  id bigserial primary key,
  source_key text not null references sources(key),
  external_id text not null,
  url text not null,
  title text not null,
  summary text,
  symbols text[] not null default '{}',
  published_at timestamptz,
  fetched_at timestamptz not null default now(),
  status text not null default 'new',   -- new | filtered | triaged_out | material | decided
  triage jsonb,
  unique (source_key, external_id)
);
create index if not exists news_items_status_idx on news_items (status, published_at desc);

create table if not exists rules (
  id bigserial primary key,
  version int not null unique,
  rules jsonb not null,
  changed jsonb,
  source text not null,            -- default | email
  email_id bigint,
  note text,
  created_at timestamptz not null default now()
);

create table if not exists decisions (
  id bigserial primary key,
  created_at timestamptz not null default now(),
  symbol text not null,
  news_ids bigint[] not null default '{}',
  primary_url text,
  source_key text,
  action text not null,            -- buy | skip | sell
  stage text not null,             -- triage | decide | risk | exit
  confidence real,
  source_trust real,
  score real,
  expected_move_pct real,
  reason text,
  skip_reason text,
  model text,
  rules_version int,
  dry_run boolean not null default false,
  trade_id bigint
);
create index if not exists decisions_created_idx on decisions (created_at desc);

create table if not exists trades (
  id bigserial primary key,
  symbol text not null,
  side text not null default 'long',
  qty numeric not null,
  status text not null,            -- pending | open | closed | cancelled
  entry_order_id text,
  entry_request_id text,
  entry_submitted_at timestamptz,
  entry_time timestamptz,
  entry_price numeric,
  take_profit numeric,
  stop_loss numeric,
  exit_deadline date,
  exit_order_id text,
  exit_time timestamptz,
  exit_price numeric,
  exit_reason text,                -- take_profit | stop_loss | time_limit | pilot_end | negative_news | rule_change | external
  pnl numeric,
  return_pct real,
  spy_entry numeric,
  spy_exit numeric,
  spy_return_pct real,
  reason text not null,
  news_urls text[] not null default '{}',
  source_key text,
  confidence real,
  score real,
  rules_version int,
  decision_id bigint,
  dry_run boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists trades_status_idx on trades (status);

create table if not exists orders (
  id bigserial primary key,
  trade_id bigint,
  alpaca_order_id text,
  request_id text,
  kind text,                       -- entry | exit | trim | protect
  symbol text,
  side text,
  qty numeric,
  payload jsonb,
  status text,
  created_at timestamptz not null default now()
);

create table if not exists api_calls (
  id bigserial primary key,
  at timestamptz not null default now(),
  method text,
  endpoint text,
  status int,
  request_id text,
  error text
);

create table if not exists equity_snapshots (
  id bigserial primary key,
  at timestamptz not null default now(),
  equity numeric not null,
  cash numeric not null,
  long_value numeric,
  spy_price numeric
);
create index if not exists equity_snapshots_at_idx on equity_snapshots (at);
alter table equity_snapshots add column if not exists positions jsonb;

create table if not exists emails (
  id bigserial primary key,
  direction text not null,         -- in | out
  message_id text unique,
  in_reply_to text,
  thread_refs text,
  from_addr text,
  to_addr text,
  subject text,
  body text,
  received_at timestamptz,
  auth_results text,
  classification jsonb,
  action text,
  status text,                     -- handled | awaiting_confirmation | confirmed | dropped | logged | sent
  proposed_changes jsonb,
  related_email_id bigint,
  created_at timestamptz not null default now()
);

create table if not exists llm_calls (
  id bigserial primary key,
  at timestamptz not null default now(),
  model text,
  purpose text,
  input_tokens int,
  output_tokens int,
  cost_usd numeric,
  ok boolean,
  error text
);

create table if not exists job_runs (
  id bigserial primary key,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  ok boolean,
  phase text,
  summary jsonb,
  error text
);

create table if not exists families (
  id serial primary key,
  slug text unique not null,
  name text not null,
  share_pct numeric not null
);

-- Pass tracking: what happened to every judged idea (bought or skipped), replayed on real prices
-- over its 3-day window with the same take-profit and stop-loss. Measurement only.
create table if not exists pass_outcomes (
  decision_id bigint primary key references decisions(id),
  symbol text not null,
  grp text not null,             -- bought | blocked | ai_skip | under_price | risk_other
  decided_at timestamptz not null,
  deadline date,
  entry_price numeric,
  ret_pct numeric,
  spy_ret_pct numeric,
  best_pct numeric,
  worst_pct numeric,
  result text,                   -- target | stop | held to deadline | still running
  final boolean not null default false,
  updated_at timestamptz not null default now()
);
create index if not exists pass_outcomes_decided on pass_outcomes (decided_at);
