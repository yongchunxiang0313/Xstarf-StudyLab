BUN := infrastructure/tooling/bun.sh
LOCAL_FIRST_COMPOSE := infrastructure/deployment/compose/local-first.compose.yaml

.PHONY: web-install web-check web-test web-build local-first-up local-first-down release-local-first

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
	STUDYLAB_REVISION=$$(git rev-parse HEAD) docker compose -f $(LOCAL_FIRST_COMPOSE) up -d --build

local-first-down:
	docker compose -f $(LOCAL_FIRST_COMPOSE) down

release-local-first:
	infrastructure/release/build-local-first.sh v0.1.0-local-first
