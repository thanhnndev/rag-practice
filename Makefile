.PHONY: help \
	dev dev-gpu prod staging up down stop restart ps pull \
	prod-down prod-stop prod-restart prod-ps prod-rebuild prod-logs \
	build rebuild rebuild-no-cache recreate clean \
	logs logs-service logs-api logs-db logs-neo4j logs-redis logs-prod \
	shell api-shell db-shell neo4j-shell redis-cli \
	web-install web-dev web-build web-start web-lint web-test-e2e \
	health doctor \
	neo4j-init neo4j-migrate neo4j-sync neo4j-relationships neo4j-verify \
	backup restore \
	langfuse-up langfuse-logs langfuse-keys

# --- Langfuse shortcuts ---
langfuse-up:
	$(COMPOSE) up -d --wait langfuse langfuse-clickhouse langfuse-minio

langfuse-logs:
	$(COMPOSE) logs -f --tail=$(TAIL) langfuse

langfuse-keys:
	@echo "Get API keys from Langfuse UI: http://localhost:$(LANGFUSE_PORT) → Settings → Projects → API Keys"
	@echo "Then set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in $(ENV_FILE)"

ENV_FILE ?= .env
SERVICE ?= api-cpu
PROFILE ?= dev-cpu
TAIL ?= 100
DB_NAME ?= vbpl_db
BACKUP_DIR ?= backup
API_URL ?= http://localhost:27480

POSTGRES_LOCAL_HOST ?= localhost
POSTGRES_LOCAL_PORT ?= 27438
QDRANT_LOCAL_URL ?= http://localhost:27453
NEO4J_LOCAL_URI ?= bolt://localhost:27487
PROD_API_CONTAINER ?= vbpl_api_cpu

COMPOSE := docker compose --env-file $(ENV_FILE) -f compose.yaml
COMPOSE_DEV := $(COMPOSE) -f compose.dev.yaml
COMPOSE_PROD := docker compose --env-file $(ENV_FILE) -f compose.prod.yaml
UV_RUN_NEO4J := uv run --no-project --with neo4j --with python-dotenv
UV_RUN_MIGRATE := uv run --no-project --with sqlalchemy --with psycopg2-binary --with neo4j --with python-dotenv --with tqdm
UV_RUN_SYNC := uv run --no-project --with qdrant-client --with neo4j --with python-dotenv --with tqdm
WEB_DIR := web
BUN := bun

