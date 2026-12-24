-- Module 7: 384-dimensional MiniLM indexing and organization-scoped search.
-- Owner: Megha. Run once after Module 5's documents_storage migration.
begin;

create schema if not exists extensions;
create extension if not exists vector with schema extensions;

-- Supabase normally installs pgvector in extensions. Fail atomically rather
-- than silently using conflicting schemas if someone installed it elsewhere.
do $$
begin
    if not exists (
        select 1 from pg_catalog.pg_extension e
        join pg_catalog.pg_namespace n on n.oid = e.extnamespace
        where e.extname = 'vector' and n.nspname = 'extensions'
    ) then
        raise exception 'pgvector must be installed in the extensions schema; coordinate with the database owner';
    end if;
end;
$$;

grant usage on schema extensions to authenticated;

alter table public.documents
    add column index_run_id uuid,
    add column index_started_at timestamptz;

-- Module 5 allowed managers to directly update index_status. From now on
-- only the checked indexing RPCs can change it. Keep ordinary lifecycle
-- status updates (upload/delete) untouched.
revoke update (index_status) on public.documents from authenticated;

create table public.document_chunks (
    id               uuid primary key default gen_random_uuid(),
    document_id      uuid not null,
    organization_id  uuid not null,
    chunk_index      integer not null check (chunk_index between 0 and 255),
    page_number      integer check (page_number between 1 and 200),
    start_char       integer not null check (start_char >= 0),
    end_char         integer not null check (end_char between 1 and 1000000),
    content          text not null check (char_length(btrim(content)) between 1 and 4096),
    token_count      integer not null check (token_count between 1 and 200),
    embedding_model  text not null default 'sentence-transformers/all-MiniLM-L6-v2'
                     check (embedding_model = 'sentence-transformers/all-MiniLM-L6-v2'),
    embedding_revision text not null default '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
                     check (embedding_revision = '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'),
    embedding        extensions.vector(384) not null,
    created_at       timestamptz not null default now(),
    unique (document_id, chunk_index),
    foreign key (document_id, organization_id)
        references public.documents (id, organization_id) on delete cascade,
    check (end_char - start_char = char_length(content)),
    check (extensions.vector_norm(embedding) between 0.99 and 1.01)
);

create index document_chunks_org_document_idx
    on public.document_chunks (organization_id, document_id);

alter table public.document_chunks enable row level security;
revoke all on public.document_chunks from public, anon, authenticated;
grant select on public.document_chunks to authenticated;

-- No INSERT/UPDATE/DELETE grants or policies for ordinary users. RLS applies
-- even when a user queries the table directly instead of calling search.
create policy document_chunks_select on public.document_chunks
for select to authenticated using (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.documents d
        where d.id = document_id
          and d.organization_id = document_chunks.organization_id
          and d.status = 'ready'
          and d.index_status = 'indexed'
    )
);

-- Claim a processing lease. This UPDATE is atomic; a concurrent request waits
-- for the row, then sees the new status. A crashed worker can be superseded
-- after 15 minutes. Stale workers cannot finish a newer run.
create function public.begin_document_index(p_document_id uuid, p_run_id uuid)
returns boolean
language plpgsql security definer set search_path = ''
as $$
begin
    if coalesce(public.current_role_name(), '') not in ('admin', 'manager')
       or public.current_org_id() is null then
        raise exception 'Manager access required' using errcode = '42501';
    end if;
    if p_run_id is null then
        raise exception 'Run ID required' using errcode = '22023';
    end if;

    update public.documents d
       set index_status = 'processing', index_run_id = p_run_id,
           index_started_at = now()
     where d.id = p_document_id
       and d.organization_id = public.current_org_id()
       and d.status = 'ready'
       and (d.index_status <> 'processing'
            or d.index_started_at is null
            or d.index_started_at <= now() - interval '15 minutes');

    return found;
end;
$$;

-- Replace all chunks and publish indexed status in a SINGLE transaction.
-- Failure of any row constraint or INSERT rolls back the deletion as well.
create function public.finish_document_index(
    p_document_id uuid, p_run_id uuid, p_chunks jsonb
)
returns integer
language plpgsql security definer set search_path = ''
as $$
declare
    v_org_id uuid := public.current_org_id();
    v_mime_type text;
    v_count integer;
