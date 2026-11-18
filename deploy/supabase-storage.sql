-- Run once in Supabase SQL Editor. Private objects are scoped to auth.uid().
insert into storage.buckets (id, name, public, file_size_limit)
values ('freshmate-data', 'freshmate-data', false, 52428800)
on conflict (id) do update set public = false, file_size_limit = 52428800;

create policy "freshmate select own files"
on storage.objects for select to authenticated
using (bucket_id = 'freshmate-data' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "freshmate insert own files"
on storage.objects for insert to authenticated
with check (bucket_id = 'freshmate-data' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "freshmate update own files"
on storage.objects for update to authenticated
using (bucket_id = 'freshmate-data' and (storage.foldername(name))[1] = auth.uid()::text)
with check (bucket_id = 'freshmate-data' and (storage.foldername(name))[1] = auth.uid()::text);
