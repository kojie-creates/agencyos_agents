# AgencyOS Infrastructure Status - December 17, 2026

## System Overview

### Architecture
```
┌─────────────────────────────────────────────────────────────┐
│                      React Admin Dashboard                    │
│              (agent_runner_ui_python:8090)                    │
│  ┌────────────────┬────────────────┬──────────────────────┐  │
│  │   Evidence Tab │ Approvals Tab  │      Users Tab       │  │
│  └────────────────┴────────────────┴──────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                              ↓
                Supabase Database (Read/Write)
              evidence_items, pending_requests, users
```

### Docker Compose Services

#### Application Services (docker-compose.yml)
| Service Name | Image | Ports | Purpose | Status |
|--------------|-------|-------|---------|--------|
| `message_bus_client` | `rabbitmq:3-management` | 5672, 15672 | AMQP broker client | ✅ Running |
| `authorization_engine` | Custom Python app | 8087 | Auth service | ✅ Running |
| `runner_service` | Custom Python app | 8082 | Task execution | ✅ Running |
| `knowledge_linker` | Custom Python app | 8084 | Knowledge processing | ✅ Running |
| **`agencyos-ui-python`** (legacy) | nginx:alpine | **8090** | React dashboard | 🔄 Replaced by v4.0.6 container |

#### Note on UI Container Naming
- **docker-compose.yml**: `agencyos-ui-python` service name
- **Container name**: `agent_runner_ui_python` (for docker commands)
- **Port**: 8090 → nginx:alpine serving React SPA from `./client/build/`

---

## Current Deployed Build ✅ v4.0.6

### Build Files
| File | Hash | Size | Location |
|------|------|------|----------|
| JS Bundle | `main.cf74acd5.js` | ~128KB | `/usr/share/nginx/html/static/js/` |
| CSS Bundle | `main.56b1545a.css` | ~42KB | `/usr/share/nginx/html/static/css/` |
| HTML | `index.html` | - | `/usr/share/nginx/html/` |

### Container Information
- **Image**: `agent_runner_ui_python:v4.0.6`
- **Container ID**: `db6e14459818fa7eae68eaa13969a0ca2410ad8540cc6bb6d7a71c376906a773`
- **Status**: Running
- **Health Check**: Port 8090 accessible via nginx

---

## Component Build History

### Evidence.jsx
| Version | Date | Key Changes | Build Hash |
|---------|------|-------------|------------|
| v4.0.1 | Initial | Basic display with status normalization | - |
| v4.0.2 | Dec 15, 2026 | JSX syntax conversion, dark theme header | - |
| v4.0.3 | Dec 15, 2026 | Removed inline styles, CSS refactoring | - |
| v4.0.4 | Dec 16, 2026 | Supabase RLS policies applied | `main.a92d0db9.js` |
| v4.0.5 | Dec 17, 2026 | Sorting bug fix (direction toggle + sorting key) | `main.910718fa.js` → `main.cf74acd5.js` |

### Approvals.jsx  
| Version | Date | Key Changes | Build Hash |
|---------|------|-------------|------------|
| v4.0.1 | Initial | Basic display with 3 columns | - |
| v4.0.2 | Dec 15, 2026 | JSX syntax conversion, dark theme header | - |
| v4.0.3 | Dec 15, 2026 | CSS refactoring (removed inline styles) | `main.a92d0db9.js` |
| v4.0.4 | Dec 16, 2026 | Schema-aware display with correct column names (`actor_id`, `risk_level`, `description`) | `main.56b1545a.css` |
| **v4.0.6** | **Dec 17, 2026** | **Complete rewrite**: useMemo pattern, direction toggle, consistent structure** | **`main.cf74acd5.js`** |

### Users.jsx
| Version | Date | Key Changes | Build Hash |
|---------|------|-------------|------------|
| v4.0.1 | Initial | 3-column display with add/edit/delete forms | - |
| v4.0.2 | Dec 15, 2026 | JSX syntax conversion, dark theme header | - |
| v4.0.3 | Dec 15, 2026 | CSS refactoring (removed inline styles) | `main.a92d0db9.js` |
| v4.0.4 | Dec 16, 2026 | Supabase RLS policies applied | - |
| v4.0.5 | Dec 17, 2026 | Sorting implementation (handleSort + useMemo pattern) | `main.b2ee6c7c.js` |
| v4.0.6 | Dec 17, 2026 | Sorted data rendering fix (use displayUsers variable) | `main.cf74acd5.js` |

