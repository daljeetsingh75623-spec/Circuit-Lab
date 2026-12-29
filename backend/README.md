# Circuit Lab Backend

Phase 1 backend foundation for **Circuit Lab**, built with FastAPI, SQLAlchemy 2.x, Alembic, and SQLite.

## Installation

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed:

- `APP_NAME` (default: `Circuit Lab API`)
- `APP_VERSION` (default: `0.1.0`)
- `ENVIRONMENT` (default: `development`)
- `DEBUG` (default: `true`)
- `DATABASE_URL` (default: `sqlite:///./circuit_lab.db`)
- `CORS_ORIGINS` (default: `["http://127.0.0.1:5176","http://localhost:5176"]`)
- `API_PREFIX` (default: `/api`)

## Database Migrations (Alembic)

Apply all migrations to the configured database:

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

## Running the Backend

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health Check:** `http://127.0.0.1:8000/api/health`

## Running Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

## Implemented Functionality (Phase 1)

- FastAPI application with CORS configured for the React + Vite frontend
- SQLAlchemy 2.x models (`Project`, `Design`, `AgentRun`) with relationships, indexes, and timestamps
- Alembic initial schema migration (`da13a81b1c6c_initial_schema.py`)
- REST API endpoints for Health, Projects CRUD, Designs CRUD, Registered Agents, and AgentRun retrieval
- WebSocket endpoint (`/ws/agent-runs/{run_id}`) reserved for future progress streaming
- Interface registration for all six specialist agents (`requirements`, `architecture`, `schematic`, `sizing`, `simulation`, `verification`)

## Known Limitations

- Specialist agent execution, orchestration, and SPICE/simulation capabilities are not implemented in Phase 1 (`implemented: false`).
- The frontend continues to run with its existing demo data; full frontend-to-backend integration is planned for subsequent phases.
