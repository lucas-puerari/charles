# Day-to-day commands; `make` lists them. The pre-commit hook runs backend-check and/or frontend-check.

STATIC := backend/src/charles/static

.DEFAULT_GOAL := help
.PHONY: help install format check backend-check frontend-check build serve dev

help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 16

install: ## Dependencies (uv sync, npm ci) and the git hooks
	cd backend && uv sync
	cd frontend && npm ci
	git config core.hooksPath .githooks

format: ## Format and auto-fix the code
	cd backend && uv run ruff format src tests && uv run ruff check src tests --fix
	cd frontend && npm run format

check: backend-check frontend-check ## Lint and tests at 100% coverage: what must pass before a commit

backend-check: ## Backend only: ruff, mypy, lint-imports, pytest
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy src
	cd backend && uv run lint-imports
	cd backend && uv run pytest --cov

frontend-check: ## Frontend only: eslint, tsc, vitest
	cd frontend && npm run lint
	cd frontend && npm test

build: ## Export the console into the Python package, so `make serve` serves it
	cd frontend && npm run build
	rm -rf $(STATIC)
	cp -R frontend/out $(STATIC)

serve: ## Run Charles on 127.0.0.1:7777
	cd backend && uv run charles serve

dev: ## Console with hot reload on 127.0.0.1:3000 (needs `make serve`)
	cd frontend && npm run dev