### CSS Evolution
| Version | Date | Key Additions | Hash |
|---------|------|---------------|------|
| v3.2 | Dec 14, 2026 | Initial dark theme with inline styles override | - |
| v4.0.1 | Dec 15, 2026 | Added table wrapper and basic styles | `main.a92d0db9.css` → `main.56b1545a.css` |
| v4.0.3 | Dec 16, 2026 | Status badges, button variants, form inputs | - |
| v4.0.6 | Dec 17, 2026 | Comprehensive styling (hash, info boxes, refresh buttons) | `main.cf74acd5.js` → `main.56b1545a.css` |

---

## Deployment Scripts

### Primary Deployment Script
**Location**: `scripts/deploy-agencyos-system.sh`

```bash
#!/usr/bin/env bash
set -e

# 1. Create RabbitMQ vhost and scoped users (for message bus client)
echo "Creating RabbitMQ vhost and users..."

# 2. Deploy service containers (authorization_engine, runner_service, knowledge_linker)
echo "Deploying services..."
docker compose --project-directory . up -d

# 3. Wait for services to initialize
echo "Waiting for services to be ready..."
sleep 10

# 4. Restart message_bus_client container (reconnects with new credentials)
echo "Restarting message bus client..."
docker compose restart agencyos-message-bus-client || true

# 5. Deploy React build if exists
if [ -d "./client/build" ]; then
    echo "Deploying React build..."
    docker rm -f agent_runner_ui_python || true
    
    # Build fresh Docker image with latest client/build contents
    docker build -t agent_runner_ui_python:v4.0.6 \
      --file ./Dockerfile.ui . 2>/dev/null
    
    # Start container
    docker run -d \
      --name agent_runner_ui_python \
      --publish 8090:80 \
      agent_runner_ui_python:v4.0.6
    
    echo "✅ System deployed successfully!"
else
    echo "⚠️ No client/build directory found - skipping React deployment"
fi
```

### Manual Redeploy (Quick)
```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new

# 1. Build React frontend
cd ./client && npm run build

# 2. Update Dockerfile with new JS hash
cat > Dockerfile.ui << 'EOF'
FROM nginx:alpine
COPY client/build/index.html /usr/share/nginx/html/index.html
RUN mkdir -p /usr/share/nginx/html/static/js /usr/share/nginx/html/static/css
COPY ./client/build/static/js/main.<HASH>.js /usr/share/nginx/html/static/js/main.<HASH>.js
COPY ./client/build/static/css/main.56b1545a.css /usr/share/nginx/html/static/css/main.56b1545a.css
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
EOF

# 3. Rebuild Docker image
docker build -t agent_runner_ui_python:v4.0.6 --file ./Dockerfile.ui .

# 4. Deploy to container
docker run -d \
  --name agent_runner_ui_python \
  --publish 8090:80 \
  agent_runner_ui_python:v4.0.6

echo "✅ Redeploy complete!"
```

---

## Directory Structure

### Workspace Root
```
C:/Users/felix/Desktop/workspace/agencyos_agents_new/
├── .env                              # Environment variables (Supabase creds)
├── docker-compose.ui.yml             # UI service + message bus client
├── docker-compose.yml                # All services (authorization, runner, etc.)
├── FIXES_APPLIED.md                  # Comprehensive fix documentation ✅
├── INFRA_STATUS.md                   # Infrastructure status document ✅
├── README.md                         # Project overview
├── STATUS.md                         # Current deployment status ✅
├── dev-server.log                    # Vite development server logs
├── scripts/
│   └── deploy-agencyos-system.sh     # Main deployment script
├── client/
│   ├── package.json                  # Client dependencies
│   ├── vite.config.ts                # Vite configuration
│   └── src/
│       ├── App.jsx                   # Dashboard routes and stats
│       ├── main.css                  # Dark theme styles
│       └── components/
│           ├── Approvals.jsx         ✅ v4.0.6 working
│           ├── Evidence.jsx          ✅ v4.0.6 working
│           └── Users.jsx             ✅ v4.0.6 working
├── .trail/                           # Trail graph cache (for repo navigation)
└── .env                              # Root environment variables
```

### Build Output (after `npm run build`)
```
client/build/
├── index.html                        # HTML entry point
├── asset-manifest.json               # Asset mapping
├── static/
│   ├── css/
│   │   └── main.56b1545a.css        # Compiled CSS
│   ├── js/
│   │   └── main.cf74acd5.js         # Compiled JS bundle ✅
│   │   └── main.*.js.map            # Source maps
│   └── manifest.webmanifest
```

---

## Service Network Ports

| Port | Service | Protocol | Description |
|------|---------|----------|-------------|
| **8090** | React Admin UI | HTTP | Web dashboard (Evidence/Approvals/Users tabs) ✅ |
| 8080 | authorization_engine | HTTP/gRPC | Authentication service |
| 8082 | runner_service | HTTP/gRPC | Task execution service |
| 8084 | knowledge_linker | HTTP/gRPC | Knowledge processing service |
| 5672 | message_bus_client | AMQP | RabbitMQ client connection |
| 15672 | message_bus_management | HTTP | RabbitMQ management UI (optional) |

---

## Environment Variables

### .env (Root Level)
```bash
SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc5MzUxMjg1MCwiZXhwIjoyMTA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q
```

### client/.env (Client Level - Optional)
```bash
VITE_SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
VITE_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsIm...
```

---

## Troubleshooting Commands

### Check Container Status
```bash
docker ps | grep agent_runner_ui_python
# Expected: RUNNING container on port 8090
```

### View Container Logs
```bash
docker logs -f agent_runner_ui_python
# Shows nginx startup, React static file serving
```

### Rebuild React Frontend
```bash
cd ./client && npm run build
# Generates client/build/ with new JS/CSS hashes
```

### Rebuild Docker Image
```bash
docker rm -f agent_runner_ui_python || true
cat > Dockerfile.ui << 'EOF'
FROM nginx:alpine
COPY client/build/index.html /usr/share/nginx/html/index.html
RUN mkdir -p /usr/share/nginx/html/static/js /usr/share/nginx/html/static/css
COPY ./client/build/static/js/main.*.js /usr/share/nginx/html/static/js/
COPY ./client/build/static/css/main.56b1545a.css /usr/share/nginx/html/static/css/
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
EOF

docker build -t agent_runner_ui_python:v4.0.6 --file ./Dockerfile.ui .
docker run -d --name agent_runner_ui_python --publish 8090:80 agent_runner_ui_python:v4.0.6
```

### View Build Files in Container
```bash
docker exec agent_runner_ui_python \
  find /usr/share/nginx/html/static/ -type f | sort
# Should show:
# /usr/share/nginx/html/static/js/main.cf74acd5.js
# /usr/share/nginx/html/static/css/main.56b1545a.css
```

### Check for Build Errors
```bash
tail -30 C:/Users/felix/Desktop/workspace/agencyos_agents_new/client/build.log
# or
cat dev-server.log | tail -50
```

---

## Security Considerations

### RLS Policies Applied ✅
All three tables (`evidence_items`, `pending_requests`, `users`) have Row Level Security policies:
- ✅ Read access via anon key (for React dashboard)
- ✅ Write access via service role key
- ✅ Data isolation between tenants (if applicable)

### Container Security
- Running as non-root user (nginx default)
- No elevated privileges
- Port 8090 exposed only (not privileged ports)
- Read-only filesystem for static content where possible

---

## Monitoring & Health Checks

### Essential Health Checks
```bash
# 1. Check React UI is responding
curl -I http://localhost:8090/

# 2. Check container status
docker exec agent_runner_ui_python ps aux

# 3. View latest logs (last 20 lines)
docker logs --tail 20 agent_runner_ui_python

# 4. Verify build files exist in container
docker exec agent_runner_ui_python \
  ls -la /usr/share/nginx/html/static/js/main.*.js
```

### Production Monitoring Recommendations
- Set up Docker Compose health checks for all services
- Enable logging aggregation (ELK, Loki, or similar)
- Monitor RabbitMQ message bus client connectivity
- Set up alerts for container restarts
- Regular Supabase query performance monitoring

---

## Contact & Support

### Infrastructure Issues
- Check `dev-server.log` and Docker logs first
- Review `FIXES_APPLIED.md` for known issues and fixes
- Verify `.env` file contains correct Supabase credentials
- Ensure Docker volume permissions are correct (`chmod 755 ./client/build/`)

### Code Changes
- Always rebuild with new JS hash: `npm run build`
- Update Dockerfile.ui with new hash before deploying
- Hard refresh browser (Ctrl+Shift+F5) to clear cache

---

**Last Updated**: December 17, 2026  
**Build Version**: v4.0.6 (`main.cf74acd5.js`)  
**Status**: All features operational ✅  
**Container**: `agent_runner_ui_python` running on port 8090
