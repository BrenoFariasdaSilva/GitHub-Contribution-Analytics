.DEFAULT_GOAL := run

ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
VENV_PYTHON := .venv/Scripts/python.exe
else
PYTHON ?= python3
VENV_PYTHON := .venv/bin/python
endif

.PHONY: check-git install-git ensure-git check-gh install-gh ensure-gh gh-login check-chrome ensure-chrome venv install analyze export test lint run refresh refresh-fast analyze-fresh-fast serve export-cached analyze-fresh diagnostics performance clean demo-data demo-build demo-serve demo-test

check-git:
	$(PYTHON) scripts/project_setup.py check-git

install-git ensure-git:
	$(PYTHON) scripts/project_setup.py ensure-git

check-gh:
	$(PYTHON) scripts/project_setup.py check-gh

install-gh ensure-gh:
	$(PYTHON) scripts/project_setup.py ensure-gh

gh-login:
	$(PYTHON) scripts/project_setup.py gh-login

check-chrome:
	$(VENV_PYTHON) scripts/bootstrap.py check-chrome

ensure-chrome:
	$(VENV_PYTHON) scripts/bootstrap.py ensure-chrome

venv:
	$(PYTHON) -m venv .venv

settings.yaml: settings.example.yaml
	$(PYTHON) scripts/project_setup.py config

install:
	$(PYTHON) scripts/bootstrap.py install

analyze: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py analyze --repo all

analyze-fresh: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py analyze --repo all --fresh

export: analyze
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py export --all

test: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) -m pytest -q

lint: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) -m ruff check .

run:
	$(PYTHON) scripts/bootstrap.py run

refresh:
	$(PYTHON) scripts/bootstrap.py run --fresh

refresh-fast:
	$(PYTHON) scripts/bootstrap.py run --fresh-fast

analyze-fresh-fast: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py analyze --repo all --fresh --optimized

# Explicit cache-only commands: no dependency installation, collection, or remote refresh.
serve:
	$(PYTHON) scripts/bootstrap.py serve

export-cached:
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py export --all

diagnostics: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py diagnostics

performance:
	$(VENV_PYTHON) main.py performance

clean:
	$(PYTHON) scripts/project_setup.py clean

demo-data:
	$(VENV_PYTHON) scripts/generate_demo_data.py --output "$${TMPDIR:-/tmp}/gca-demo-repositories"

demo-build:
	$(VENV_PYTHON) scripts/build_demo_site.py --output build/pages

demo-serve: demo-build
	$(VENV_PYTHON) -m http.server 8000 --directory build/pages

demo-test:
	$(VENV_PYTHON) -m pytest -q tests/test_demo_site.py
