.DEFAULT_GOAL := help
SHELL := /bin/bash

COMPOSE_LOCAL   := docker compose -f docker-compose.local.yml
COMPOSE_PROD    := docker compose --env-file .env.prod -f docker-compose.prod.yml
BUN             := $(shell command -v bun 2>/dev/null || echo /home/musfiq/.bun/bin/bun)

SERVICE ?=
TAG     ?= latest

.PHONY: help \
	up up-build down down-v restart ps logs logs-be logs-fe logs-wk health \
	migrate seed ingest \
	test-be test-fe eval eval-live load-test crash-test red-team \
	lint typecheck build check \
	prod-up prod-build prod-deploy prod-down prod-logs rollback \
	tf-init tf-plan tf-apply

##@ General
help: ## Show this help message
	@awk 'BEGIN {FS = ":.*##"; printf "\n\033[1mBhoroshaDesk Makefile\033[0m\n"} \
		/^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2 } \
		/^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) }' $(MAKEFILE_LIST)
	@echo ""

##@ Local Docker Stack (http://localhost:3005 & http://localhost:8005)
up: ## Start local stack in background
	$(COMPOSE_LOCAL) up -d

up-build: ## Build and start local stack in background
	$(COMPOSE_LOCAL) up -d --build

down: ## Stop local stack (keeps volumes)
	$(COMPOSE_LOCAL) down

down-v: ## Stop local stack and remove volumes (destructive)
	$(COMPOSE_LOCAL) down -v

restart: ## Restart all or SERVICE=<name>
	$(COMPOSE_LOCAL) restart $(SERVICE)

ps: ## Show local container status
	$(COMPOSE_LOCAL) ps

logs: ## Tail local logs (optional SERVICE=<name>)
	$(COMPOSE_LOCAL) logs -f --tail=100 $(SERVICE)

logs-be: ## Tail backend logs
	$(COMPOSE_LOCAL) logs -f --tail=100 backend

logs-fe: ## Tail frontend logs
	$(COMPOSE_LOCAL) logs -f --tail=100 frontend

logs-wk: ## Tail refund worker logs
	$(COMPOSE_LOCAL) logs -f --tail=100 worker

health: ## Check health & readiness endpoints
	@curl -sf http://localhost:8005/healthz && echo ""
	@curl -sf http://localhost:8005/readyz && echo ""
	@curl -sf http://localhost:9005/refunds | head -c 120 && echo ""

##@ Database & Seed
migrate: ## Run Alembic migrations
	$(COMPOSE_LOCAL) exec backend alembic upgrade head

seed: ## Seed plans, features, RBAC, brands, policies, and orders
	$(COMPOSE_LOCAL) exec backend python -m app.services.seed

ingest: ## Run CSV order ingestion and refresh cleaning report
	$(COMPOSE_LOCAL) exec backend python -m app.services.ingestion

##@ Testing, Evaluation & Chaos
test-be: ## Run backend pytest suite (RLS, ingestion, safety, RBAC)
	$(COMPOSE_LOCAL) exec backend pytest -v

eval: ## Run 32-case deterministic eval suite (CI gate)
	$(COMPOSE_LOCAL) exec backend python -m evals.runner --mode deterministic --out /deliverables/eval-report.md

eval-live: ## Run eval suite against live Gemini/DeepSeek keys
	$(COMPOSE_LOCAL) exec backend python -m evals.runner --mode live --out /deliverables/eval-report-live.md

load-test: ## Run 50-concurrent webhook & dual-approver load test
	$(COMPOSE_LOCAL) exec backend python -m evals.load_test --out /deliverables/load-test-report.md

crash-test: ## Kill worker mid-refund and verify exact-once recovery
	python3 backend/evals/crash_test.py

red-team: ## Run automated prompt-injection & data-leak red-team
	$(COMPOSE_LOCAL) exec backend python -m evals.red_team --out /deliverables/red-team-report.md

test-fe: ## Run frontend Vitest unit tests
	cd frontend && $(BUN) run test

##@ Quality & Build
lint: ## Run backend ruff + frontend eslint
	$(COMPOSE_LOCAL) exec backend ruff check app tests evals
	cd frontend && $(BUN) run lint

typecheck: ## Run frontend TypeScript check
	cd frontend && $(BUN) run typecheck

build: ## Build frontend production bundle
	cd frontend && $(BUN) run build

check: lint typecheck test-be test-fe eval ## Run full local CI gate

##@ Production (VPS + Traefik)
prod-build: ## Build production images tagged with TAG
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) build

prod-up: ## Start production stack
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) up -d

prod-deploy: ## Deploy specific TAG with migrations and readiness check
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) pull
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) up -d --no-build postgres redis mock-payments
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) run --rm --no-deps backend sh -c "alembic upgrade head && python -m app.services.seed"
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) up -d --no-build
	curl -sf https://bhoroshadesk.musfiqdehan.com/readyz

prod-down: ## Stop production stack
	$(COMPOSE_PROD) down

prod-logs: ## Tail production logs
	$(COMPOSE_PROD) logs -f --tail=100 $(SERVICE)

rollback: ## Roll back production to previous IMAGE_TAG (usage: make rollback TAG=<sha>)
	@test -n "$(TAG)" && test "$(TAG)" != "latest" || (echo "Provide TAG=<previous-sha>" && exit 1)
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) pull
	IMAGE_TAG=$(TAG) $(COMPOSE_PROD) up -d --no-build
	@for i in $$(seq 1 15); do \
		curl -sf https://bhoroshadesk.musfiqdehan.com/readyz && echo "Rollback to $(TAG) healthy" && exit 0; \
		sleep 2; \
	done; echo "Rollback health check failed!" && exit 1

##@ Infrastructure as Code (Terraform — Cloudflare DNS + R2)
tf-init: ## Initialize Terraform providers
	cd infra/terraform && terraform init

tf-plan: ## Preview Cloudflare DNS and R2 changes
	cd infra/terraform && terraform plan

tf-apply: ## Apply Cloudflare DNS and R2 changes
	cd infra/terraform && terraform apply
