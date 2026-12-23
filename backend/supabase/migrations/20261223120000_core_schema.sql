-- Core multi-tenant schema. Owner: Megha.
begin;

-- Tables -------------------------------------------------------------------

create table public.organizations (
    id          uuid primary key default gen_random_uuid(),
    name        text not null check (char_length(btrim(name)) between 2 and 100),
    created_at  timestamptz not null default now()
);

-- user_id is the primary key: one organisation per user.
create table public.memberships (
    user_id          uuid primary key references auth.users (id) on delete cascade,
    organization_id  uuid not null references public.organizations (id) on delete cascade,
    role             text not null check (role in ('admin', 'manager', 'employee')),
    created_at       timestamptz not null default now(),
    unique (user_id, organization_id)
);

create table public.departments (
    id               uuid primary key default gen_random_uuid(),
    organization_id  uuid not null references public.organizations (id) on delete cascade,
    name             text not null check (char_length(btrim(name)) between 2 and 80),
    created_at       timestamptz not null default now(),
    unique (id, organization_id)
);
create unique index departments_org_name_key
    on public.departments (organization_id, lower(btrim(name)));

create table public.employees (
    id               uuid primary key default gen_random_uuid(),
    organization_id  uuid not null references public.organizations (id) on delete cascade,
    user_id          uuid,
    department_id    uuid,
    full_name        text not null check (char_length(btrim(full_name)) between 2 and 120),
    is_active        boolean not null default true,
    created_at       timestamptz not null default now(),
    unique (id, organization_id),
    unique (organization_id, user_id),
    -- Two-column keys: the user and department must belong to the same organisation.
    foreign key (user_id, organization_id)
        references public.memberships (user_id, organization_id) on delete set null (user_id),
    foreign key (department_id, organization_id)
        references public.departments (id, organization_id)
);
create index employees_department_idx on public.employees (department_id);

-- Helper functions ----------------------------------------------------------
-- "security definer" lets them read memberships without triggering that
-- table's own policy, which would recurse. The empty search_path prevents
-- someone substituting a table of the same name.

create function public.current_org_id() returns uuid
language sql stable security definer set search_path = ''
as $$ select organization_id from public.memberships where user_id = auth.uid() $$;

create function public.current_role_name() returns text
language sql stable security definer set search_path = ''
as $$ select role from public.memberships where user_id = auth.uid() $$;

create function public.current_employee_id() returns uuid
language sql stable security definer set search_path = ''
as $$ select id from public.employees where user_id = auth.uid() and is_active $$;

-- The only way to create an organisation: the caller becomes its admin.
create function public.create_organization(org_name text, admin_full_name text)
returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
    new_org uuid;
begin
    if auth.uid() is null then
        raise exception 'Not authenticated' using errcode = '42501';
    end if;

    insert into public.organizations (name) values (btrim(org_name))
        returning id into new_org;
    -- Fails if the user already belongs to an organisation; all of it rolls back.
    insert into public.memberships (user_id, organization_id, role)
        values (auth.uid(), new_org, 'admin');
    insert into public.employees (organization_id, user_id, full_name)
        values (new_org, auth.uid(), btrim(admin_full_name));

    return new_org;
end
$$;

revoke execute on function
    public.current_org_id(), public.current_role_name(),
    public.current_employee_id(), public.create_organization(text, text)
    from public, anon;
grant execute on function
    public.current_org_id(), public.current_role_name(),
    public.current_employee_id(), public.create_organization(text, text)
    to authenticated;

-- Privileges: which operations a role may attempt ---------------------------

revoke all on public.organizations, public.memberships,
    public.departments, public.employees from anon, authenticated;

grant select on public.organizations, public.memberships to authenticated;
grant update (name) on public.organizations to authenticated;
grant select, insert, delete on public.departments, public.employees to authenticated;
grant update (name) on public.departments to authenticated;
grant update (department_id, full_name, is_active) on public.employees to authenticated;

-- Row Level Security: which rows those operations can touch -----------------

alter table public.organizations enable row level security;
alter table public.memberships   enable row level security;
alter table public.departments   enable row level security;
alter table public.employees     enable row level security;

create policy organizations_select on public.organizations for select to authenticated
    using (id = public.current_org_id());
create policy organizations_update on public.organizations for update to authenticated
    using (id = public.current_org_id() and public.current_role_name() = 'admin')
    with check (id = public.current_org_id());

-- No write policies: memberships change only through database functions.
create policy memberships_select on public.memberships for select to authenticated
    using (
        user_id = auth.uid()
        or (organization_id = public.current_org_id() and public.current_role_name() = 'admin')
    );

create policy departments_select on public.departments for select to authenticated
    using (organization_id = public.current_org_id());
create policy departments_admin on public.departments for all to authenticated
    using (organization_id = public.current_org_id() and public.current_role_name() = 'admin')
    with check (organization_id = public.current_org_id() and public.current_role_name() = 'admin');

create policy employees_select on public.employees for select to authenticated
    using (organization_id = public.current_org_id());
create policy employees_admin on public.employees for all to authenticated
    using (organization_id = public.current_org_id() and public.current_role_name() = 'admin')
    with check (organization_id = public.current_org_id() and public.current_role_name() = 'admin');

commit;
