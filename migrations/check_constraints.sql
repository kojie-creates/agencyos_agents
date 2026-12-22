-- Find UNIQUE constraints on users table
SELECT 
    conname as constraint_name,
    contype as constraint_type,
    pg_get_constraintdef(oid) as definition
FROM pg_catalog.pg_constraint
WHERE conrelid = 'users'::regclass
AND contype IN ('u', 'x')
ORDER BY conname;
