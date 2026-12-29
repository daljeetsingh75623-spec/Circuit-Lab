import shutil

from fastapi import APIRouter

from app.core.config import settings
from app.services.llm_provider import get_llm_provider

router = APIRouter(tags=["health"])


@router.get("/eda/status")
def eda_tool_status() -> dict:
    """Report availability of external EDA tools."""
    tools = {}
    for name in ("ngspice", "klayout", "magic", "netgen"):
        path = shutil.which(name)
        tools[name] = {"available": path is not None, "path": path}
    return {"tools": tools}


@router.get("/health")
def health_check() -> dict[str, str | bool]:
    """Return service health, version, and active LLM provider metadata."""
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": settings.LLM_MODEL,
        "llm_configured": get_llm_provider() is not None,
    }
