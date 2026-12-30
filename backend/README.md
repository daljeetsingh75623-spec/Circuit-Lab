# Circuit Lab Backend

Engineering and conversation services for **Circuit Lab**, built with FastAPI, SQLAlchemy 2.x, Alembic, and SQLite.

## Installation

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt -c constraints.txt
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

## Conversation workflows

See [the workflow guide](../WORKFLOW.md) for the connected chat API, model installation and test coverage. Run Alembic before startup. Run one API worker per database for the in-process job coordinator. The existing six-agent routes remain available for legacy designs.
