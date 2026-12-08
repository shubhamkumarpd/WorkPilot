# Architecture
- `backend/`: Django + DRF. One app per HRMS module. `accounts` has the custom user and roles.
- `frontend/`: React + TypeScript (Vite). Calls the REST API under `/api/`.
- Auth: JWT (access + refresh). Roles: ADMIN, HR, MANAGER, EMPLOYEE.
- API is closed by default (authentication required).

Branches: `main` (stable), `develop` (integration), `feature/*`, `fix/*`.

## Security, logging, cache (issue #8, in progress)
- Logs: one line per request (method, path, status, user id, time) from `config/middleware.py`. No bodies, headers or tokens. Set `DB_LOG_LEVEL=DEBUG` to see SQL while debugging.
- JWT: access token 15 min, refresh token 1 day, rotated and blacklisted after use.
- Production (`DJANGO_DEBUG=false`): HTTPS redirect, HSTS, secure cookies, secret key must be 50+ characters.
- Cache: set `REDIS_URL` for a shared cache (login rate limit needs this with more than one server). Without it, memory cache is used (local only; Redis path not tested yet).
- CI runs `pip-audit` and `npm audit` on every PR.

## Sessions (issue #5)
- Access token is kept in memory only. Refresh token is in `sessionStorage` (cleared when the tab closes), so a page reload keeps you logged in.
- `POST /api/auth/logout/` blacklists the refresh token. Trade-off: a script injected into the page (XSS) could read `sessionStorage`; a httpOnly cookie is the safer next step.

## Departments and designations (issue #2)
- `GET/POST /api/departments/`, `GET/PATCH/DELETE /api/departments/<id>/` (same for `/api/designations/`).
- Everyone logged in can read. Only Admin and HR can write.
- DELETE only sets `is_active=false` (no data is removed). Filter with `?is_active=true|false`, search with `?search=`.
- Names are unique ignoring letter case (checked in the API and by a database constraint). Lists are paginated (25 per page).
