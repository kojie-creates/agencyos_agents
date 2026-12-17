// Supabase JS SDK client - Production build with hardcoded service role key
import { createClient } from "@supabase/supabase-js";

const supabaseUrl = "https://upqbjkgdiohyfoqzamkh.supabase.co";
const supabaseKey = "sb_publishable_8s-ZTWcPT-ipIs5PTm37zQ_w65R3vlL"; // Service role key for read-only access

export const supabase = createClient(supabaseUrl, supabaseKey);
