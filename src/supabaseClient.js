// Supabase JS SDK client - Production build with hardcoded service role key
import { createClient } from "@supabase/supabase-js";

const supabaseUrl = "https://upqbjkgdiohyfoqzamkh.supabase.co";
const supabaseKey =
  "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc5MzUxMjg1MCwiZXhwIjoyMTA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q"; // Service role key for read-only access

export const supabase = createClient(supabaseUrl, supabaseKey);
