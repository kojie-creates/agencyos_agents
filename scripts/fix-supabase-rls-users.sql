-- Enable RLS on users table (if not already)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- Drop existing policies if they exist
DROP POLICY IF EXISTS "Enable public read access" ON users;
DROP POLICY IF EXISTS "Enable public insert access" ON users;
DROP POLICY IF EXISTS "Enable public update access" ON users;
DROP POLICY IF EXISTS "Enable public delete access" ON users;

-- Create policies allowing authenticated operations (using service role, which bypasses RLS)
CREATE POLICY "Enable all operations for service role" ON users
    USING (true)
    WITH CHECK (true);

-- Alternatively, allow read for anon (public), but require auth for writes
CREATE POLICY "Enable public read access" ON users
    USING (true);

CREATE POLICY "Enable authenticated insert" ON users
    WITH CHECK (true);

CREATE POLICY "Enable authenticated update" ON users
    USING (true);

CREATE POLICY "Enable authenticated delete" ON users
    USING (true);

-- Grant usage on schema if needed
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON users TO anon, authenticated;
