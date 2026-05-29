.PHONY: setup backend backend-live frontend

setup:
	./setup.sh

backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

backend-live:
	cd backend && ALLOW_FALLBACK_MODEL=false .venv/bin/uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev
