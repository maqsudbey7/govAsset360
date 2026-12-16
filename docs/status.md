# Status after Phase 2

| Item | State |
| --- | --- |
| Backend tests (PostgreSQL 18, Python 3.14) | 70 passed |
| Migrations up, down, `alembic check` | Passed |
| Frontend type-check and production build | Passed (main bundle over 500 kB) |
| Browser: sign-in, dashboard, search, register, assign request, approval by a second user, history, Russian | Passed |
| Browser: asset edit and archive, file upload, import run, export download, adding rooms, employees, categories | Not exercised by hand (API tests cover assets, files, import, export) |
| Docker Compose, Nginx, Redis, SMTP | Not run |

## Known gaps
- Department Manager is not limited to their own department.
- One approval step only; no configurable multi-level workflows.
- Uploaded files are type-checked but not virus-scanned; local disk storage must be backed up too.
- Pickers load at most 200 departments/employees and 500 rooms.
- QR identifiers arrive with Phase 3.
- No frontend automated tests.

## Next: Phase 3
QR generation, scanning, mobile inventory, discrepancy workflows.