# Default target
help:
	@echo "VBPL AI - Docker Compose"
	@echo ""
	@echo "Lifecycle:"
	@echo "  make dev                  Start dev CPU stack with bind mount"
	@echo "  make dev-gpu              Start dev GPU stack with bind mount"
	@echo "  make prod                 Start production stack (Qdrant Cloud + VPS Postgres/Redis)"
	@echo "  make staging              Start staging stack"
	@echo "  make up PROFILE=dev-cpu   Start stack with an optional profile"
	@echo "  make down|stop|restart    Manage running services"
	@echo "  make ps                   Show service status"
	@echo ""
	@echo "Production (compose.prod.yaml):"
	@echo "  make prod                 Start production stack"
	@echo "  make prod-down            Stop and remove production containers"
	@echo "  make prod-stop            Stop production containers"
	@echo "  make prod-restart         Restart a production service"
	@echo "  make prod-ps              Show production status"
	@echo "  make prod-rebuild         Rebuild and restart production"
	@echo "  make prod-logs            Follow production logs"
	@echo ""
	@echo "Build / recreate:"
	@echo "  make build                Build images"
	@echo "  make rebuild              Build and restart services"
	@echo "  make rebuild-no-cache     No-cache rebuild for SERVICE=api-cpu"
	@echo "  make recreate             Build images and force-recreate containers"
	@echo "  make clean                Stop and remove project volumes"
	@echo ""
	@echo "Logs / shells:"
	@echo "  make logs                 Follow all logs"
	@echo "  make logs-prod            Follow production logs"
	@echo "  make logs-service SERVICE=neo4j"
	@echo "  make api-shell|db-shell|neo4j-shell|redis-cli"
	@echo ""
	@echo "Web:"
	@echo "  make web-install          Install frontend dependencies"
	@echo "  make web-dev              Start Next.js dev server"
	@echo "  make web-build            Build Next.js app"
	@echo "  make web-start            Start built Next.js app"
	@echo "  make web-lint             Run frontend lint"
	@echo "  make web-test-e2e         Run Playwright e2e tests"
	@echo ""
	@echo "Health / diagnostics:"
	@echo "  make health               Check service status and API endpoints"
	@echo "  make doctor               Check local tools and environment"
	@echo ""
	@echo "Neo4j:"
	@echo "  make neo4j-init           Initialize Neo4j schema/indexes"
	@echo "  make neo4j-migrate        Migrate PostgreSQL documents to Neo4j"
	@echo "  make neo4j-sync           Link chunks to documents (PART_OF); run after migrate + Qdrant ingest"
	@echo "  make neo4j-relationships  Extract doc-doc edges (AMENDS, BASED_ON, ...) into Neo4j"
	@echo "  make neo4j-verify         Sample-check Qdrant/Neo4j chunk ID alignment"
	@echo "  GraphRAG pipeline (host ports): neo4j-init → neo4j-migrate → neo4j-sync → neo4j-relationships"
	@echo ""
	@echo "Backup / restore:"
	@echo "  make backup               Backup PostgreSQL to $(BACKUP_DIR)"
	@echo "  make restore FILE=backup/vbpl_db_YYYYmmdd_HHMMSS.sql"
	@echo ""
	@echo "Langfuse (observability):"
	@echo "  make langfuse-up          Start Langfuse + ClickHouse + MinIO"
	@echo "  make langfuse-logs        Follow Langfuse logs"
	@echo "  make langfuse-keys        Print instructions for getting API keys"

# Dev
# compose.dev.yaml adds bind mount (.:/app) for hot reload.
dev:
	$(COMPOSE_DEV) --profile dev-cpu up -d --wait

dev-gpu:
	$(COMPOSE_DEV) --profile dev-gpu up -d --wait

# Prod / staging
# Prod: separate compose file (compose.prod.yaml) — Qdrant Cloud + VPS Postgres/Redis.
prod:
	$(COMPOSE_PROD) up -d --wait

staging:
	$(COMPOSE) --profile staging up -d --wait

up:
	$(COMPOSE) --profile $(PROFILE) up -d --wait

down:
	$(COMPOSE) down

stop:
	$(COMPOSE) stop

restart:
	$(COMPOSE) restart $(SERVICE)

ps:
	$(COMPOSE) ps

# Production-specific lifecycle (uses compose.prod.yaml)
prod-down:
	$(COMPOSE_PROD) down

prod-stop:
	$(COMPOSE_PROD) stop

prod-restart:
	$(COMPOSE_PROD) restart $(SERVICE)

prod-ps:
	$(COMPOSE_PROD) ps

prod-rebuild:
	$(COMPOSE_PROD) up -d --build --wait

prod-logs:
	$(COMPOSE_PROD) logs -f --tail=$(TAIL)

pull:
	$(COMPOSE) pull

# Build / recreate
build:
	$(COMPOSE) build

rebuild:
	$(COMPOSE) up -d --build --wait

rebuild-no-cache:
	$(COMPOSE) build --no-cache --pull $(SERVICE)
	$(COMPOSE) up -d --wait $(SERVICE)

recreate:
	$(COMPOSE) up -d --build --force-recreate --wait

clean:
	$(COMPOSE) down -v

# Logs / shells
logs:
	$(COMPOSE) logs -f --tail=$(TAIL)

logs-service:
	$(COMPOSE) logs -f --tail=$(TAIL) $(SERVICE)

logs-api:
	$(COMPOSE) logs -f --tail=$(TAIL) api-cpu

logs-db:
	$(COMPOSE) logs -f --tail=$(TAIL) db

