// Supabase JS SDK client - Production build with hardcoded service role key
import { createClient } from "@supabase/supabase-js";

const supabaseUrl = "https://upqbjkgdiohyfoqzamkh.supabase.co";
const supabaseKey =
  "[REDACTED-T0-jwt]"; // Service role key for read-only access

export const supabase = createClient(supabaseUrl, supabaseKey);
