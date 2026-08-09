# ============================================================
# Citizen AI Engine — Development Task Runner
# ============================================================

.PHONY: help install run test lint format typecheck docker-build docker-run clean

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ── Setup ──────────────────────────────────────────────────

install: ## Install dependencies (including dev)
	pip install -e ".[dev]"

install-all: ## Install all optional dependencies
	pip install -e ".[dev,kafka,browser,observability]"

# ── Development ────────────────────────────────────────────

run: ## Run the development server
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# ── Quality ────────────────────────────────────────────────

lint: ## Run linter
	ruff check app/ tests/

format: ## Format code
	ruff format app/ tests/

format-check: ## Check code formatting
	ruff format --check app/ tests/

typecheck: ## Run type checker
	mypy app/

# ── Testing ────────────────────────────────────────────────

test: ## Run all tests
	pytest tests/ -v

test-unit: ## Run unit tests only
	pytest tests/unit/ -v

test-integration: ## Run integration tests only
	pytest tests/integration/ -v

test-e2e: ## Run end-to-end tests only
	pytest tests/e2e/ -v

test-cov: ## Run tests with coverage report
	pytest tests/ --cov=app --cov-report=term-missing --cov-report=html

# ── Docker ─────────────────────────────────────────────────

docker-build: ## Build the Docker image
	docker build -t citizen-ai-engine:latest .

docker-run: ## Run the Docker container
	docker run --rm -p 8000:8000 --env-file .env citizen-ai-engine:latest

dev-services-up: ## Start local development services
	docker compose -f docker-compose.dev.yml up -d

dev-services-down: ## Stop local development services
	docker compose -f docker-compose.dev.yml down

# ── Maintenance ────────────────────────────────────────────

clean: ## Clean build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name .coverage -delete 2>/dev/null || true
