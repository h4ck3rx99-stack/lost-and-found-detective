.PHONY: install run test seed

PYTHON ?= python

install:
	$(PYTHON) -m pip install -r requirements-dev.txt

run:
	uvicorn app.main:app --reload --port 8000

test:
	pytest -v

seed:
	$(PYTHON) seed.py