logs-neo4j:
	$(COMPOSE) logs -f --tail=$(TAIL) neo4j

logs-redis:
	$(COMPOSE) logs -f --tail=$(TAIL) redis

logs-prod:
	$(COMPOSE_PROD) logs -f --tail=$(TAIL)

shell:
	$(COMPOSE) exec $(SERVICE) sh

api-shell:
	$(COMPOSE) exec api-cpu sh

db-shell:
	$(COMPOSE) exec db sh -lc 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

neo4j-shell:
	$(COMPOSE) exec neo4j sh -lc '/var/lib/neo4j/bin/cypher-shell -u neo4j -p "$${NEO4J_AUTH#neo4j/}"'

redis-cli:
	$(COMPOSE) exec redis redis-cli

# Web
web-install:
	cd $(WEB_DIR) && $(BUN) install

web-dev:
	cd $(WEB_DIR) && $(BUN) run dev

web-build:
	cd $(WEB_DIR) && $(BUN) run build

web-start:
	cd $(WEB_DIR) && $(BUN) run start

web-lint:
	cd $(WEB_DIR) && $(BUN) run lint

web-test-e2e:
	cd $(WEB_DIR) && $(BUN) run test:e2e

# Health / diagnostics
health:
	@$(COMPOSE) ps
	@echo ""
	@echo "Checking endpoints..."
	@curl -4 -sf $(API_URL)/health > /dev/null 2>&1 && echo "OK  Health $(API_URL)/health" || echo "ERR Health not responding: $(API_URL)/health"

doctor:
	@echo "Checking local tools and environment..."
	@command -v docker >/dev/null 2>&1 && echo "OK  docker" || echo "ERR docker not found"
	@docker compose version >/dev/null 2>&1 && echo "OK  docker compose" || echo "ERR docker compose not available"
	@command -v uv >/dev/null 2>&1 && echo "OK  uv" || echo "ERR uv not found"
	@if [ -d web ]; then command -v bun >/dev/null 2>&1 && echo "OK  bun" || echo "WARN bun not found; web uses bun.lock"; fi
	@if [ -f "$(ENV_FILE)" ]; then echo "OK  env file: $(ENV_FILE)"; else echo "WARN missing env file: $(ENV_FILE)"; fi
	@echo ""
	@$(COMPOSE) ps || true

# Neo4j / GraphRAG operations (run inside container; inherits compose env)
neo4j-init:
	docker exec $(PROD_API_CONTAINER) python scripts/neo4j/init_graph_schema.py

neo4j-migrate:
	docker exec $(PROD_API_CONTAINER) python scripts/neo4j/migrate_to_neo4j.py

neo4j-sync:
	docker exec $(PROD_API_CONTAINER) python scripts/neo4j/sync_qdrant_to_neo4j.py

neo4j-relationships:
	docker exec $(PROD_API_CONTAINER) python scripts/neo4j/extract_doc_relationships.py

neo4j-verify:
	docker exec $(PROD_API_CONTAINER) python scripts/neo4j/verify_alignment.py

# Backup / restore
backup:
	@mkdir -p $(BACKUP_DIR)
	@TIMESTAMP=$$(date +%Y%m%d_%H%M%S) && \
	$(COMPOSE) exec -T db sh -lc 'pg_dump -U "$$POSTGRES_USER" "$$POSTGRES_DB"' > $(BACKUP_DIR)/$(DB_NAME)_$$TIMESTAMP.sql && \
	echo "Done: $(BACKUP_DIR)/$(DB_NAME)_$$TIMESTAMP.sql"

restore:
	@if [ -z "$(FILE)" ]; then \
		echo "Usage: make restore FILE=backup/vbpl_db_20250101_120000.sql"; \
		exit 1; \
	fi
	@echo "Restoring from $(FILE)..."
	@$(COMPOSE) exec -T db sh -lc 'psql -U "$$POSTGRES_USER" "$$POSTGRES_DB"' < "$(FILE)"
	@echo "Done"
