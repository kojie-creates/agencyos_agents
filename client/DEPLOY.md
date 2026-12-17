# AgencyOS Compliance Dashboard - Docker Deployment Guide

## Quick Start

### Build and Deploy (First Time)

```bash
cd client
./scripts/deploy-ui-docker.sh

# Access at: http://localhost:8080
```

### Rebuild After Code Changes

```bash
./scripts/deploy-ui-docker.sh rebuild
```

### Stop/Restart

```bash
docker stop agencyos-ui
docker restart agencyos-ui
```

---

## Architecture

```
┌─────────────────────────────────────────────┐
│         Docker Container (Nginx)            │
│  ┌──────────────────────────────────────┐   │
│  │  /usr/share/nginx/html/              │   │
│  │    index.html                        │   │
│  │    main.4ade1732.js                  │   │
│  │    main.224899ad.css                 │   │
│  └──────────────────────────────────────┘   │
│              ▲                               │
│         (supabase-js SDK)                    │
└─────────────────────────────────────────────┘

Supabase API → https://upqbjkgdiohyfoqzamkh.supabase.co
```

---

## Configuration

### Environment Variables (in `.env`)

| Variable | Default | Purpose |
|----------|---------|---------|
| `VITE_SUPABASE_URL` | your-supabase-url | Supabase project URL |
| `VITE_SUPABASE_SERVICE_ROLE_KEY` | your-key | Service role API key |

**Important:** In production, use a Docker secrets file or platform secrets instead of embedding keys in `.env`.

---

## Build Process Explained

The Dockerfile uses a multi-stage build:

1. **Builder Stage**: Node.js + npm, installs dependencies, builds React app
2. **Production Stage**: Nginx + built static files (no build tools, smaller image)

Result: ~50MB Alpine Linux image vs ~800MB Node.js-only alternative.

---

## Health Check

```bash
curl http://localhost:8080/health
# Returns: "healthy"
```

Or visit the UI directly at `http://localhost:8080`

---

## Network Configuration

The container joins an existing Docker network or creates one automatically.

To expose on different port:

```bash
./scripts/deploy-ui-docker.sh
# Change PORT= in script to your preferred port (e.g., 3000, 80, 443)
```

---

## Security Considerations

### Current Setup (Development/Testing)

- Supabase credentials in `.env` file
- Service role key has full database access

**⚠️ For Production:**
1. Create separate DB user for the frontend with only read permissions
2. Use environment variables from Docker secrets or platform
3. Enable HTTPS (reverse proxy with Traefik/Nginx + TLS)

### Example: Restrictive Database User

```sql
-- In Supabase SQL Editor
CREATE USER agencyos_read WITH ENCRYPTED PASSWORD 'your_secure_password';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO agencyos_read;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO agencyos_read;
```

Then update `.env`:
```env
VITE_SUPABASE_SERVICE_ROLE_KEY=<restricted-user-key>
```

---

## Troubleshooting

### UI Shows Blank/White Page

1. Check browser console for errors: `F12`
2. Verify Supabase URL is correct in `.env`
3. Ensure build completed successfully (`client/build/` exists)

### Supabase Connection Errors

1. Check network/firewall allows HTTPS to `upqbjkgdiohyfoqzamkh.supabase.co`
2. Verify credentials in `.env` are correct
3. Test connection: `curl https://<url>/rest/v1`

### Docker Won't Start

```bash
# Check for existing containers
docker ps -a

# Rebuild from scratch
docker stop agencyos-ui && docker rm agencyos-ui
./scripts/deploy-ui-docker.sh

# View logs if stopped unexpectedly
docker logs --tail 100 agencyos-ui
```

---

## Production Deployment Tips

### Use HTTPS (Recommended)

Add a reverse proxy with TLS termination:

```bash
# Using Traefik
docker run -d \
  --name traefik \
  -p 80:80 \
  -p 443:443 \
  -e TRAEFIK_DASHBOARD=true \
  traefik:v2.10

# Then configure Traefik to route traffic to agencyos-ui container
```

### Docker Compose (Optional)

Create `docker-compose.yml`:

```yaml
version: '3.8'

services:
  agencyos-ui:
    build: ./client
    ports:
      - "8080:80"
    environment:
      - VITE_SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
      - VITE_SUPABASE_SERVICE_ROLE_KEY=${SUPABASE_KEY}
    restart: unless-stopped
```

Deploy with: `docker-compose up -d`

---

## Update Process

Since this is a static site, updates are straightforward:

1. Commit changes to GitHub
2. Pull latest code to your deployment machine
3. Rebuild: `./scripts/deploy-ui-docker.sh rebuild`
4. Container now runs new build

**Zero downtime:** The old container stays running until you stop/remove it.

---

## Resource Usage

| Metric | Typical Value |
|--------|---------------|
| Memory | 128-256 MB (container limit: 512 MB) |
| CPU | ~50-100ms per request |
| Storage | ~100 MB (static files only) |

---

## Next Steps

Once deployed and tested:

1. ✅ Verify all pages load correctly
2. ✅ Test Supabase connections in browser
3. ⬜ Add authentication (JWT login)
4. ⬜ Configure HTTPS/TLS
5. ⬜ Set up monitoring (Prometheus scrape)

---

## Support

For issues, check:
- Docker logs: `docker logs agencyos-ui`
- Browser console (F12)
- Supabase dashboard for API errors
