# SPDX-License-Identifier: AGPL-3.0-only

# Halewise – developer commands. Run `make help` for the list.
#
# Variables:
#   MODULES=a,b     restrict pytest to the architecture tests and the tests of these modules (default: all)
#
# Git hook (once per clone/worktree): git config core.hooksPath .githooks

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help
MAKEFLAGS += --no-print-directory

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
BACKEND := $(ROOT)/backend
FRONTEND := $(ROOT)/frontend
export PATH := $(HOME)/.local/bin:$(PATH)

UV ?= uv
RUN := $(UV) run --frozen

MODULES ?=
comma := ,
PYTEST_TARGETS = $(if $(MODULES),tests/architecture $(patsubst $(BACKEND)/%,%,$(foreach m,$(subst $(comma), ,$(MODULES)),$(wildcard $(BACKEND)/tests/modules/$(m)))),)

DEMO_DB ?= halewise_demo
DEMO_DATA := $(ROOT)/data/demo

GITLEAKS_IMAGE ?= zricethezav/gitleaks:v8.24.0
GITLEAKS_ARGS := --redact --no-banner

.PHONY: help sync check check-fast check-backend check-frontend lint format types imports test test-unit \
	contracts contracts-check diagrams diagrams-check secrets dev demo demo-reset screenshots container container-down container-logs \
	db-start db-stop db-status db-ensure

help: ## show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-16s %s\n", $$1, $$2}'

sync: ## install backend (dev) and frontend dependencies
	cd $(BACKEND) && $(UV) sync --frozen --group dev
	cd $(FRONTEND) && npm ci

check: check-backend check-frontend contracts-check diagrams-check ## everything (CI runs the same)

check-fast: lint types imports test-unit contracts-check ## pre-push: no database, no frontend

check-backend: lint types imports test ## ruff, pyright, import rules, pytest (starts the dev DB if needed)

lint: ## ruff lint and format check
	cd $(BACKEND) && $(RUN) ruff check . && $(RUN) ruff format --check .

format: ## apply ruff formatting/autofixes and prettier
	cd $(BACKEND) && $(RUN) ruff format . && $(RUN) ruff check --fix .
	cd $(FRONTEND) && npx prettier --write . >/dev/null

types: ## pyright (standard mode)
	cd $(BACKEND) && $(RUN) pyright

imports: ## import-linter layer contracts
	cd $(BACKEND) && $(RUN) lint-imports

test: db-ensure ## pytest incl. database tests (MODULES=a,b restricts)
	cd $(BACKEND) && { $(RUN) pytest $(PYTEST_TARGETS) || [ $$? -eq 5 ]; }

test-unit: ## pytest without database tests
	cd $(BACKEND) && { $(RUN) pytest -m "not db" $(PYTEST_TARGETS) || [ $$? -eq 5 ]; }

check-frontend: ## frontend: API types vs contracts, tsc, eslint (incl. boundaries), prettier, vitest
	cd $(FRONTEND) && { [ -d node_modules ] || npm ci; } && npm run check

contracts: ## regenerate contracts/ (OpenAPI and tools per module) and the frontend API types
	cd $(BACKEND) && $(RUN) halewise contracts
	cd $(FRONTEND) && { [ -d node_modules ] || npm ci; } && npm run gen:api

contracts-check: ## fail if contracts/ is not what the code generates
	cd $(BACKEND) && $(RUN) halewise contracts
	@cd $(ROOT); \
	if ! git diff --quiet -- contracts || [ -n "$$(git ls-files --others --exclude-standard -- contracts)" ]; then \
	  git status --short -- contracts; \
	  echo "contracts-check: contracts/ is out of date - run 'make contracts' and commit the result" >&2; exit 1; \
	fi

diagrams: ## regenerate the architecture diagrams in docs/architecture/generated/
	cd $(BACKEND) && $(RUN) python -m halewise.devtools.gen_diagrams

diagrams-check: ## fail if the generated diagrams are out of date
	cd $(BACKEND) && $(RUN) python -m halewise.devtools.gen_diagrams --check

secrets: ## secret scan with gitleaks: git history and working tree (local binary, otherwise Docker)
	@if command -v gitleaks >/dev/null 2>&1; then \
	  gitleaks git $(ROOT) $(GITLEAKS_ARGS) && gitleaks dir $(ROOT) $(GITLEAKS_ARGS); \
	else \
	  docker run --rm -v "$(ROOT):/repo:ro" $(GITLEAKS_IMAGE) git /repo $(GITLEAKS_ARGS) && \
	  docker run --rm -v "$(ROOT):/repo:ro" $(GITLEAKS_IMAGE) dir /repo $(GITLEAKS_ARGS); \
	fi

dev: db-start ## run the backend (auto-reload) and the frontend dev server (http://localhost:5173)
	@export HALEWISE_DATABASE_URL="$${HALEWISE_DATABASE_URL:-$$($(ROOT)/scripts/dev-db.sh url)}"; \
	export HALEWISE_PROFILE="$${HALEWISE_PROFILE:-dev}"; \
	trap 'kill 0' EXIT; \
	( cd $(BACKEND) && $(RUN) halewise serve --reload ) & \
	( cd $(FRONTEND) && npm run dev ) & \
	wait

demo: db-start ## run a demo instance with fictitious data, seeded on first start (http://localhost:5173, docs/demo.md)
	@if [ "$$($(ROOT)/scripts/dev-db.sh psql -tAc "SELECT 1 FROM pg_database WHERE datname = '$(DEMO_DB)'")" != "1" ]; then \
	  $(ROOT)/scripts/dev-db.sh psql -qc 'CREATE DATABASE "$(DEMO_DB)"'; \
	fi
	@export HALEWISE_PROFILE=demo HALEWISE_DATA_DIR="$(DEMO_DATA)" \
	  HALEWISE_DATABASE_URL="$$($(ROOT)/scripts/dev-db.sh url $(DEMO_DB))"; \
	( cd $(BACKEND) && $(RUN) halewise demo-seed --if-empty ); \
	trap 'kill 0' EXIT; \
	( cd $(BACKEND) && $(RUN) halewise serve ) & \
	( cd $(FRONTEND) && npm run dev ) & \
	wait

demo-reset: ## delete the demo database and its photos (the next "make demo" seeds again)
	$(ROOT)/scripts/dev-db.sh psql -qc 'DROP DATABASE IF EXISTS "$(DEMO_DB)" WITH (FORCE)'
	rm -rf "$(DEMO_DATA)"

screenshots: ## README images in docs/images/: demo screenshots (throw-away database) and diagrams, via Playwright
	$(ROOT)/scripts/screenshots.sh

container: ## build the production image and run it locally with Postgres (http://localhost:8090)
	$(ROOT)/scripts/local-container.sh up

container-down: ## stop the local container (data stays; "scripts/local-container.sh reset" deletes it)
	$(ROOT)/scripts/local-container.sh down

container-logs: ## follow the log of the local container
	$(ROOT)/scripts/local-container.sh logs

db-start: ## start the dev/test database (127.0.0.1:55433)
	$(ROOT)/scripts/dev-db.sh start

db-stop: ## stop the dev/test database
	$(ROOT)/scripts/dev-db.sh stop

db-status: ## show the dev/test database status and URL
	$(ROOT)/scripts/dev-db.sh status

db-ensure:
	@if [ -z "$${HALEWISE_TEST_DATABASE_URL:-}" ]; then $(ROOT)/scripts/dev-db.sh start; fi
