# Testing Guide - AgencyOS Compliance Engine

## Running Tests

### 🧪 Quick Start (Safe to Run Anytime)

```bash
# Run MQ Integration Tests (Production-ready, no dependencies)
pytest tests/unit/mq_integration/test_runner_mq.py -v

# Run Evidence Store Unit Tests (Requires MockDBGateway)
pytest tests/unit/test_evidence_store.py -v

# Run all unit tests (except deprecated pre-exist tests)
pytest tests/unit/ -v
```

### ⚠️ Integration Tests (Need Supabase Credentials)

```bash
# Only run when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set
pytest tests/integration/ -v --tb=short
```

**Skip if credentials not configured:**

```bash
pytest tests/integration/test_state_service_integration.py -v -k "not skip"
```

### 📊 Full Test Suite

```bash
# All tests except deprecated pre-exist folder
pytest tests/unit/ -v --tb=short

# OR include all (pre-exist will be skipped automatically)
pytest tests/ -v --tb=short
```

---

## Test Results Summary

### ✅ Unit Tests (Production-Ready)

| File                                          | Tests | Status     | CI/CD Ready |
| --------------------------------------------- | ----- | ---------- | ----------- |
| `tests/unit/mq_integration/test_runner_mq.py` | 7     | ✅ PASSING | Yes         |
| `tests/unit/test_evidence_store.py`           | 3     | ✅ PASSING | Yes         |

**Total Unit Tests:** 10/10 Passing

### ⏭️ Integration Tests (Conditional)

| File                                                  | Tests    | Status               | Notes                        |
| ----------------------------------------------------- | -------- | -------------------- | ---------------------------- |
| `tests/integration/test_state_service_integration.py` | Variable | ⚠️ Needs Credentials | Skip if SUPABASE_URL not set |

**Total Integration Tests:** 0/0 Running (depends on environment)

### 📦 Deprecated Tests (Automatically Skipped)

| File                          | Status     | Reason                  |
| ----------------------------- | ---------- | ----------------------- |
| `tests/pre-exist/*` (4 files) | ⏭️ Skipped | Legacy from pre-Phase 1 |

---

## Quick Test Commands

### Development

```bash
# Run all unit tests with verbose output
pytest tests/unit/ -v --tb=short

# Run specific test file
pytest tests/unit/mq_integration/test_runner_mq.py::TestRunnerMQIntegration::test_connect_success -v

# Watch mode (if pytest-watch installed)
ptw
```

### CI/CD Pipeline

```bash
# Full test suite for deployment
pytest tests/ -v --tb=short

# Generate coverage report
pytest tests/unit/ --cov=src --cov-report=html

# Run only production-ready tests (exclude integration until credentials configured)
pytest tests/unit/ -v --ignore=tests/integration/
```

---

## Test Architecture

### Test Locations

- **Unit Tests:** `tests/unit/` - Core business logic, services, validators
- **Integration Tests:** `tests/integration/` - Full workflow with database
- **MQ Integration:** `tests/unit/mq_integration/` - RabbitMQ message handling (production-ready)

### Mock Infrastructure

- `src/core/db_gateway.py` provides:
  - `MockDBGateway` - For unit testing without database
  - `SupabaseDatabaseGateway` - For integration testing with live database

---

## pytest Configuration

**Settings:** (`pytest.ini`)

```ini
asyncio_mode = auto
asyncio_default_fixture_loop_scope = function
testpaths = tests/
pythonpath = .
addopts = -v
```

**Markers:**

- `@pytest.mark.asyncio` - Async tests
- `@pytest.mark.skip(reason="...")` - Skipped tests (deprecated)
- `@pytest.mark.integration` - Integration tests requiring credentials

---

## Debugging Test Failures

### Common Issues & Fixes

**1. Import Errors:**

```bash
# Ensure PYTHONPATH includes project root
PYTHONPATH=. pytest tests/ -v
```

**2. Async Fixture Issues:**

```bash
# Make sure async tests have @pytest.mark.asyncio decorator
```

**3. Database Connection Fails:**

```bash
# Skip integration tests when credentials not set
pytest tests/unit/ --ignore=tests/integration/
```

### View Test Output Details

```bash
# Full traceback
pytest tests/ -v --tb=long

# Show output and logging
pytest tests/ -v -s

# Run slowest tests first
pytest tests/ --order-scope=count:reversed
```

---

## Coverage Report

Generate code coverage for unit tests:

```bash
pytest tests/unit/ --cov=src --cov-report=term-missing --cov-report=html

# Open HTML report in browser (Windows)
start .coverage_html
```

---

## Continuous Integration Checklist

### Pre-Deployment Verification

- [ ] All unit tests passing (`tests/unit/`)
- [ ] MQ integration tests passing (`tests/unit/mq_integration/`)
- [ ] Evidence store tests passing (`tests/unit/test_evidence_store.py`)
- [ ] No deprecated test failures (pre-exist folder skipped)

### CI/CD Configuration

- Add to `.github/workflows/ci.yml` or equivalent:
  ```yaml
  jobs:
    test:
      runs-on: ubuntu-latest
      steps:
        - uses: actions/checkout@v3
        - name: Set up Python
          uses: actions/setup-python@v4
          with:
            python-version: "3.14"
        - name: Install dependencies
          run: |
            pip install -r requirements.txt
            pip install pytest pytest-cov
        - name: Run unit tests
          run: |
            PYTHONPATH=. pytest tests/unit/ -v --tb=short
        - name: Run MQ integration tests
          run: |
            PYTHONPATH=. pytest tests/unit/mq_integration/test_runner_mq.py -v
  ```

---

## Environment Variables for Tests

### Required (for integration tests):

```bash
SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key_here
```

### Optional (for RabbitMQ integration tests):

```bash
RABBITMQ_HOST=192.168.68.106
RABBITMQ_PORT=5672
RABBITMQ_USER=isig_admin
RABBITMQ_VHOST=ISIG_AgentGateway_v4
```

---

## Notes

- **MQ Tests are production-ready** - Can be included in CI/CD immediately
- **Evidence Store tests use MockDBGateway** - No database required
- **Pre-exist tests deprecated** - Automatically skipped with `@pytest.mark.skip`
- **Integration tests skip when credentials missing** - Won't break CI without Supabase

---

_Last updated: December 3, 2026_
