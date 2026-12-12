.PHONY: up down test
up:
	docker compose up -d --build --wait
down:
	docker compose down
test:
	docker compose exec -T api python -m pytest -q
	node --env-file=.env tests/e2e/recovery.mjs
