from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    agents,
    architecture,
    chat,
    conversations,
    designs,
    health,
    projects,
    requirements,
    schematic,
    simulation,
    sizing,
    verification,
    workflow,
)
from app.core.config import settings
from app.core.database import SessionLocal, engine, get_db
from app.models.agent_run import AgentRun
from app.services.workflow_manager import recover


@asynccontextmanager
async def lifespan(app):
    if get_db not in app.dependency_overrides:
        from app.core.database import ensure_nullable_design_project_id
        ensure_nullable_design_project_id(engine)
        recover(engine)
        from app.services.revision_simulation import recover_simulations
        recover_simulations(engine)
    yield


app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings.API_PREFIX)
app.include_router(projects.router, prefix=settings.API_PREFIX)
app.include_router(designs.router, prefix=settings.API_PREFIX)
app.include_router(agents.router, prefix=settings.API_PREFIX)
app.include_router(requirements.router, prefix=settings.API_PREFIX)
app.include_router(architecture.router, prefix=settings.API_PREFIX)
app.include_router(schematic.router, prefix=settings.API_PREFIX)
app.include_router(sizing.router, prefix=settings.API_PREFIX)
app.include_router(simulation.router, prefix=settings.API_PREFIX)
app.include_router(verification.router, prefix=settings.API_PREFIX)
app.include_router(workflow.router, prefix=settings.API_PREFIX)
app.include_router(chat.router, prefix=settings.API_PREFIX)
app.include_router(conversations.router, prefix=settings.API_PREFIX)


@app.websocket("/ws/agent-runs/{run_id}")
async def agent_run_progress_ws(websocket: WebSocket, run_id: str) -> None:
    """WebSocket endpoint for agent run status and progress events."""
    await websocket.accept()
    db = SessionLocal()
    try:
        run = db.get(AgentRun, run_id)
        if run is None:
            await websocket.send_json(
                {
                    "run_id": run_id,
                    "status": "not_found",
                    "error": f"AgentRun '{run_id}' not found.",
                }
            )
            await websocket.close(code=4404)
            return

        await websocket.send_json(
            {
                "run_id": run.id,
                "status": run.status,
                "agent_type": run.agent_type,
                "error_message": run.error_message,
            }
        )
    finally:
        db.close()

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
