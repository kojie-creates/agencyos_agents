// Supabase JS SDK client - Frontend with authenticated sessions
import { createClient } from "@supabase/supabase-js";

// Runtime env injection: in the Docker image the Vite build has no .env
// (build context is ./client), so values arrive via window.__ENV__, written
// by the container entrypoint from the container's environment at startup.
const runtimeEnv =
  typeof window !== "undefined" && window.__ENV__ ? window.__ENV__ : {};

const supabaseUrl =
  import.meta.env.VITE_SUPABASE_URL ||
  runtimeEnv.VITE_SUPABASE_URL ||
  "https://upqbjkgdiohyfoqzamkh.supabase.co";
// Vite only exposes VITE_-prefixed variables (envPrefix: 'VITE' in vite.config.ts),
// so the anon key must be read as VITE_SUPABASE_ANON_KEY, not SUPABASE_ANON_KEY.
const SUPABASE_ANON_KEY =
  import.meta.env.VITE_SUPABASE_ANON_KEY || runtimeEnv.VITE_SUPABASE_ANON_KEY;

if (!SUPABASE_ANON_KEY) {
  console.warn("⚠️ VITE_SUPABASE_ANON_KEY is not set. Using default (development mode).");
}

export const supabase = createClient(supabaseUrl, SUPABASE_ANON_KEY);
