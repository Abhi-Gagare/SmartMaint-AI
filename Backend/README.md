# SmartMaint AI authentication

Create a PostgreSQL database named `smartmaint`, then from this directory create a virtual environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with your PostgreSQL credentials, a random secret of at least 32 characters, and a newly generated Gmail app password. Do not commit `.env`. The SMTP sender address must be permitted by the mail provider. Set `COOKIE_SECURE=true` when serving over HTTPS. Set `FRONTEND_ORIGIN` to the exact browser origin. Then run the backend using its own virtual environment, even if another project environment is active:

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

Start the frontend separately with `npm run dev` in `Frontend`. Its development server proxies `/api` to port 8000. Set `FRONTEND_ORIGIN` to the actual Vite URL, including its port. For production, route `/api` to the backend through the same HTTPS origin, use a migration tool before changing schemas, and protect the endpoints with shared IP-based rate limits and monitoring. The example configuration is for local development.

To check whether the backend can reach PostgreSQL, visit `http://127.0.0.1:8000/api/health`. A healthy connection returns `{"status":"ok","database":"connected"}`; an unavailable database returns HTTP 503. Database connection and pool waits are limited to five seconds each. If login still fails, inspect the backend terminal for the error without sharing passwords or `.env` contents.

Registration sends a six-digit code that expires after ten minutes, allows five incorrect attempts, and limits repeat requests for each email to once per minute. Verification creates an HTTP-only session lasting one day and attempts a welcome email. If that email fails, verification remains successful and the UI reports the delivery failure. Verified users can sign in. Session details and logout are available at `/api/auth/session` and `/api/auth/logout`.

## Password reset

After taking a database backup, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. On the login page select **Forgot password?** and enter the account email. A verified account receives a one-time link valid for 30 minutes. Requests for the same email are limited to one per minute. To avoid revealing account existence, the response is the same for known and unknown email addresses, including when mail delivery fails; check backend logs if a message does not arrive. A successful reset invalidates existing login sessions and clears login-attempt lockout. SMTP and `FRONTEND_ORIGIN` must be configured, and production must use HTTPS. Add shared IP-based rate limiting and email-delivery monitoring before public deployment.

## Local database setup

PostgreSQL must be running on `127.0.0.1:5432`. Install the Python requirements, then run `python setup_database.py` from `Backend`. Enter the existing PostgreSQL administrator password at the prompt; it is not displayed or saved. The script creates the `smartmaint` database and a dedicated `smartmaint_app` login with a generated password, verifies its connection, prints the settings for your database client, and saves the application URL and a generated secret in `.env` (which is ignored by Git). It refuses to overwrite an existing `.env`, role, or database. Keep the printed password and `.env` private.

After setup, fill in the SMTP fields in `.env`, run `python -m alembic upgrade head`, then start the backend. In your database client, use the host, port, database, username, and generated password printed by the setup script. To verify the database in the client, run `SELECT current_database(), current_user;`. To inspect tables after starting the backend, query `SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';`.

## Separate local SmartMaint instance

The separate local PostgreSQL cluster uses port 5433 and stores its data in `Backend/local-postgres` (do not delete this directory if you need its data). Start it after a restart with `powershell -ExecutionPolicy Bypass -File .\start-database.ps1` from `Backend`, and stop it with `powershell -ExecutionPolicy Bypass -File .\stop-database.ps1`. It does not start automatically with Windows. Credentials are in `Backend/.env`; use the `DATABASE_URL` password in your database client with host `127.0.0.1`, port `5433`, database `smartmaint`, and user `smartmaint_app`. Keep `.env` and the database directory private and backed up.

## Machine Management

Database changes use Alembic. After installing `requirements.txt` and configuring `.env`, run `python -m alembic upgrade head` from `Backend` before starting the API. The baseline preserves existing authentication tables; the machine migration creates the account-owned machine table. Machines belong to the selected organization and are shared with its members. Asset codes are unique within an organization, including archived records. Archived records remain visible through the archived filter and cannot be edited.

For API integration tests, install `pip install -r requirements-dev.txt` and run `python -m pytest -q tests/test_machines.py` against a migrated PostgreSQL database. Tests run inside rolled-back transactions and do not retain test records. In environments with unrelated globally installed pytest plugins, set `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'` first.

Machine images are optional and stored in PostgreSQL with the machine record. Images are private to the owning organization and remain available after archiving. JPEG, PNG, and WebP files up to 5 MB and 20 megapixels are supported. Include the database in your backup strategy.

## View the machine register

In the database client, connect to the `smartmaint` database on port `5433` (not the separate `postgres` database on port `5432`). Expand `public > Views > machine_register` or run `SELECT * FROM machine_register ORDER BY id;`. This administrative view includes machines from all accounts; the application API scopes machines to the selected organization. The view contains no image bytes or password hashes. Use Machine Management to edit or archive machine records.

