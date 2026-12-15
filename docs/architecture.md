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

## Employees (issue #3)
- `GET/POST /api/employees/`, `GET/PATCH/DELETE /api/employees/<id>/`, `GET /api/employees/me/`.
- Employee ID (`EMP-0001`, ...) is generated automatically.
- Who sees what: Admin/HR see everyone. Manager sees self and direct reports. Employee sees only self (others return 404).
- Date of birth and phone are shown only to Admin/HR and the employee themself.
- Only Admin/HR can create or edit. DELETE (or `status=INACTIVE`) deactivates the employee and disables their login; setting `ACTIVE` enables it again. Nobody can deactivate their own record.
- Checks: unique email (any letter case), phone format, minimum age 16 at joining, active department/designation/manager only, no manager loops.
- Salary is not stored here; it will live in the payroll module with stricter access.

## Audit logs (issue #4)
- `GET /api/audit-logs/` (Admin only, read only). Filters: `?actor=<id>&action=&entity=&object_id=&from=&to=&search=`. Newest first, 25 per page.
- Recorded automatically for departments, designations, employees and users: create, update (old and new value of each changed field), delete. Also login, failed login and logout.
- Each entry has who (user id and username), when, IP address, what changed.
- Private values are never written: phone, date of birth and password show as `***` (the entry only says the field changed).
- Failed logins store the username only if it is a real account; otherwise "unknown user".
- Entries cannot be edited or deleted through the app (the model and queryset refuse). Someone with direct database access still can; for stronger protection add a database trigger or ship logs to separate storage.
- Not logged: changes made with bulk queryset `update()`/`delete()` (they skip Django signals) and reads (who viewed what).
- IP is the direct connection address. Behind a proxy it will be the proxy's address until trusted forwarding is set up.
- The API accepts JSON only (form input made missing checkboxes become `false`).

## Leave management (issue #6, part 1: leave)
- Leave types: `GET /api/leave-types/` (everyone), write for Admin/HR (DELETE = deactivate). Starting values 12 Casual + 12 Sick days per year; HR can change them. **These numbers are a placeholder until the company policy is confirmed.**
- Requests: `POST /api/leave-requests/` (employee, for themself only), `GET` list/detail, `POST .../<id>/approve/`, `.../reject/` (reason required), `.../cancel/`. No edit or delete.
- `GET /api/leave-requests/balance/?year=&employee=` shows quota, approved, pending, remaining per leave type.
- Who sees what: Admin/HR all, Manager self + direct reports, Employee self.
- Who decides: the employee's manager, or Admin/HR. Nobody can decide their own request. A decision is final.
- Rules: days are counted by the server (Mon-Fri; **no public-holiday calendar yet**), no overlap with pending/approved leave, balance checked per calendar year (pending counts), a request must stay in one year and 60 days, start at most 7 days in the past. Cancel: pending anytime, approved only before it starts.
- Row locks stop two simultaneous requests from overspending the balance (not yet tested with real parallel requests).
- Audit: all changes are logged. `reason` and `decision_note` are masked because they can contain health details.

## Attendance (issue #6, part 2)
- `POST /api/attendance/check-in/`, `POST /api/attendance/check-out/` (for yourself; time always comes from the server clock, never from the request).
- `GET /api/attendance/today/` returns `{"record": ...}` (or `null`), `GET /api/attendance/` list with `?employee=&from=&to=`, `GET /api/attendance/summary/?month=2026-12&employee=` (days present, total minutes, incomplete days).
- One record per employee per day (enforced by the database). Check-in twice or check-out without check-in is refused. Check-in is refused on a day of approved leave.
- Who sees what: Admin/HR all, Manager self + direct reports, Employee self. Records cannot be created, edited or deleted directly.
- Corrections: `POST /api/attendance/<id>/correct/` for Admin/HR only, reason required, times cannot be in the future, never on your own record. Original and new values are in the audit log.
- A day with no check-out is shown as `incomplete` once the day is over.
- Not supported yet: night shifts across midnight (HR corrects), shift timings/late marks, public holidays, overtime, geo or IP restrictions.

## Frontend (issue #21, part 1)
- React + TypeScript + React Router. `src/api.ts` is the only place that talks to the server: adds the login token, renews it once when it expires (parallel calls share one renewal), turns API errors into readable messages. If the network is down during renewal the user stays logged in; if the server rejects the token the login page appears.
- `src/auth.tsx` holds the logged-in user. `src/App.tsx` has the routes and the menu per role (the server still checks every request).
- Screens so far: Login, Dashboard (today's attendance: check in / check out), Employees list (Admin/HR/Manager; search and pages).
- Still to build: departments/designations, leave (request, balance, approvals), attendance history and HR corrections, audit log viewer, create/edit employee forms.
- Tests mock the server (`src/test-utils.tsx`). The full flow was also checked once in a real browser against the real backend.
