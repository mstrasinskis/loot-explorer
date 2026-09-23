from typing import Literal

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import Settings, get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. uvicorn calls this with `--factory`.

    A factory rather than a module-level app keeps imports free of side
    effects, so tests never read `backend/.env`.
    """
    if settings is None:
        settings = get_settings()

    app = FastAPI(
        title="Saccus API",
        version="0.1.0",
        # Operation IDs are the route function names, such as "health".
        generate_unique_id_function=lambda route: route.name,
    )
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["X-Requested-With"],
    )
    app.include_router(router)
    return app
