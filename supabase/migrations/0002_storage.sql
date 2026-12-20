-- Optional. Create a confirmed service account in Auth first. It must not be a Studio member.
-- Replace the empty value below with the private UUID in your SQL session only.
BEGIN;
SET LOCAL studio.media_uid = '';
DO $$
DECLARE media_user uuid := nullif(current_setting('studio.media_uid'), '')::uuid;
BEGIN
    IF media_user IS NULL OR NOT EXISTS (SELECT 1 FROM auth.users WHERE id = media_user AND email_confirmed_at IS NOT NULL)
        OR EXISTS (SELECT 1 FROM studio_private.members WHERE members.uid = media_user::text)
    THEN RAISE EXCEPTION 'Configure a separate confirmed Auth account for storage'; END IF;
    INSERT INTO storage.buckets (id,name,public,file_size_limit,allowed_mime_types)
        VALUES ('studio-videos','studio-videos',false,41943040,ARRAY['video/mp4']);
    EXECUTE format('CREATE POLICY studio_media_read ON storage.objects FOR SELECT TO authenticated USING (bucket_id = %L AND (select auth.uid()) = %L::uuid)', 'studio-videos',media_user);
    EXECUTE format('CREATE POLICY studio_media_write ON storage.objects FOR INSERT TO authenticated WITH CHECK (bucket_id = %L AND (select auth.uid()) = %L::uuid AND name ~ %L)', 'studio-videos',media_user,'^[a-f0-9]{32}/[0-9]{3}[.]mp4$');
END $$;
COMMIT;
