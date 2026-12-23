-- Project ML risk profiles. Owner: Liza.

begin;

create table public.project_risk_profiles (

    project_id uuid primary key,

    organization_id uuid not null
        references public.organizations(id)
        on delete cascade,

    project_type text not null
        check (
            project_type in (
                'IT',
                'Construction',
                'R&D',
                'Manufacturing',
                'Marketing',
                'Healthcare'
            )
        ),

    team_size integer not null
        check (team_size between 2 and 50),

    estimated_timeline_months integer not null
        check (estimated_timeline_months between 2 and 36),

    complexity_score numeric not null
        check (complexity_score between 1.62 and 10),

    methodology_used text not null
        check (
            methodology_used in (
                'Waterfall',
                'Kanban',
                'Agile',
                'Scrum',
                'Hybrid'
            )
        ),

    team_experience_level text not null
        check (
            team_experience_level in (
                'Senior',
                'Mixed',
                'Junior',
                'Expert'
            )
        ),

    external_dependencies_count integer not null
        check (
            external_dependencies_count between 0 and 7
        ),

    requirement_stability text not null
        check (
            requirement_stability in (
                'Moderate',
                'Stable',
                'Volatile'
            )
        ),

    priority_level text not null
        check (
            priority_level in (
                'Medium',
                'Low',
                'High',
                'Critical'
            )
        ),

    project_budget_usd numeric not null
        check (
            project_budget_usd
            between 159355.55 and 3768354.37
        ),

    created_at timestamptz not null default now(),

    updated_at timestamptz not null default now(),

    foreign key (project_id, organization_id)
        references public.projects(id, organization_id)
        on delete cascade
);


create index project_risk_profiles_org_idx
    on public.project_risk_profiles(organization_id);


-- Maintain timestamps automatically.

create function public.set_risk_profile_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin

    new.updated_at := now();

    return new;

end;
$$;


create trigger risk_profile_updated_at
before update on public.project_risk_profiles
for each row
execute function public.set_risk_profile_updated_at();


-- Explicit privileges.

revoke all
on public.project_risk_profiles
from anon, authenticated;


grant select
on public.project_risk_profiles
to authenticated;


grant insert (
    project_id,
    organization_id,
    project_type,
    team_size,
    estimated_timeline_months,
    complexity_score,
    methodology_used,
    team_experience_level,
    external_dependencies_count,
    requirement_stability,
    priority_level,
    project_budget_usd
)
on public.project_risk_profiles
to authenticated;


grant update (
    project_type,
    team_size,
    estimated_timeline_months,
    complexity_score,
    methodology_used,
    team_experience_level,
    external_dependencies_count,
    requirement_stability,
    priority_level,
    project_budget_usd
)
on public.project_risk_profiles
to authenticated;


-- Row Level Security.

alter table public.project_risk_profiles
enable row level security;


create policy risk_profiles_select
on public.project_risk_profiles
for select
to authenticated
using (
    organization_id = public.current_org_id()
    and public.current_role_name() in ('admin', 'manager')
);


create policy risk_profiles_insert
on public.project_risk_profiles
for insert
to authenticated
with check (
    organization_id = public.current_org_id()
    and public.current_role_name() in ('admin', 'manager')
);


create policy risk_profiles_update
on public.project_risk_profiles
for update
to authenticated
using (
    organization_id = public.current_org_id()
    and public.current_role_name() in ('admin', 'manager')
)
with check (
    organization_id = public.current_org_id()
    and public.current_role_name() in ('admin', 'manager')
);


commit;