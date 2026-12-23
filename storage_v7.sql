-- EXAM.AI v7. Run once in the same Supabase project as setup.sql.
begin;
insert into storage.buckets (id,name,public,file_size_limit,allowed_mime_types)
values ('exam-materials-v7','exam-materials-v7',false,6291456,
 array['application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document']);

create policy exam_v7_read on storage.objects for select to authenticated
using (bucket_id='exam-materials-v7' and (storage.foldername(name))[1]=(select auth.uid()::text));

create policy exam_v7_add on storage.objects for insert to authenticated
with check (bucket_id='exam-materials-v7' and (storage.foldername(name))[1]=(select auth.uid()::text)
 and name ~ '^[a-f0-9-]+/[a-f0-9]{64}_[A-Za-z0-9_-]{1,800}[.](pdf|docx)$');

create policy exam_v7_remove on storage.objects for delete to authenticated
using (bucket_id='exam-materials-v7' and (storage.foldername(name))[1]=(select auth.uid()::text));
commit;
