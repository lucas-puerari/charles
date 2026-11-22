# Every action has a backend-* and a frontend-* target; the unprefixed one runs both.
# `make help` lists them.

STATIC := backend/src/charles/static

.PHONY: help install hooks format lint test check build clean serve dev \
	backend-install backend-format backend-lint backend-test backend-check backend-build backend-serve \
	frontend-install frontend-format frontend-lint frontend-test frontend-check frontend-build frontend-dev

help:
	@echo "Usage: make <target>"
	@echo ""
	@echo "  install     Install dependencies (uv sync, npm ci) and the git hooks"
	@echo "  hooks       Use the versioned git hooks in .githooks (pre-commit runs check)"
	@echo "  format      Format and auto-fix the code (ruff, eslint --fix)"
	@echo "  lint        Check style, types and layers without changing files (ruff, mypy, lint-imports, eslint, tsc)"
	@echo "  test        Run the tests with coverage (pytest, vitest)"
	@echo "  check       lint + test: what must pass before a commit (the pre-commit hook runs it)"
	@echo "  build       Static console export, copied into the Python package, then the wheel"
	@echo "  clean       Remove build outputs"
	@echo "  serve       Run the platform on 127.0.0.1:7777 (serves the built console)"
	@echo "  dev         Run the console with hot reload on 127.0.0.1:3000 (needs \`make serve\`)"
	@echo ""
	@echo "Each of install, format, lint, test, check and build also exists as backend-<target> and frontend-<target>."

# ------------------------------------------------------------------------------------------------ all

install: backend-install frontend-install hooks
format: backend-format frontend-format
lint: backend-lint frontend-lint
test: backend-test frontend-test
check: lint test
build: frontend-build backend-build
serve: backend-serve
dev: frontend-dev

# Git runs .githooks/pre-commit before every commit; it runs the check of the side(s) the commit touches.
hooks:
	git config core.hooksPath .githooks

clean:
	rm -rf backend/dist $(STATIC) frontend/out frontend/.next frontend/coverage

# -------------------------------------------------------------------------------------------- backend

backend-install:
	cd backend && uv sync

backend-format:
	cd backend && uv run ruff format src tests
	cd backend && uv run ruff check src tests --fix

backend-lint:
	cd backend && uv run ruff format --check src tests
	cd backend && uv run ruff check src tests
	cd backend && uv run mypy src
	cd backend && uv run lint-imports

backend-test:
	cd backend && uv run pytest --cov

backend-check: backend-lint backend-test

# The wheel ships the console exported by frontend-build (see `build`).
backend-build:
	cd backend && uv build

backend-serve:
	cd backend && uv run charles serve

# ------------------------------------------------------------------------------------------- frontend

frontend-install:
	cd frontend && npm ci

frontend-format:
	cd frontend && npm run format

frontend-lint:
	cd frontend && npm run lint

frontend-test:
	cd frontend && npm test

frontend-check: frontend-lint frontend-test

# Static export of the console, copied into the Python package so `charles serve` serves it.
frontend-build:
	cd frontend && npm run build
	rm -rf $(STATIC)
	cp -R frontend/out $(STATIC)

frontend-dev:
	cd frontend && npm run dev
