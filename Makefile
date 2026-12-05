# Neptune vs Neo4j parity lab. Run `make help` for the targets.
# Add PROFILE=neptune-local to also run the Floci Neptune emulator and the neptune-local backend.
SHELL := /bin/bash
UV ?= uv
COMPOSE ?= docker compose
PROFILE ?=

NEPTUNE_IMAGE := parity-lab/neptune-gremlin:3.8.1
REPORT_STEM := parity-report
PIVOT_STEM := pivot-probe
ifeq ($(PROFILE),neptune-local)
export PARITY_BACKENDS := neo4j,neo4j-opencypher,gremlin,neptune-local
REPORT_STEM := parity-report-neptune-local
PIVOT_STEM := pivot-probe-neptune-local
endif
PROFILE_ARGS := $(if $(PROFILE),--profile $(PROFILE))

.DEFAULT_GOAL := help
.PHONY: help env up down reset seed check backends lint fmt unit integration test report pivot audit-verify serve all neptune-image

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

env: ## Create .env with random local secrets (once)
	@python3 scripts/init_env.py

neptune-image: ## Build the Gremlin Server image Floci runs for each Neptune cluster
	docker build -q -t $(NEPTUNE_IMAGE) -f deploy/floci/Dockerfile.gremlin deploy/floci

up: env ## Start the stack and wait until healthy (PROFILE=neptune-local adds Floci and creates the cluster)
ifeq ($(PROFILE),neptune-local)
	$(MAKE) neptune-image
endif
	$(COMPOSE) $(PROFILE_ARGS) up -d --wait
ifeq ($(PROFILE),neptune-local)
	$(UV) run parity neptune-local up
endif

down: ## Stop the stack, including any Floci Neptune cluster (keeps the Neo4j volume)
	-@$(COMPOSE) --profile neptune-local ps --status running --services 2>/dev/null | grep -qx floci && $(UV) run parity neptune-local down || true
	$(COMPOSE) --profile neptune-local down

reset: ## Stop the stack and delete its volumes
	-@$(COMPOSE) --profile neptune-local ps --status running --services 2>/dev/null | grep -qx floci && $(UV) run parity neptune-local down || true
	$(COMPOSE) --profile neptune-local down -v

seed: ## Load the synthetic graph into every enabled backend
	$(UV) run parity seed

check: ## Classify every question against Neptune openCypher limits
	$(UV) run parity check

backends: ## List the registered backends and which are enabled
	$(UV) run parity backends

lint: ## Lint, format check and strict types
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run mypy

fmt: ## Format and auto-fix
	$(UV) run ruff format .
	$(UV) run ruff check --fix .

unit: ## Unit and offline contract tests (no Docker)
	$(UV) run pytest -m "not integration"

integration: ## Integration and live contract tests (needs make up and make seed)
	$(UV) run pytest -m integration

test: ## All tests (needs make up and make seed)
	$(UV) run pytest

report: ## Run the parity matrix and write results/$(REPORT_STEM).{json,md}
	$(UV) run parity report --stem $(REPORT_STEM)

pivot: ## Run the retrieval-pivot probe (raw leak vs. after the access layer) and write results/$(PIVOT_STEM).json
	$(UV) run parity pivot --stem $(PIVOT_STEM)

audit-verify: ## Check the audit log hash chain
	$(UV) run parity audit-verify

serve: ## Serve the HTTP API on 127.0.0.1:8090
	$(UV) run parity serve

all: up seed lint test report pivot audit-verify ## Everything, from a stopped stack to a fresh report