## Organizations and work orders

Migration `20261122_05` creates a separate organization for each existing account and assigns its existing machines and work orders to that organization. Identical company names do not cause accounts to be merged. New registrations create their own organization. In the dashboard, open **Organization & team** to switch organizations. Admins use **User management** to invite employees by email and manage roles, departments, and membership status. New employees activate their accounts with a one-time, 24-hour email link and choose their own password; existing verified users sign in and reopen the link to accept without changing their password. Only admins manage membership. Users cannot change their own role or invite themselves. Admins and maintenance managers can create and assign work orders; only current members with the technician role can be assigned. Technicians can update their assigned work orders' progress, notes, checklists, and costs; viewers have read-only access. Machine writes require an admin or manager.

Organizations scope machine and work-order access on the API. The database's `machine_register` view is an administrative view of all organizations and should never be exposed to tenant users. Each new user remains admin of their own organization; joining another organization requires an invitation. Work-order cost is stored as an amount; currency is not currently configured. Back up PostgreSQL before applying migrations. The organization migration intentionally has no automatic downgrade because reversing shared membership can lose data.

## Role-based sign-in and activation

Public signup creates an organization and its first administrator. Employees are invited by an organization administrator and activate through an emailed one-time link. Role must be selected at login and match an active organization membership; switching organizations is limited to the selected role. Change roles by signing out and signing in again with the new role. Deactivation removes access to that organization without deleting the user or historical records. Last active admins are protected. The `20261122_06` migration leaves existing role-less sessions unusable, requiring a fresh sign-in. Account records and machines are preserved. Invitations require configured SMTP and `FRONTEND_ORIGIN`; production must use HTTPS, `COOKIE_SECURE=true`, and a real deployment domain. Database backups contain private data and must be protected.

## Role-based dashboard navigation

`GET /api/access/navigation` returns modules permitted by the active membership and `GET /api/access/route?path=...` checks individual dashboard routes; both require a valid session and active membership. The browser blocks disallowed dashboard pages, while sensitive records and write actions remain protected by their own FastAPI authorization checks. The development server serves the same SPA shell for dashboard URLs; it does not return an HTTP 403 for the HTML shell itself.

Admins can use employee management to invite employees with expiring, single-use activation links. Managers can access machines, work orders, preventive schedules, breakdowns, inventory, parts requests, fault reports and reports. Technicians can access only their assigned work orders and related machines, request parts and submit fault reports for those orders. Viewers have read-only machine, work-order, breakdown and report access. Checklists remain part of work orders; technician task history uses assigned completed or cancelled orders.

## Preventive maintenance

After backing up PostgreSQL, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Admins and managers can create and edit organization-scoped schedules for active machines. Each schedule uses a fixed interval of 1–3650 days; a monthly calendar recurrence is not implied by 30 days. Due dates use the UTC calendar date. A due or overdue schedule offers **Create work order**, which creates one unassigned preventive work order for that occurrence and advances the next date by the interval. If several occurrences are overdue, repeat this action for each. Assign the work order through the existing work-order page. Work orders are not generated automatically in the background. Paused schedules and archived machines cannot generate work orders. Occurrence history and a database uniqueness constraint prevent generating the same schedule/date twice, including after edits. Only admins and managers can access the schedule API.

## Maintenance calendar

Admins, managers and viewers can open the read-only maintenance calendar. It shows organization work orders with due dates, including completed and cancelled orders, and the next due date for active preventive schedules. Paused schedules and work orders without due dates are excluded. An archived machine is labeled; its existing records remain visible. The calendar does not predict later occurrences, generate work orders or send reminders. The API `GET /api/maintenance-calendar?start=YYYY-MM-DD&end=YYYY-MM-DD` allows ranges of at most 93 days and returns up to 1,000 records of each kind; a `truncated` flag warns when more exist. Technicians cannot access the calendar endpoint. This feature uses existing tables and does not require a new migration.

## Work reminders

The **Work Reminders** page and header bell read current work-order data from `GET /api/reminders`. Admins and managers see active orders due today or overdue in their selected organization. Technicians see only their own active assigned orders, including orders without due dates. Completed and cancelled orders do not appear. Date comparisons use the UTC calendar date. The list is recalculated when opened or refreshed; it is not a persistent notification history and does not send email or push messages. Read/unread and background delivery are not implemented. Viewers cannot access the endpoint. No schema migration is required.

## Breakdowns and downtime

