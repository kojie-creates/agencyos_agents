# Deployment Guide - Production Bundle

## Prerequisites
1. ✅ Build system switched to Create React App
2. ✅ All components bundled and transformed
3. ✅ Supabase RLS policies configured (see below)

## Step 1: Apply Supabase RLS Policies

Open **Supabase Dashboard** → **SQL Editor** and run:

```sql
-- Run the complete script from:
-- scripts/setup-rls-permissions.sql
```

The script enables:
- SELECT, INSERT, UPDATE, DELETE on users table for anon key
- Proper row-level security policies

## Step 2: Build Production Bundle

```bash
cd client
npm run build
```

**Expected output:**
- `build/static/js/main.a7f712fb.js` (372KB - main bundle)
- `build/static/js/115.56ca7cd7.chunk.js` (6.23KB - Users)
- `build/static/js/700.9bd50b45.chunk.js` (5.17KB - Evidence)
- `build/static/js/959.0d2ec56c.chunk.js` (4.19KB - Approvals)

## Step 3: Test Locally

```bash
npx serve -s build
# Navigate to http://localhost:3000
# Verify all tabs functional
```

## Step 4: Deploy

### Option A: Direct Deployment
Upload `build/` folder to your hosting platform (Netlify, Vercel, AWS S3, etc.)

### Option B: Git Repository
```bash
cd agencyos_agents_new
git add build/
git commit -m "production bundle with RLS ready"
git push origin main
```

## Verification Checklist

- [x] Users component bundled (chunk 115)
- [x] Evidence component bundled (chunk 700)
- [x] Approvals component bundled (chunk 959)
- [x] All CRUD handlers present in chunks
- [x] Supabase client with anon key included
- [ ] RLS policies applied to users table
- [ ] Users tab displays properly after RLS fix

## Expected Bundle Size

| File | Size | Purpose |
|------|------|---------|
| main.a7f712fb.js | 372KB (gzipped: ~108KB) | React 18 hydration, App component, routing logic |
| 115.56ca7cd7.chunk.js | 6.23KB (gzipped: ~2KB) | Users component with CRUD handlers |
| 700.9bd50b45.chunk.js | 5.17KB (gzipped: ~2KB) | Evidence component with CRUD handlers |
| 959.0d2ec56c.chunk.js | 4.19KB (gzipped: ~1.8KB) | Approvals component with approval handlers |
| main.css | Included in main bundle | Styles for all components |

**Total: ~384KB uncompressed, ~112KB gzipped**

---

## Post-Deployment Testing

1. **Dashboard Tab**: Verify navigation shows all 4 tabs (📊 Dashboard, ✅ Approvals, 📁 Evidence, 👥 Users)
2. **Evidence Tab**: Test Add/Delete evidence items
3. **Approvals Tab**: View pending requests, test Approve/Reject buttons
4. **Users Tab**: 
   - Should display users table with all CRUD actions
   - If no users visible: RLS policies may not be applied yet

## Troubleshooting

### Users tab shows "No users" or loading forever
- **Cause**: Supabase RLS blocking anon key
- **Fix**: Run `scripts/setup-rls-permissions.sql` in Supabase SQL Editor

### Components not rendering
- **Check**: Browser console for React errors
- **Expected**: No errors if JSX was properly transformed

### Tab navigation broken  
- **Cause**: Main bundle missing component imports
- **Fix**: Re-run `npm run build` after ensuring all components are present in source

