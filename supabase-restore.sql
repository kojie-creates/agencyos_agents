-- Drop existing policies if they exist (for clean slate)
DROP POLICY IF EXISTS "anon_can_select_setup" ON setup;
DROP POLICY IF EXISTS "anon_can_select_pending_requests" ON pending_requests;
DROP POLICY IF EXISTS "anon_can_select_users" ON users;

-- Drop existing tables if they exist (force recreation)
DROP TABLE IF EXISTS setup CASCADE;
DROP TABLE IF EXISTS pending_requests CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- Create all tables with proper schema
CREATE TABLE setup (
  id SERIAL PRIMARY KEY,
  name VARCHAR(100),
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE pending_requests (
  id SERIAL PRIMARY KEY,
  action_hash TEXT NOT NULL,
  request_type VARCHAR(50),
  actor_id TEXT,
  scope_resource JSONB,
  submitted_at TIMESTAMP,
  status VARCHAR(50) DEFAULT 'pending',
  risk_level INTEGER,
  description TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE users (
  id SERIAL PRIMARY KEY,
  username VARCHAR(100),
  email VARCHAR(255),
  role VARCHAR(50),
  created_at TIMESTAMP DEFAULT NOW()
);

-- Enable RLS on all tables
ALTER TABLE setup ENABLE ROW LEVEL SECURITY;
ALTER TABLE pending_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- Grant USAGE on schema to anon role (required for RLS)
GRANT USAGE ON SCHEMA public TO anon;

-- Anonymous SELECT policy for each table (allow dashboard to read data)
CREATE POLICY "anon_can_select_setup" ON setup FOR SELECT USING (true);
CREATE POLICY "anon_can_select_pending_requests" ON pending_requests FOR SELECT USING (true);
CREATE POLICY "anon_can_select_users" ON users FOR SELECT USING (true);

-- Grant anon user access to read from all tables in public schema
GRANT SELECT ON ALL TABLES IN SCHEMA public TO anon;
