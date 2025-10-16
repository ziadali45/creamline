.PHONY: setup lint typecheck duplication test gate docs audit

setup:
	pip install -e '.[dev]'

lint:
	.venv/bin/ruff check src tests tools
	.venv/bin/ruff format --check src tests tools
	.venv/bin/python tools/check_editorconfig.py .

typecheck:
	.venv/bin/mypy

duplication:
	.venv/bin/python tools/duplication.py . \
		--max-filtered-percent 16.0 --max-repeated-blocks 2

audit:
	.venv/bin/pip-audit --skip-editable

test:
	.venv/bin/pytest --cov --cov-report=term \
		--cov-fail-under=95 -p no:cacheprovider

docs:
	.venv/bin/python tools/generate_commands.py

gate: lint typecheck duplication audit test
