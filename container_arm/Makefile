.PHONY: \
	build build-clean start stop restart logs shell \
	test migrate revision upgrade downgrade \
	alembic-current alembic-history init-migration migration-test purge-data

MIGRATION_MSG ?= auto_migration
TEST_PATH ?= tests/

# Research Agent専用Compose Project
COMPOSE := $(shell (docker compose version >/dev/null 2>&1 && echo "docker compose -p research_agent_arm") || (docker-compose --version >/dev/null 2>&1 && echo "docker-compose -p research_agent_arm") || echo "docker-compose -p research_agent_arm")
TEST_COMPOSE := $(shell (docker compose version >/dev/null 2>&1 && echo "docker compose -f docker-compose.test.yml -p research_agent_test") || (docker-compose --version >/dev/null 2>&1 && echo "docker-compose -f docker-compose.test.yml -p research_agent_test") || echo "docker-compose -f docker-compose.test.yml -p research_agent_test")
MIGRATION_COMPOSE := $(shell (docker compose version >/dev/null 2>&1 && echo "docker compose -f docker-compose.test.yml -p research_agent_migration_test") || (docker-compose --version >/dev/null 2>&1 && echo "docker-compose -f docker-compose.test.yml -p research_agent_migration_test") || echo "docker-compose -f docker-compose.test.yml -p research_agent_migration_test")

init-migration:
	$(COMPOSE) exec api uv run alembic revision --autogenerate -m "init"

build:
	$(COMPOSE) down --remove-orphans
	$(COMPOSE) build --no-cache

build-clean:
	$(COMPOSE) down --remove-orphans
	$(COMPOSE) build --no-cache

purge-data:
	@test "$(CONFIRM_DATA_DELETE)" = "YES" || (echo "Set CONFIRM_DATA_DELETE=YES to remove persistent volumes."; exit 1)
	$(COMPOSE) down --volumes --remove-orphans

start:
	$(COMPOSE) up -d

stop:
	$(COMPOSE) down

restart:
	$(COMPOSE) restart

logs:
	$(COMPOSE) logs -f --tail=200

shell:
	$(COMPOSE) exec api bash

test:
	$(TEST_COMPOSE) exec test-runner uv run --locked --no-sync pytest $(TEST_PATH) -v

migration-test:
	$(MIGRATION_COMPOSE) down --volumes --remove-orphans
	$(MIGRATION_COMPOSE) --profile migration-test up --build --force-recreate --abort-on-container-exit --exit-code-from migration-runner; status=$$?; $(MIGRATION_COMPOSE) down --volumes --remove-orphans; exit $$status

revision:
	$(COMPOSE) exec api uv run alembic revision --autogenerate -m "$(MIGRATION_MSG)"

upgrade:
	$(COMPOSE) exec api uv run alembic upgrade head

downgrade:
	$(COMPOSE) exec api uv run alembic downgrade -1

alembic-current:
	$(COMPOSE) exec api uv run alembic current

alembic-history:
	$(COMPOSE) exec api uv run alembic history --verbose

mcp-shell:
	$(COMPOSE) exec mcp bash

mcp-test:
	$(COMPOSE) exec mcp uv run pytest tests -v

mcp-test-file:
	$(COMPOSE) exec mcp uv run pytest $(filter-out $@,$(MAKECMDGOALS)) -v

%:
	@: