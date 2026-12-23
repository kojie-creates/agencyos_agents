-- Get users table columns
SELECT column_name, data_type, is_nullable, column_default 
FROM information_schema.columns 
WHERE table_schema = 'public' AND table_name = 'users' 
ORDER BY ordinal_position;

-- Get system_actors table columns
SELECT column_name, data_type, is_nullable, column_default 
FROM information_schema.columns 
WHERE table_schema = 'public' AND table_name = 'system_actors' 
ORDER BY ordinal_position;

-- List RLS policies
SELECT schemaname, tablename, policyname, cmd, permissive, roles FROM pg_policies WHERE schemaname = 'public' ORDER BY tablename, policyname;
