"""FastAPI application entrypoint for Backtrack."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import init_db
from app.routes import (
    auth,
    claims,
    events,
    handoff,
    items,
    locations,
    notifications,
    stats,
)
from app.schemas import HealthOut
from app.services.gemini import gemini_service

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
PUBLIC_MEDIA_DIR = Path(settings.MEDIA_DIR) / "public"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize database tables and media directories on startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        description=(
            "AI-powered campus Lost & Found platform with multimodal intake, "
            "spatio-temporal matching, ownership verification, and QR handoff."
        ),
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        """Attach defensive HTTP security headers to every response."""
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "camera=(self), microphone=(), geolocation=()"
        )
        return response

    application.include_router(auth.router)
    application.include_router(locations.router)
    application.include_router(items.router)
    application.include_router(claims.router)
    application.include_router(notifications.router)
    application.include_router(handoff.router)
    application.include_router(events.router)
    application.include_router(stats.router)

    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR), check_dir=False),
        name="static",
    )
    application.mount(
        "/media/public",
        StaticFiles(directory=str(PUBLIC_MEDIA_DIR), check_dir=False),
        name="media-public",
    )

    @application.get("/health", response_model=HealthOut, tags=["health"])
    def health() -> HealthOut:
        """Return service health, mock mode, and the effective Gemini status."""
        return HealthOut(
            status="ok",
            mock_mode=bool(settings.MOCK_MODE),
            gemini_status=gemini_service.status(),
            app_name=settings.APP_NAME,
            version=settings.APP_VERSION,
        )

    @application.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        """Serve the single-page frontend entrypoint."""
        return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()
