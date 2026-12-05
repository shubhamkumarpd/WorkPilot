# WorkPilot (HRMS)

HR management system: Django REST API + React (TypeScript) + PostgreSQL.

## Run with Docker
    cp .env.example .env      # fill in your own values
    docker compose up --build
    docker compose exec backend python manage.py createsuperuser

Frontend: http://localhost:5173 - API: http://localhost:8000/api/

## Tests
    cd backend && pip install -r requirements.txt && pytest
    cd frontend && npm ci && npm test

Tests need a PostgreSQL server (see `.env.example`).

This Docker setup is for local development, not production.

Docs: [architecture](docs/architecture.md), [roadmap](docs/roadmap.md)
