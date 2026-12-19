# AgencyOS v4.0.0 - Authorization Architecture
# Phase 3 Implementation - Development Makefile

.PHONY: help dev test build deploy clean validate docs lint format

help: ## Show this help message
	@echo 'AgencyOS v4.0.0 - Authorization Architecture'
	@echo ''
	@echo 'Available targets:'
	@grep -E '^[a-zA-Z][^:]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s
", $$1, $$2}'

dev: ## Start development environment
	@echo 'Starting AgencyOS development environment...'
	docker-compose -f docker-compose.dev.yml up -d
	@echo ''
	@echo 'Development environment started!'
	@echo 'Services available:'
	@echo '  - API Gateway: http://localhost:80'
	@echo '  - Token Service: http://localhost:8081'
	@echo '  - State Service: http://localhost:8082'
	@echo '  - Evidence Service: http://localhost:8083'
	@echo '  - Policy Service: http://localhost:8084'
	@echo '  - Identity Service: http://localhost:8085'
	@echo ''
	@echo 'To stop development environment, run: make stop'

stop: ## Stop development environment
	@echo 'Stopping AgencyOS development environment...'
	docker-compose -f docker-compose.dev.yml down
	@echo 'Development environment stopped.'

logs: ## View logs from all services
	docker-compose -f docker-compose.dev.yml logs -f

logs-service: SERVICE=## View logs from specific service
	docker-compose -f docker-compose.dev.yml logs -f $(SERVICE)

test: ## Run all tests
	@echo 'Running unit tests...'
	python -m pytest tests/unit/ -v --tb=short
	@echo ''
	@echo 'Running integration tests...'
	python -m pytest tests/integration/ -v --tb=short
	@echo ''
	@echo 'Running security tests...'
	python -m pytest tests/security/ -v --tb=short

test-coverage: ## Run tests with coverage report
	python -m pytest tests/ --cov=src --cov-report=html
	open coverage_html_report/index.html  # On Windows use: start coverage_html_report\index.html

build: ## Build all services
	@echo 'Building AgencyOS services...'
	docker-compose -f docker-compose.dev.yml build

build-service: SERVICE=## Build specific service
	docker-compose -f docker-compose.dev.yml build $(SERVICE)

deploy: ## Deploy to staging environment
	@echo 'Deploying to staging environment...'
	docker-compose -f docker-compose.staging.yml up -d
	@echo ''
	@echo 'Deployment complete!'

deploy-production: ## Deploy to production (requires approval)
	@echo 'WARNING: This will deploy to production!'
	@read -p "Are you sure? (y/N): " confirm; 	if echo "$$confirm" | grep -qi "^y$$"; then 		docker-compose -f docker-compose.prod.yml up -d; 		echo 'Production deployment complete!'; 	else 		echo 'Deployment cancelled.'; 	fi

clean: ## Clean development environment
	@echo 'Cleaning development environment...'
	docker-compose -f docker-compose.dev.yml down -v
	rm -rf dist/ build/ __pycache__/ .pytest_cache/
	@echo 'Cleanup complete.'

validate: ## Validate configuration and dependencies
	@echo 'Validating project configuration...'
	python verify_project.py
	@echo ''
	@echo 'Configuration validation complete!'

lint: ## Run linters
	flake8 src/ tests/ --count --select=E9,F63,F7,F82 --show-source --statistics
	isort --check-only src/ tests/
	bandit -r src/

format: ## Format code
	black src/ tests/
	isort src/ tests/

docs: ## Generate documentation
	sphinx-make html docs/source docs/build
	@echo 'Documentation generated in docs/build/'

migrate: ## Run database migrations
	python scripts/migrate.py up

migrate-down: ## Rollback last migration
	python scripts/migrate.py down

seed: ## Seed database with sample data
	python scripts/seed_data.py

watch: ## Start development with auto-reload
	@echo 'Starting development server with auto-reload...'
	watchmedo shell-command --patterns='*.py' --recursive --command="make dev" .

api-docs: ## Generate API documentation
	@echo 'Generating API documentation...'
	python scripts/generate_api_docs.py
	@echo 'API documentation generated in docs/api/'

security-scan: ## Run security scans
	bandit -r src/ -f json -o security_scan_results.json
	trivy fs ./ --skip-update --format template > security_scan_template.json
	@echo 'Security scan complete. Results in security_scan_results.json'

perf-test: ## Run performance tests
	python scripts/performance_tests.py
	@echo 'Performance tests complete. Results in reports/performance/'

audit: ## Run ADR audit
	python adr_audit.py

cleanup: ## Safe cleanup of temporary files
	python cleanup_project.py

verify: ## Verify project health
	python verify_project.py

init-db: ## Initialize database with schema
	docker-compose -f docker-compose.dev.yml exec postgres init_db.sh

shell-postgres: ## Open PostgreSQL shell
	docker-compose -f docker-compose.dev.yml exec postgres psql -U ${POSTGRES_USER:-agencyos} -d agencyos_auth

shell-redis: ## Open Redis CLI
	docker-compose -f docker-compose.dev.yml exec redis redis-cli

restart: ## Restart all services
	docker-compose -f docker-compose.dev.yml restart

rebuild: ## Rebuild and restart all services
	docker-compose -f docker-compose.dev.yml down -v
	docker-compose -f docker-compose.dev.yml up -d --build

# Environment setup helpers
setup-dev: ## Setup development environment
	@echo 'Setting up development environment...'
	cp .env.template .env
	@echo ''
	@echo 'Development environment setup complete!'
	@echo 'Remember to update .env with your configuration values.'
	@echo 'Then run: make dev'

# Performance profiling
profile: ## Start performance profiling
	python scripts/profile_services.py &
	make dev
	@echo 'Performance profiling started. Press Ctrl+C to stop and generate report.'

# Health checks
health: ## Check health of all services
	@echo 'Checking service health...'
	for service in token state evidence policy identity governance key-management anomaly-detection incident-response disaster-recovery; do 		echo -n "  $$service: " && 		curl -s http://localhost:80/health | jq . || echo "unreachable"; 	done

# Metrics and monitoring
metrics: ## View metrics
	python scripts/view_metrics.py

alerts: ## Configure alerts
	python scripts/configure_alerts.py

release: ## Create release bundle
	@echo 'Creating release bundle...'
	python scripts/create_release.py
	@echo 'Release bundle created in release-bundles/'
