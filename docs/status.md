# Status

| Item | State |
|---|---|
| Backend tests (PostgreSQL 18, Python 3.14) | 96 passed |
| Frontend type-check and build | Passed (bundle over 500 kB, not split) |
| Browser: pages, main actions, offline sync, mobile width, floor plan, 3D, picker beyond 200 | Passed |
| Camera decoding | Passed with a simulated camera; not tried on a real phone |
| Label printing | QR codes readable in the generated PDF; not tried on paper |
| SMTP with verified STARTTLS | Passed against a local test server, not a real provider |
| Redis rate limiting | Passed against a protocol stand-in (fakeredis), not real Redis |
| Accounting connector | Passed against a local receiver; no real accounting product |
| AI summary | Request path tested with a stub; **never called the real service** |
| Dependency and static scans (pip-audit, npm audit, bandit) | No known vulnerabilities |
| Docker, Nginx, Caddy, CI workflow | Written, never run |
| Independent security assessment | **Not done** |

## Not built or limited
- No connection to any government, ERP, identity, GIS or SMS system.
- Floor plans are staff-drawn schematics; the 3D view is built from them, not from building models.
- Approvals: one or two approvers. Offline covers scanning only.
- Reminders run inside the API process. Uploads are not virus-scanned. No frontend unit tests.
