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
