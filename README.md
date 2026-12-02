# SmartMaint AI

SmartMaint AI is an industrial maintenance management application. It brings machine records, work orders, preventive maintenance, breakdowns and spare parts together in an organization-based workspace.

> **Project status:** Live sensor monitoring, machine alerts and AI-based fault diagnosis are planned. The application does not currently provide predictive maintenance based on live sensor data.

## Features

- Organization accounts with Admin, Maintenance Manager, Technician and Viewer roles
- Machine and factory records, including optional machine images
- Work orders, technician assignments, checklists, notes and attachments
- Preventive maintenance schedules and a maintenance calendar
- Breakdown records, downtime summaries and maintenance reports
- Inventory, stock movements, parts requests and manual fault reports
- Employee invitations and role-based access checks

## Technology stack

- **Frontend:** React, TypeScript, Vite and CSS
- **Backend:** Python, FastAPI and SQLAlchemy
- **Database:** PostgreSQL, with Alembic migrations
- **Email:** SMTP for account verification, invitations and password reset

## Prerequisites

Install Node.js and npm, Python and PostgreSQL. Create a PostgreSQL database and make sure the database server is running. Email features also require a configured SMTP account.

The following commands use Windows PowerShell and assume your terminal starts in the repository root. For another operating system, use the equivalent commands to create and activate a Python virtual environment.

## First-time setup

### Backend

```powershell
cd Backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `Backend/.env` and set `DATABASE_URL`, a unique random `SECRET_KEY` of at least 32 characters, and the SMTP settings. Set `FRONTEND_ORIGIN` to the frontend URL. Never commit `.env` or share its credentials. Do not overwrite an existing `.env`.

After configuring PostgreSQL, apply migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Back up an existing database before running migrations. For database setup, security settings and migration details, see [Backend/README.md](Backend/README.md).

### Frontend

Open a second terminal in the repository root:

```powershell
cd Frontend
npm install
```

## Run the application

Start PostgreSQL using your local installation. Then, in a terminal at the repository root, start the backend:

```powershell
cd Backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

In a second terminal at the repository root, start the frontend:

```powershell
cd Frontend
npm run dev
```

Open <http://localhost:5173>, or the address printed by Vite. The backend runs at <http://127.0.0.1:8000>; its database connection can be checked at <http://127.0.0.1:8000/api/health>. Keep both terminals open while using the application and press `Ctrl+C` to stop each server.

For an existing local SmartMaint PostgreSQL cluster configured on port 5433, `Backend/start-database.ps1` and `Backend/stop-database.ps1` are available. These scripts are specific to a PostgreSQL 17 installation and are not a general database setup.

## Build and test

Build the frontend from `Frontend`:

```powershell
npm run build
```

To run backend tests, install the development requirements and use a migrated test database as described in [Backend/README.md](Backend/README.md):

```powershell
cd Backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

## Repository layout

```text
Frontend/   React application
Backend/    FastAPI application, migrations and tests
docs/       Project documentation
```

This project requires further security, deployment and operational review before public production use. Do not commit secrets, local PostgreSQL data or database backups to GitHub.
