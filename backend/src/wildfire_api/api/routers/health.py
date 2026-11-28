from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from wildfire_api.api.dependencies import HotspotServiceDependency
from wildfire_api.core.request_context import get_request_id


class HealthResponse(BaseModel):
    request_id: str
    status: Literal["ok"]
    api_version: Literal["1.0.0"] = "1.0.0"


class ReadinessDependencies(BaseModel):
    analytics: Literal["available", "unavailable"]
    rag: Literal["configured", "unavailable"]


class ReadinessResponse(BaseModel):
    request_id: str
    status: Literal["ready", "degraded"]
    dependencies: ReadinessDependencies


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(request_id=get_request_id(), status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def ready(
    request: Request, response: Response, service: HotspotServiceDependency
) -> ReadinessResponse:
    # Probe published metadata, not just the HTTP process. Report only bounded
    # capability states: no database address, credential, index path, or exception.
    try:
        await service.metadata(get_request_id())
        analytics = "available"
    except Exception:
        analytics = "unavailable"
    rag = (
        "configured"
        if getattr(request.app.state, "rag_retriever_configured", False)
        else "unavailable"
    )
    status = "ready" if analytics == "available" and rag == "configured" else "degraded"
    if status == "degraded":
        response.status_code = 503
    return ReadinessResponse(
        request_id=get_request_id(),
        status=status,
        dependencies=ReadinessDependencies(analytics=analytics, rag=rag),
    )
