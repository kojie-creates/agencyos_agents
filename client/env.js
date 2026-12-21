// Environment variables for runtime injection
// These are written to window.__ENV__ by the Docker entrypoint
export const __ENV__ = {
  VITE_SUPABASE_URL: process.env.VITE_SUPABASE_URL || 'https://upqbjkgdiohyfoqzamkh.supabase.co',
  VITE_SUPABASE_ANON_KEY: process.env.VITE_SUPABASE_ANON_KEY || 'sb_publishable_8s-ZTWcPT-ipIs5PTm37zQ_w65R3vlL',
};
