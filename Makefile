.PHONY: install start stop status mirror-setup mirror mirror-run mirror-status env check-env up down init test smoke backup restore-test monitoring ci clean

COMPOSE ?= docker compose

install:
	./minvault install

start:
	./minvault start

stop:
	./minvault stop

status:
	./minvault status

env:
	./scripts/gen-env.sh

check-env:
	./scripts/check-env.sh

mirror-setup:
	./minvault mirror

mirror mirror-run:
	./minvault mirror-run

mirror-status:
	./minvault mirror-status

up: check-env
	./scripts/gen-certs.sh
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

init:
	set -a; . ./.env; set +a; \
	./minio/init.sh

smoke:
	set -a; . ./.env; set +a; \
	./scripts/smoke-test.sh

test: check-env
	./tests/run-tests.sh

backup:
	$(COMPOSE) run --rm backup /usr/local/bin/backup.sh

restore-test:
	$(COMPOSE) run --rm backup /usr/local/bin/restore-test.sh

monitoring:
	$(COMPOSE) up -d backup-exporter prometheus grafana

ci:
	$(COMPOSE) config -q
	./tests/lint.sh

clean:
	$(COMPOSE) down -v
