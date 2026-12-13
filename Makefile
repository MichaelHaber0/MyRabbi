.PHONY: install check test lint type secrets
install:
	uv sync --frozen
check: lint type secrets test
lint:
	uv run ruff check . && uv run ruff format --check .
type:
	uv run mypy
test:
	uv run pytest
secrets:
	uv run python scripts/scan_secrets.py
