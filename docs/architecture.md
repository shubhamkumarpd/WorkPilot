# Architecture
- `backend/`: Django + DRF. One app per HRMS module. `accounts` has the custom user and roles.
- `frontend/`: React + TypeScript (Vite). Calls the REST API under `/api/`.
- Auth: JWT (access + refresh). Roles: ADMIN, HR, MANAGER, EMPLOYEE.
- API is closed by default (authentication required).

Branches: `main` (stable), `develop` (integration), `feature/*`, `fix/*`.
