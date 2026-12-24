-- Module 5: Task management. Owner: Liza.

begin;

create table public.tasks (
    id uuid primary key default gen_random_uuid(),

    organization_id uuid not null
        references public.organizations(id) on delete cascade,

    project_id uuid not null,

    title text not null
        check (char_length(btrim(title)) between 2 and 150),

    description text
        check (char_length(description) <= 2000),

    assigned_to uuid,

    priority text not null default 'medium'
        check (priority in ('low', 'medium', 'high', 'urgent')),

    status text not null default 'todo'
        check (status in ('todo', 'in_progress', 'blocked', 'completed')),

    deadline date not null,

    completed_at timestamptz,

    created_at timestamptz not null default now(),

    updated_at timestamptz not null default now(),

    foreign key (project_id, organization_id)
        references public.projects(id, organization_id)
        on delete cascade,

    foreign key (assigned_to, organization_id)
        references public.employees(id, organization_id)
        on delete set null (assigned_to)
);


-- Indexes

create index tasks_org_project_idx
    on public.tasks (organization_id, project_id);

create index tasks_org_assignee_idx
    on public.tasks (organization_id, assigned_to);

create index tasks_org_status_idx
    on public.tasks (organization_id, status);

create index tasks_org_deadline_idx
    on public.tasks (organization_id, deadline);


-- Security and automatic timestamps

create function public.set_task_fields()
returns trigger
language plpgsql
set search_path = ''
as $$
begin

    if tg_op = 'UPDATE' then

        if public.current_role_name() = 'employee' then

            if old.assigned_to is distinct from public.current_employee_id()
                or new.title is distinct from old.title
                or new.description is distinct from old.description
                or new.assigned_to is distinct from old.assigned_to
                or new.priority is distinct from old.priority
                or new.deadline is distinct from old.deadline
                or new.project_id is distinct from old.project_id
                or new.organization_id is distinct from old.organization_id

            then
                raise exception
                    'Employees may only change their own task status'
                    using errcode = '42501';
            end if;

        end if;

    end if;


    -- Validate employee assignments.

    if new.assigned_to is not null then

        if tg_op = 'INSERT' then

            if not exists (
                select 1
                from public.employees e
                where e.id = new.assigned_to
                  and e.organization_id = new.organization_id
                  and e.is_active = true
            ) then
                raise exception 'Invalid or inactive employee'
                    using errcode = '23514';
            end if;

        elsif new.assigned_to is distinct from old.assigned_to then

            if not exists (
                select 1
                from public.employees e
                where e.id = new.assigned_to
                  and e.organization_id = new.organization_id
                  and e.is_active = true
            ) then
                raise exception 'Invalid or inactive employee'
                    using errcode = '23514';
            end if;

        end if;

    end if;


    -- Automatically maintain timestamps.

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

end;
$$;


create trigger tasks_fields_trigger
before insert or update on public.tasks
for each row
execute function public.set_task_fields();


-- Database privileges

revoke all on public.tasks from anon, authenticated;

grant select, delete on public.tasks to authenticated;

grant insert (
    organization_id,
    project_id,
    title,
    description,
    assigned_to,
    priority,
    status,
    deadline
)
on public.tasks to authenticated;

grant update (
    title,
    description,
    assigned_to,
    priority,
    status,
    deadline
)
on public.tasks to authenticated;


-- Row Level Security

alter table public.tasks enable row level security;


-- Read tasks within the organisation.

create policy tasks_select
on public.tasks
for select
to authenticated
using (
    organization_id = public.current_org_id()
);


-- Admins and managers can create tasks.

create policy tasks_insert
on public.tasks
for insert
to authenticated
with check (
    organization_id = public.current_org_id()
    and public.current_role_name() in ('admin', 'manager')
);


-- Update permissions.

create policy tasks_update
on public.tasks
for update
to authenticated
using (
    organization_id = public.current_org_id()
    and (
        public.current_role_name() in ('admin', 'manager')
        or (
            public.current_role_name() = 'employee'
            and assigned_to = public.current_employee_id()
        )
    )
)
with check (
    organization_id = public.current_org_id()
    and (
        public.current_role_name() in ('admin', 'manager')
        or (
            public.current_role_name() = 'employee'
            and assigned_to = public.current_employee_id()
        )
    )
);


-- Only admins can delete tasks.

create policy tasks_delete
on public.tasks
for delete
to authenticated
using (
    organization_id = public.current_org_id()
    and public.current_role_name() = 'admin'
);

commit;