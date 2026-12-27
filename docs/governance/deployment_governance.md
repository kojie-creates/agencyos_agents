# AgencyOS Deployment Governance & Operations

## 1. Operational Governance
### 1.1 Infrastructure Health
- **Health Check Requirement**: All deployments must pass the `GET /health` check with a `healthy` status for all core services (RabbitMQ, Supabase, API) before the UI is considered "Up."
- **Container Stability**: All Docker containers must be managed via `docker compose`. Manual `docker run` commands are prohibited in production environments.
- **Log Management**: Every service must output logs to `stdout`/`stderr`. No local file logging is permitted within containers to ensure visibility via the container engine.

## 2. Administrative Governance
### 2.1 User Scoping & Identity
- **Mandatory Scoping**: Every user registration MUST include a `scope` attribute. Default scopes are prohibited.
- **Scope Enforcement**: The backend must strictly validate that a user's scope matches the permissions of the endpoint they are accessing (e.g., an `agent_runner` cannot access `admin_dashboard`).
- **Registration Policy**: User registration must be rate-limited at the Gateway level to prevent brute-force account creation.

## 3. Security & Data Governance
### 3.1 Data Isolation
- **QA Environment**: No real user data or production secrets may enter the `agencyos_agents_new` workspace.
- **Credential Management**: Secrets (DB strings, API keys) must be injected via environment variables or `.env` files; they must never be hardcoded in scripts or configuration files.

## 4. Validation Standards
- **Proof of Work**: A deployment is only "Verified" when the Automated Validation Suite returns 100% success on P0 test cases.
- **Regression**: Any fix for a "Known Fixed Issue" must be added to the regression test suite immediately.
