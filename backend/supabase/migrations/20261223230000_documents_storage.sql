-- Module 5: private document management. Owner: Megha.
-- Run once, after 20261223160000_membership_management.sql.

begin;

-- 1. Private bucket. Supabase itself enforces the size and type limits, even
--    for someone who skips our API.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('documents', 'documents', false, 10485760,
        array['application/pdf', 'text/plain']);

-- 2. Metadata, one row per file.
create table public.documents (
    id               uuid primary key default gen_random_uuid(),
    organization_id  uuid not null references public.organizations (id) on delete cascade,
    uploaded_by      uuid not null,
    file_name        text not null check (char_length(btrim(file_name)) between 1 and 255),
    storage_path     text not null unique,
    mime_type        text not null check (mime_type in ('application/pdf', 'text/plain')),
    size_bytes       bigint not null check (size_bytes between 1 and 10485760),
    status           text not null default 'uploading'
                     check (status in ('uploading', 'ready', 'deleting')),
    index_status     text not null default 'pending'
                     check (index_status in ('pending', 'processing', 'indexed', 'failed')),
    created_at       timestamptz not null default now(),
    unique (id, organization_id),
    foreign key (uploaded_by, organization_id)
        references public.employees (id, organization_id),
    -- The path is always <organisation>/<document>.<ext>, never a user's file name.
    check (storage_path = organization_id::text || '/' || id::text ||
           case mime_type when 'application/pdf' then '.pdf' else '.txt' end)
);
create index documents_org_created_idx
    on public.documents (organization_id, created_at desc);

-- 3. Which operations logged-in users may attempt.
revoke all on public.documents from anon, authenticated;
grant select, insert, delete on public.documents to authenticated;
grant update (status, index_status) on public.documents to authenticated;

-- 4. Which rows they can touch.
alter table public.documents enable row level security;

create policy documents_select on public.documents for select to authenticated
    using (organization_id = public.current_org_id()
           and (status = 'ready' or public.current_role_name() in ('admin', 'manager')));

create policy documents_insert on public.documents for insert to authenticated
    with check (organization_id = public.current_org_id()
                and public.current_role_name() in ('admin', 'manager')
                and uploaded_by = public.current_employee_id()
                and status = 'uploading'
                and index_status = 'pending');

create policy documents_update on public.documents for update to authenticated
    using (organization_id = public.current_org_id()
           and public.current_role_name() in ('admin', 'manager'))
    with check (organization_id = public.current_org_id()
                and public.current_role_name() in ('admin', 'manager'));

create policy documents_delete on public.documents for delete to authenticated
    using (organization_id = public.current_org_id()
           and public.current_role_name() in ('admin', 'manager'));

-- 5. The files. storage.objects already has RLS enabled by Supabase.
--    There is deliberately no update policy: files cannot be overwritten.

-- Members read ready documents. Admins and managers also see other files in
-- their folder, which uploading and deleting need.
create policy documents_objects_select on storage.objects for select to authenticated
    using (
        bucket_id = 'documents'
        and (storage.foldername(name))[1] = public.current_org_id()::text
        and (
            public.current_role_name() in ('admin', 'manager')
            or exists (select 1 from public.documents d
                       where d.storage_path = objects.name and d.status = 'ready')
        )
    );

-- A file may be uploaded only if its metadata row is waiting for it.
create policy documents_objects_insert on storage.objects for insert to authenticated
    with check (
        bucket_id = 'documents'
        and (storage.foldername(name))[1] = public.current_org_id()::text
        and public.current_role_name() in ('admin', 'manager')
        and exists (select 1 from public.documents d
                    where d.storage_path = objects.name and d.status = 'uploading')
    );

create policy documents_objects_delete on storage.objects for delete to authenticated
    using (
        bucket_id = 'documents'
        and (storage.foldername(name))[1] = public.current_org_id()::text
        and public.current_role_name() in ('admin', 'manager')
    );

commit;