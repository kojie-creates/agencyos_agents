// Supabase JS SDK client - Frontend with authenticated sessions
import { createClient } from "@supabase/supabase-js";

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL || "https://upqbjkgdiohyfoqzamkh.supabase.co";
// Vite only exposes VITE_-prefixed variables (envPrefix: 'VITE' in vite.config.ts),
// so the anon key must be read as VITE_SUPABASE_ANON_KEY, not SUPABASE_ANON_KEY.
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY;

if (!SUPABASE_ANON_KEY) {
  console.warn("⚠️ VITE_SUPABASE_ANON_KEY is not set. Using default (development mode).");
}

export const supabase = createClient(supabaseUrl, SUPABASE_ANON_KEY);