After backing up PostgreSQL, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Admins and managers can record and edit breakdowns for active machines; viewers can read them. Add a start time, problem and optional same-machine work order, then add an end time and resolution when known. Times are entered and displayed in the browser's local timezone and stored as timezone-aware timestamps. Closed downtime is calculated from the recorded start and end; no final duration is shown for open breakdowns. Recorded events do not automatically change machine status or work orders. Existing breakdowns on archived machines remain editable and visible. A work order linked to a breakdown cannot change machines until that breakdown link is removed. Data is organization-scoped; technicians cannot access this module. Overlap-adjusted downtime and an audit trail are not implemented.

## Maintenance reports

Admins, managers and viewers can access the read-only maintenance report. The selected inclusive UTC range (maximum 366 days) selects work orders by creation timestamp and breakdowns by start timestamp. Status, priority, costs and open/resolved counts reflect the records' current values, not their values at the end of the period. The overdue count means an active selected work order has a due date before the current UTC date. Labor hours and repair cost sum stored work-order values across all statuses; the model stores unentered values as zero, has no configured currency and does not calculate labor costs. Closed downtime adds the full recorded duration of resolved breakdowns that started in the period, including time outside the range; overlapping events can be counted more than once and ongoing events are excluded. Machine tables show at most the top 10 by count and indicate truncation. The `GET /api/reports/maintenance?start=YYYY-MM-DD&end=YYYY-MM-DD` endpoint is organization-scoped and rejects Technician access. No new database migration is required.

## Inventory and parts requests

After backing up PostgreSQL, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Admins and managers can add parts, edit their details and archive or restore them. A part starts with zero stock. Add or remove stock through an adjustment with a reason; each change and resulting balance is retained in the stock movement history. Stock cannot become negative, and the unit cannot change after the first movement. Low stock means the current quantity is at or below the configured reorder level. Low-stock emails, automatic purchasing and stock costs are not implemented.

Technicians can request active inventory parts for their own active assigned work orders. The request does not reserve stock. Admins and managers may reject a pending request or **issue** it; issuing verifies current assignment, membership and stock, then deducts inventory and links a stock movement in the same transaction. It cannot issue the same request twice. Technicians can cancel their own pending requests while the work order remains assigned to them; they see requests only for orders currently assigned to them. Managers can still see and reject requests whose assignment has changed. All requests are organization-scoped, and Viewers cannot access inventory or parts requests. The interface does not send a notification when requests change status.

## Fault reports

After backing up PostgreSQL, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Technicians can submit faults with a description and occurrence time against their active assigned work orders; the machine is taken from that order. Technicians may cancel submitted reports while the order remains assigned to them. Admins and managers can mark a report reviewed or explicitly create one open breakdown from it. Conversion records the reported occurrence time as the breakdown start time and retains the linked work order; it does not change machine status. Archived machines cannot be converted. Fault history prevents changing the work order to another machine; create a separate work order instead. Technicians see only their own reports for orders currently assigned to them. Managers can view organization reports even after reassignment. Viewers cannot access this module. Faults are manually reported, not AI diagnoses, and no notifications are sent automatically.

## Team workload

Admins and managers can view active technicians and the current count of active assigned work orders for each. The overdue count includes active assigned orders with a due date before the current UTC date. The view is organization-scoped and does not show reassignment history, historical throughput, employee ratings or productivity; it is not a performance score. Technicians and Viewers cannot access the endpoint. No schema migration is required.

## Work-order attachments

After backing up PostgreSQL, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Work-order details support PDF, JPEG and PNG uploads up to 5 MB each, with at most 20 active files per order. Files are stored in PostgreSQL, and downloads require access to the linked work order. Admins and managers may upload or remove files; an assigned technician may upload and remove their own; viewers may download but not change files. Removal hides the attachment but retains its bytes and removal record in the database; plan storage and retention accordingly. Type/extension checks and image validation are not malware scanning: add scanning and a suitable retention policy before public deployment. Database backups include uploaded content.

Admins and technicians can also use the Checklists and Job Notes & Attachments pages to find matching work orders. Technicians see only orders currently assigned to them; editing remains on the work order. Managers and viewers can access permitted checklists and notes through the work-order details page, not through these index pages.

## Factories

After backing up PostgreSQL, apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Admins can create, edit, archive and restore factories; Admins and Managers can select an active factory on a machine. The existing free-text machine location remains unchanged and is not automatically mapped to a factory. Existing machines remain unassigned until explicitly updated. A factory cannot be archived while it has active assigned machines. Archived machines retain their factory history. A database foreign key and API checks enforce that a machine and its registered factory belong to the same organization. Viewers and technicians can see the registered factory name on machines they are allowed to view; they cannot access the factory management API.

Organization settings: admins can change the current organization's name under Settings. This does not overwrite the company field on individual user accounts.
