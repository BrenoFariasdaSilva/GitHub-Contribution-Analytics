.DEFAULT_GOAL := run

ifeq ($(OS),Windows_NT)
PYTHON ?= py -3
VENV_PYTHON := .venv/Scripts/python.exe
else
PYTHON ?= python3
VENV_PYTHON := .venv/bin/python
endif

.PHONY: check-git install-git ensure-git check-gh install-gh ensure-gh gh-login check-chrome ensure-chrome venv install analyze export test lint run diagnostics clean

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

install: ensure-git venv settings.yaml
	$(VENV_PYTHON) -m pip install --no-user --upgrade pip
	$(VENV_PYTHON) -m pip install --no-user -r requirements.txt
	$(VENV_PYTHON) scripts/project_setup.py ensure-configured-gh
	$(VENV_PYTHON) scripts/bootstrap.py ensure-chrome

analyze: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py analyze --repo all

export: analyze
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py export --all

test: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) -m pytest -q

lint: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) -m ruff check .

run: export
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) -m streamlit run app.py

diagnostics: install
	$(PYTHON) scripts/project_setup.py run $(VENV_PYTHON) main.py diagnostics

clean:
	$(PYTHON) scripts/project_setup.py clean