begin
    if coalesce(public.current_role_name(), '') not in ('admin', 'manager')
       or v_org_id is null then
        raise exception 'Manager access required' using errcode = '42501';
    end if;

    select d.mime_type into v_mime_type
      from public.documents d
     where d.id = p_document_id
       and d.organization_id = v_org_id
       and d.status = 'ready'
       and d.index_status = 'processing'
       and d.index_run_id = p_run_id
       and d.index_started_at > now() - interval '15 minutes'
     for update;
    if not found then
        raise exception 'Index run is no longer active' using errcode = '55000';
    end if;

    if p_chunks is null or jsonb_typeof(p_chunks) <> 'array' then
        raise exception 'Chunks must be an array' using errcode = '22023';
    end if;
    v_count := jsonb_array_length(p_chunks);
    if v_count not between 1 and 256 then
        raise exception 'Require 1 to 256 chunks' using errcode = '22023';
    end if;
    if exists (
        select 1
        from jsonb_array_elements(p_chunks) with ordinality as x(item, ord)
        where jsonb_typeof(x.item) <> 'object'
           or (x.item->>'chunk_index')::integer is distinct from (x.ord - 1)::integer
           or (v_mime_type = 'application/pdf' and x.item->>'page_number' is null)
           or (v_mime_type = 'text/plain' and x.item->>'page_number' is not null)
    ) then
        raise exception 'Invalid chunk order or page metadata' using errcode = '22023';
    end if;

    delete from public.document_chunks c
     where c.document_id = p_document_id and c.organization_id = v_org_id;

    insert into public.document_chunks (
        document_id, organization_id, chunk_index, page_number,
        start_char, end_char, content, token_count, embedding
    )
    select p_document_id, v_org_id,
           (item->>'chunk_index')::integer, (item->>'page_number')::integer,
           (item->>'start_char')::integer, (item->>'end_char')::integer,
           item->>'text', (item->>'token_count')::integer,
           (item->'embedding')::text::extensions.vector(384)
      from jsonb_array_elements(p_chunks) as x(item);

    update public.documents d
       set index_status = 'indexed', index_run_id = null, index_started_at = null
     where d.id = p_document_id and d.organization_id = v_org_id;
    return v_count;
end;
$$;

-- A failed (or stale) run must never overwrite a later successful run.
create function public.fail_document_index(p_document_id uuid, p_run_id uuid)
returns boolean
language plpgsql security definer set search_path = ''
as $$
begin
    if coalesce(public.current_role_name(), '') not in ('admin', 'manager')
       or public.current_org_id() is null then
        raise exception 'Manager access required' using errcode = '42501';
    end if;
    update public.documents d
       set index_status = 'failed', index_run_id = null, index_started_at = null
     where d.id = p_document_id
       and d.organization_id = public.current_org_id()
       and d.index_status = 'processing'
       and d.index_run_id = p_run_id;
    return found;
end;
$$;

-- Exact cosine retrieval for the small demo corpus. Invoker privileges and
-- RLS apply to BOTH document_chunks and documents. No organization parameter.
create function public.match_document_chunks(
    p_query_embedding extensions.vector,
    p_match_count integer default 5,
    p_min_similarity double precision default 0.30,
    p_document_id uuid default null
)
returns table (
    document_id uuid, file_name text, chunk_index integer, page_number integer,
    start_char integer, end_char integer, text text, token_count integer,
    similarity double precision
)
language plpgsql stable security invoker set search_path = ''
as $$
begin
    if public.current_org_id() is null then
        raise exception 'Active membership required' using errcode = '42501';
    end if;
    if p_query_embedding is null
       or extensions.vector_dims(p_query_embedding) <> 384
       or not (extensions.vector_norm(p_query_embedding) between 0.99 and 1.01)
       or p_match_count is null or p_match_count not between 1 and 20
       or p_min_similarity is null or p_min_similarity not between -1.0 and 1.0 then
        raise exception 'Invalid search parameters' using errcode = '22023';
    end if;

    return query
    select c.document_id, d.file_name, c.chunk_index, c.page_number,
           c.start_char, c.end_char, c.content, c.token_count,
           greatest(-1.0, least(1.0,
               1.0 - (c.embedding OPERATOR(extensions.<=>) p_query_embedding)
           ))::double precision
      from public.document_chunks c
      join public.documents d
        on d.id = c.document_id and d.organization_id = c.organization_id
     where c.organization_id = public.current_org_id()
       and d.status = 'ready' and d.index_status = 'indexed'
       and (p_document_id is null or c.document_id = p_document_id)
       and greatest(-1.0, least(1.0,
               1.0 - (c.embedding OPERATOR(extensions.<=>) p_query_embedding)
           )) >= p_min_similarity
     order by c.embedding OPERATOR(extensions.<=>) p_query_embedding,
              c.document_id, c.chunk_index
     limit p_match_count;
end;
$$;

revoke execute on function
    public.begin_document_index(uuid, uuid),
    public.finish_document_index(uuid, uuid, jsonb),
    public.fail_document_index(uuid, uuid),
    public.match_document_chunks(extensions.vector, integer, double precision, uuid)
from public, anon;

grant execute on function
    public.begin_document_index(uuid, uuid),
    public.finish_document_index(uuid, uuid, jsonb),
    public.fail_document_index(uuid, uuid),
    public.match_document_chunks(extensions.vector, integer, double precision, uuid)
to authenticated;

commit;
