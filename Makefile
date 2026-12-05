.PHONY: setup backend frontend monitor test contracts check-contracts

setup:
	uv --directory backend sync --locked
	npm --prefix frontend ci

backend:
	uv --directory backend run --locked uvicorn app.main:app --loop app.event_loop:loop_factory --env-file .env --host 127.0.0.1 --port 8000

frontend:
	npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173

monitor:
	npm --prefix frontend run dev:monitor

test:
	uv --directory backend run --locked pytest ../tests
	npm --prefix frontend test
	npm --prefix frontend run build
	$(MAKE) check-contracts

contracts:
	uv --directory backend run --locked python -m app.export_contracts
	uv --directory backend run --locked python -m app.export_openapi

check-contracts:
	uv --directory backend run --locked python -m app.export_contracts --check
	uv --directory backend run --locked python -m app.export_openapi --check
