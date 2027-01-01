import shutil

from fastapi import APIRouter

from app.services.spice_runner import simulator_info
from app.services.compatibility import pdk_info
from app.core.config import settings
from app.services.llm_provider import get_llm_provider
from app.services.spice_runner import detect_simulator

router = APIRouter(tags=["health"])


@router.get("/eda/status")
def eda_tool_status() -> dict:
    """Report availability of external EDA tools."""
    ng_path = detect_simulator()
    tools = {"ngspice": {"available": ng_path is not None, "path": ng_path}}
    for name in ("klayout", "magic", "netgen"):
        path = shutil.which(name)
        tools[name] = {"available": path is not None, "path": path}
    tools["ngspice"] = simulator_info()
    return {"tools": tools}


@router.get("/health")
def health_check() -> dict:
    """Return service health, version, and active LLM provider metadata."""
    return {
        "status": "ok",
        "ngspice": simulator_info(),
        "pdk": pdk_info(),
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "llm_provider": "openai-compatible" if get_llm_provider() else None,
        "llm_model": settings.LLM_MODEL,
        "llm_configured": get_llm_provider() is not None,
    }
