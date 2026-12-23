
-- Module 3: Organisation membership and security
-- Owner: Megha

begin;

-- 1. Only active employees have an organisation context.

create or replace function public.current_org_id()
returns uuid
language sql
stable
security definer
set search_path = ''
as $$
    select m.organization_id
    from public.memberships m
    join public.employees e
        on e.user_id = m.user_id
        and e.organization_id = m.organization_id
    where m.user_id = auth.uid()
      and e.is_active = true;
$$;


-- 2. Only active employees have role permissions.

create or replace function public.current_role_name()
returns text
language sql
stable
security definer
set search_path = ''
as $$
    select m.role
    from public.memberships m
    join public.employees e
        on e.user_id = m.user_id
        and e.organization_id = m.organization_id
    where m.user_id = auth.uid()
      and e.is_active = true;
$$;


-- Allow users to read their own employee record.
-- This lets FastAPI explicitly detect deactivated accounts.

create policy employees_select_own
on public.employees
for select
to authenticated
using (user_id = auth.uid());


-- Prevent employees from being deleted directly.
-- Activation changes must use the controlled function below.

revoke delete on public.employees from authenticated;

revoke update (is_active)
on public.employees
from authenticated;


-- Prevent direct creation of login-linked employee profiles.
-- Membership creation must use the controlled function.

revoke insert on public.employees from authenticated;

grant insert (
    organization_id,
    department_id,
    full_name
)
on public.employees
to authenticated;


-- 3. Add a registered user to the organisation.

create function public.add_organization_member(
    p_user_id uuid,
    p_full_name text,
    p_role text
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_org_id uuid;
    v_employee_id uuid;
begin
    if public.current_role_name()
        is distinct from 'admin' then
        raise exception 'Administrator access required'
            using errcode = '42501';
    end if;

    v_org_id := public.current_org_id();

    if p_role is null
        or p_role not in ('manager', 'employee') then
        raise exception 'Invalid member role'
            using errcode = '22023';
    end if;

    insert into public.memberships (
        user_id,
        organization_id,
        role
    )
    values (
        p_user_id,
        v_org_id,
        p_role
    );

    insert into public.employees (
        organization_id,
        user_id,
        full_name
    )
    values (
        v_org_id,
        p_user_id,
        btrim(p_full_name)
    )
    returning id into v_employee_id;

    return v_employee_id;
end;
$$;


-- 4. Change a member's role.

create function public.update_member_role(
    p_user_id uuid,
    p_role text
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_user_id uuid;
begin
    if public.current_role_name()
        is distinct from 'admin' then
        raise exception 'Administrator access required'
            using errcode = '42501';
    end if;

    if p_role is null
        or p_role not in ('manager', 'employee') then
        raise exception 'Invalid member role'
            using errcode = '22023';
    end if;

    update public.memberships
    set role = p_role
    where user_id = p_user_id
      and organization_id = public.current_org_id()
      and role <> 'admin'
    returning user_id into v_user_id;

    if not found then
        raise exception 'Member cannot be updated'
            using errcode = 'P0002';
    end if;

    return v_user_id;
end;
$$;


-- 5. Activate or deactivate a member.

create function public.set_member_active(
    p_user_id uuid,
    p_is_active boolean
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_employee_id uuid;
begin
    if public.current_role_name()
        is distinct from 'admin' then
        raise exception 'Administrator access required'
            using errcode = '42501';
    end if;

    if p_is_active is null then
        raise exception 'Activation status is required'
            using errcode = '22023';
    end if;

    update public.employees e
    set is_active = p_is_active
    from public.memberships m
    where e.user_id = m.user_id
      and e.organization_id = m.organization_id
      and m.user_id = p_user_id
      and m.organization_id = public.current_org_id()
      and m.role <> 'admin'
    returning e.id into v_employee_id;

    if not found then
        raise exception 'Member cannot be updated'
            using errcode = 'P0002';
    end if;

    return v_employee_id;
end;
$$;


-- 6. Restrict execution permissions.

revoke execute on function
    public.add_organization_member(uuid, text, text),
    public.update_member_role(uuid, text),
    public.set_member_active(uuid, boolean)
from public, anon;

grant execute on function
    public.add_organization_member(uuid, text, text),
    public.update_member_role(uuid, text),
    public.set_member_active(uuid, boolean)
to authenticated;

commit;
