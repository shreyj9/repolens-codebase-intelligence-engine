.PHONY: install test lint run compose-up compose-down demo

install:
	python -m pip install -r requirements-dev.txt

test:
	pytest

lint:
	ruff check .

run:
	uvicorn app.main:app --reload

compose-up:
	docker compose up --build -d

compose-down:
	docker compose down

demo:
	python scripts/demo.py
