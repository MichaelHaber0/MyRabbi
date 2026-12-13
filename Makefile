.PHONY: install check test lint type secrets deps bench
install:
	uv sync --frozen
check: lint type secrets deps test
lint:
	uv run ruff check . && uv run ruff format --check .
type:
	uv run mypy
test:
	uv run pytest
secrets:
	uv run python scripts/scan_secrets.py
deps:
	uv run python scripts/verify_deps.py
bench:
	uv run python scripts/run_bench.py
