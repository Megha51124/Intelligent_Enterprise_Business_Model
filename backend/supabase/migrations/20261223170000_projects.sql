-- Projects. Owner: Liza.
begin;

create table public.projects (
    id               uuid primary key default gen_random_uuid(),
    organization_id  uuid not null references public.organizations (id) on delete cascade,
    name             text not null check (char_length(btrim(name)) between 2 and 120),
    description      text check (char_length(description) <= 2000),
    status           text not null default 'planned'
                     check (status in ('planned', 'active', 'on_hold', 'completed', 'cancelled')),
    start_date       date not null default current_date,
    deadline         date not null,
    completed_at     timestamptz,
    created_at       timestamptz not null default now(),
    updated_at       timestamptz not null default now(),
    check (deadline >= start_date),
    -- Lets tasks use a two-column foreign key (project_id, organization_id).
    unique (id, organization_id)
);
create unique index projects_org_name_key
    on public.projects (organization_id, lower(btrim(name)));

-- Sets updated_at and completed_at; clients have no grant on either column.
create function public.set_project_timestamps() returns trigger
language plpgsql set search_path = ''
as $$
begin
    new.updated_at := now();
    if new.status <> 'completed' then
        new.completed_at := null;
    elsif tg_op = 'INSERT' then
        new.completed_at := now();
    elsif old.status <> 'completed' then
        new.completed_at := now();
    else
        new.completed_at := old.completed_at;
    end if;
    return new;
end
$$;

create trigger projects_timestamps
    before insert or update on public.projects
    for each row execute function public.set_project_timestamps();

revoke all on public.projects from anon, authenticated;
grant select, delete on public.projects to authenticated;
grant insert (organization_id, name, description, status, start_date, deadline)
    on public.projects to authenticated;
grant update (name, description, status, start_date, deadline)
    on public.projects to authenticated;

alter table public.projects enable row level security;

create policy projects_select on public.projects for select to authenticated
    using (organization_id = public.current_org_id());

create policy projects_insert on public.projects for insert to authenticated
    with check (organization_id = public.current_org_id()
                and public.current_role_name() in ('admin', 'manager'));

create policy projects_update on public.projects for update to authenticated
    using (organization_id = public.current_org_id()
           and public.current_role_name() in ('admin', 'manager'))
    with check (organization_id = public.current_org_id()
                and public.current_role_name() in ('admin', 'manager'));

create policy projects_delete on public.projects for delete to authenticated
    using (organization_id = public.current_org_id()
           and public.current_role_name() = 'admin');

commit;
