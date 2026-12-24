.PHONY: install seed api web test

install:
	python3 -m venv .venv
	.venv/bin/pip install -r backend/requirements.txt
	cd frontend && npm install

seed:
	cd backend && ../.venv/bin/python -m app.seed

api:
	cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

web:
	cd frontend && npm run dev

test:
	cd backend && ../.venv/bin/pytest -q
