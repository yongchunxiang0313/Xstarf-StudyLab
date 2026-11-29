BUN := infrastructure/tooling/bun.sh
LOCAL_FIRST_COMPOSE := infrastructure/deployment/compose/local-first.compose.yaml
SERVER_COMPOSE := -f infrastructure/deployment/compose/server.compose.yaml -f infrastructure/deployment/compose/server.build.yaml
TEST_COMPOSE := infrastructure/deployment/compose/test.compose.yaml

.PHONY: web-install web-check web-test web-build local-first-up local-first-down release-local-first \
	api-test server-secrets server-up server-down server-backup release-server

web-install:
	$(BUN) install --frozen-lockfile

web-check:
	$(BUN) run typecheck
	$(BUN) run lint

web-test:
	$(BUN) run test

web-build:
	$(BUN) run build

local-first-up:
	docker compose -f $(LOCAL_FIRST_COMPOSE) up -d

local-first-down:
	docker compose -f $(LOCAL_FIRST_COMPOSE) down

release-local-first:
	infrastructure/release/build-local-first.sh v0.1.0-local-first

api-test:
	mkdir -p var/wheels
	STUDYLAB_WHEELS_DIR="$(CURDIR)/var/wheels" docker compose -f $(TEST_COMPOSE) run --rm --build tests
	docker compose -f $(TEST_COMPOSE) down

server-secrets:
	infrastructure/deployment/compose/init-secrets.sh

server-up: server-secrets
	STUDYLAB_REVISION=$$(git rev-parse HEAD) docker compose $(SERVER_COMPOSE) up -d --build --wait

server-down:
	docker compose $(SERVER_COMPOSE) down

server-backup:
	infrastructure/operations/backup.sh

release-server:
	infrastructure/release/build-server.sh v0.2.0
