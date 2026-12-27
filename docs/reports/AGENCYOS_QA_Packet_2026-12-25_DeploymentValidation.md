# AGENCYOS QA Packet - Deployment Validation

**Date**: 2026-12-25  
**Test Scope**: Initial Agent Runner UI Deployment (v4.0.0)  
**Tester**: Felix Montanez  
**Build Version**: agencyos_agents_v4.0.0-messagebus  

---

## ✅ Known Fixed Issues
| Issue | Status | Notes |
|-------|--------|-------|
| Nginx welcome page at localhost:8090/ | **FIXED** | React app now serving correctly via docker-compose revert to clean commit |

---

## 🧪 Minimum QA Test Cases

### 1. Frontend Accessibility
**URL**: `http://localhost:8090/`  
**Expected**: AgencyOS Compliance Dashboard loads  
**Steps**:
- [ ] Open browser and navigate to `http://localhost:8090/`
- [ ] Verify page title shows "AgencyOS Compliance Dashboard"
- [ ] Verify React app renders without JavaScript errors in console

---

### 2. User Registration (CRUD - Create)
**Endpoint**: `POST /auth/register`  
**Expected**: New scoped user created successfully  

**Test Data Example**:
```json
{
  "email": "qa.test.user@example.com",
  "password": "SecurePass123!",
  "name": "QA Test User",
  "scope": "agent_runner"
}
```

**Steps**:
- [ ] Navigate to Registration page (http://localhost:8090/#/register)
- [ ] Fill in form fields (email, password, name, scope)
- [ ] Submit registration
- [ ] Verify success message appears
- [ ] Check user is now logged in

**Validation Checks**:
```bash
# Manual verification or API test
curl -X POST http://localhost:8090/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "qa.test.user@example.com",
    "password": "SecurePass123!",
    "name": "QA Test User",
    "scope": "agent_runner"
  }'
```

**Expected Response**: HTTP 201 (Created) with user token

---

### 3. Auth Token Validity
**Endpoint**: `GET /auth/me`  
**Expected**: Returns authenticated user data  

**Steps**:
- [ ] Use saved token from registration in Authorization header
- [ ] Call `GET http://localhost:8090/auth/me` with valid Bearer token
- [ ] Verify response contains correct user email and scope

---

### 4. Topology View (SPA Routing)
**URL**: `http://localhost:8090/#/topology`  
**Expected**: Message bus topology diagram renders  

**Steps**:
- [ ] Navigate to http://localhost:8090/#/topology
- [ ] Verify page loads without errors
- [ ] Check that backend proxy is returning data (not 404)

---

### 5. Health Check Endpoint
**Endpoint**: `http://localhost:8090/health`  
**Expected**: Returns service health status  

**Steps**:
```bash
curl http://localhost:8090/health
```

**Expected Response**:
```json
{
  "status": "healthy",
  "version": "4.0.0",
  "services": {
    "rabbitmq": "healthy",
    "supabase": "healthy"
  }
}
```

---

### 6. WebSocket Connection (Optional)
**Endpoint**: `ws://localhost:8090/ws/`  
**Expected**: WebSocket connection establishes  

**Steps**:
- [ ] If app attempts auto-connect, verify no console errors
- [ ] Verify message broadcasting works in UI

---

### 7. Service Health Verification
Check all Docker containers are healthy:

```bash
docker compose ps | grep "healthy"
```

**Expected Status**: All services show `(healthy)` status

---

## 📊 Test Execution Checklist

| # | Test Case | Priority | Pass/Fail | Notes |
|---|-----------|----------|-----------|-------|
| 1 | Frontend loads at :8090 | P0 | ☐ | React app visible |
| 2 | User registration endpoint | P0 | ☐ | Create user works |
| 3 | Auth token validation | P0 | ☐ | Token auth functional |
| 4 | Topology page renders | P1 | ☐ | No 404 on /topology |
| 5 | Health check endpoint | P0 | ☐ | Returns healthy status |
| 6 | WebSocket connection | P2 | ☐ | Optional feature |
| 7 | All services healthy | P0 | ☐ | Docker compose ps clean |

---

## 🛠️ Test Setup Prerequisites

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new

# Build and start all services
docker compose up -d --build

# Wait for health checks (2-3 minutes)
sleep 90 && docker compose ps | grep healthy

# Verify React UI accessible
open http://localhost:8090/
```

---

## 🔧 Quick Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| "Connection refused" on port 8090 | Service not started | `docker compose up -d` |
| Blank page / no React app | Port wrong / nginx misconfig | Check container logs: `docker logs agent_runner_ui_python` |
| 404 on API endpoints | Proxy config missing | Verify message_bus_ui healthy, check nginx.conf |
| "MaxRetriesExceeded" | Backend not responding | Check dependency services (rabbitmq, supabase) |

---

## 📝 Notes & Observations

- **Primary UI Port**: 8090 (Agent Runner UI)
- **Backend API Port**: 5000 (Flask), proxied through nginx reverse proxy
- **Message Bus UI Port**: 8080 (internal API endpoint)
- All services share Docker network: `innerlight_net`

---

## ✅ Acceptance Criteria

**Deployment is ready for production if:**
1. ✅ React frontend accessible at http://localhost:8090/
2. ✅ User registration completes without errors
3. ✅ Authenticated session persists (token valid)
4. ✅ All P0 test cases pass
5. ✅ No console errors in browser DevTools

---

*Generated by Hermes Agent during initial deployment validation phase.*
