# Neptune vs Neo4j parity lab. Run `make help` for the targets.
SHELL := /bin/bash
UV ?= uv
COMPOSE ?= docker compose

.DEFAULT_GOAL := help
.PHONY: help env up down reset seed check lint fmt unit integration test report audit-verify serve all

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

env: ## Create .env with random local secrets (once)
	@python3 scripts/init_env.py

up: env ## Start Neo4j, Gremlin Server and Keycloak, and wait until healthy
	$(COMPOSE) up -d --wait

down: ## Stop the stack (keeps the Neo4j volume)
	$(COMPOSE) down

reset: ## Stop the stack and delete its volumes
	$(COMPOSE) down -v

seed: ## Load the synthetic graph into Neo4j and Gremlin Server
	$(UV) run parity seed

check: ## Classify every question against Neptune openCypher limits
	$(UV) run parity check

lint: ## Lint, format check and strict types
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run mypy

fmt: ## Format and auto-fix
	$(UV) run ruff format .
	$(UV) run ruff check --fix .

unit: ## Unit tests (no Docker)
	$(UV) run pytest -m "not integration"

integration: ## Integration tests (needs make up and make seed)
	$(UV) run pytest -m integration

test: ## All tests (needs make up and make seed)
	$(UV) run pytest

report: ## Run the parity matrix and write results/parity-report.{json,md}
	$(UV) run parity report

audit-verify: ## Check the audit log hash chain
	$(UV) run parity audit-verify

serve: ## Serve the HTTP API on 127.0.0.1:8090
	$(UV) run parity serve

all: up seed lint test report audit-verify ## Everything, from a stopped stack to a fresh report
