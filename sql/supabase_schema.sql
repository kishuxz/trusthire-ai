create extension if not exists pgcrypto;

create table if not exists users (
  id uuid primary key default gen_random_uuid(),
  email text unique not null,
  role text not null check (role in ('seeker', 'recruiter')),
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  github_url text,
  portfolio_url text,
  headline text,
  bio text,
  location text,
  skills text[],
  job_type text check (job_type in ('full-time', 'contract', 'both')),
  remote_preference text check (remote_preference in ('yes', 'no', 'flexible')),
  salary_min integer,
  salary_max integer,
  open_to_work boolean default false,
  last_synced_at timestamptz,
  sync_status text default 'never',
  github_connected boolean default false,
  portfolio_connected boolean default false,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists profile_chunks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  project_name text,
  description text,
  tech_stack text[],
  skills_demonstrated text[],
  impact_metrics text,
  problem_solved text,
  source text check (source in ('github', 'portfolio', 'resume', 'manual')),
  qdrant_id text unique,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists companies (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  website text,
  domain text,
  industry text,
  size text,
  verified boolean default false,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists jobs (
  id uuid primary key default gen_random_uuid(),
  company_id uuid references companies(id),
  posted_by uuid references users(id),
  title text not null,
  description text not null,
  required_skills text[],
  preferred_skills text[],
  ats_keywords text[],
  location text,
  remote boolean default false,
  employment_type text,
  seniority text,
  salary_min integer,
  salary_max integer,
  status text check (status in ('draft', 'active', 'paused', 'closed')) default 'active',
  bias_flags jsonb,
  match_status text default 'pending',
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists matches (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null references jobs(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  overall_score integer,
  final_score integer,
  band text check (band in ('top', 'strong', 'moderate', 'low')),
  skill_evidence jsonb,
  gaps jsonb,
  bias_risk text check (bias_risk in ('low', 'medium', 'high')),
  bias_penalty integer default 0,
  explainability_cards jsonb,
  skill_gap_roadmap text,
  hire_recommendation text,
  created_at timestamptz default now(),
  updated_at timestamptz default now(),
  unique(job_id, user_id)
);

create table if not exists applications (
  id uuid primary key default gen_random_uuid(),
  match_id uuid references matches(id),
  job_id uuid references jobs(id),
  user_id uuid references users(id),
  status text check (status in ('shortlisted', 'interview', 'offer', 'rejected')) default 'shortlisted',
  recruiter_notes text,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create index if not exists idx_profiles_user_id on profiles(user_id);
create index if not exists idx_profile_chunks_user_id on profile_chunks(user_id);
create index if not exists idx_jobs_company_id on jobs(company_id);
create index if not exists idx_matches_job_id on matches(job_id);
create index if not exists idx_matches_user_id on matches(user_id);

create or replace function update_updated_at_column()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

do $$
declare
  t text;
begin
  for t in select unnest(array[
    'users', 'profiles', 'profile_chunks', 'companies', 'jobs', 'matches', 'applications'
  ])
  loop
    execute format('drop trigger if exists trg_%s_updated_at on %I', t, t);
    execute format(
      'create trigger trg_%s_updated_at before update on %I for each row execute function update_updated_at_column()',
      t, t
    );
  end loop;
end $$;

alter table users enable row level security;
alter table profiles enable row level security;
alter table profile_chunks enable row level security;
alter table companies enable row level security;
alter table jobs enable row level security;
alter table matches enable row level security;
alter table applications enable row level security;

create policy users_self_rw on users
  using (auth.uid() = id)
  with check (auth.uid() = id);

create policy profiles_self_rw on profiles
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy chunks_self_rw on profile_chunks
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy jobs_recruiter_rw on jobs
  using (auth.uid() = posted_by)
  with check (auth.uid() = posted_by);

create policy matches_seeker_read on matches
  for select using (auth.uid() = user_id);

create policy matches_recruiter_read on matches
  for select using (
    exists (
      select 1 from jobs j
      where j.id = matches.job_id
      and j.posted_by = auth.uid()
    )
  );

create policy matches_recruiter_write on matches
  for all using (
    exists (
      select 1 from jobs j
      where j.id = matches.job_id
      and j.posted_by = auth.uid()
    )
  )
  with check (
    exists (
      select 1 from jobs j
      where j.id = matches.job_id
      and j.posted_by = auth.uid()
    )
  );

create policy applications_recruiter_rw on applications
  using (
    exists (
      select 1 from jobs j
      where j.id = applications.job_id
      and j.posted_by = auth.uid()
    )
  )
  with check (
    exists (
      select 1 from jobs j
      where j.id = applications.job_id
      and j.posted_by = auth.uid()
    )
  );

create policy applications_seeker_read on applications
  for select using (auth.uid() = user_id);
