"""Application FastAPI du portail MinVault."""

import time
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST

from .auth import build_auth_dependency
from .config import Settings
from .metrics import PortalMetrics


def _route_name(request: Request) -> str:
    """Nom de route borné, jamais le chemin brut (cardinalité maîtrisée)."""
    route = request.scope.get("route")
    name = getattr(route, "name", None)
    if name:
        return str(name)
    endpoint = request.scope.get("endpoint")
    return getattr(endpoint, "__name__", "unmatched")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings if settings is not None else Settings.from_env()
    metrics = PortalMetrics()
    require_auth = build_auth_dependency(cfg)

    app = FastAPI(
        title="MinVault Portal API",
        description="Portail applicatif de MinVault (v1.3).",
        version="1.3.0",
    )
    app.state.settings = cfg
    app.state.metrics = metrics

    @app.middleware("http")
    async def record_http_metrics(request: Request, call_next):
        started = time.perf_counter()
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            if request.url.path != "/metrics":
                route = _route_name(request)
                metrics.duration.labels(route=route).observe(
                    time.perf_counter() - started
                )
                metrics.requests.labels(
                    method=request.method,
                    route=route,
                    status=str(status_code),
                ).inc()

    @app.get("/health", tags=["Health"], summary="Sonde de vie du portail")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics() -> Response:
        return Response(content=metrics.render(), media_type=CONTENT_TYPE_LATEST)

    def validate_bucket(bucket: str) -> str:
        if bucket not in cfg.allowed_buckets:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="bucket non autorisé",
            )
        return bucket

    @app.get(
        "/api/v1/files/{bucket}",
        tags=["Files"],
        dependencies=[Depends(require_auth)],
        response_model=None,
    )
    def list_files(
        bucket: Annotated[str, Depends(validate_bucket)],
    ) -> dict[str, object]:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="la liste des objets sera livrée en T2",
        )

    return app
