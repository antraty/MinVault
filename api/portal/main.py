"""Application FastAPI du portail MinVault."""

import time
from typing import Annotated
from urllib.parse import urlencode

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, PackageLoader
from prometheus_client import CONTENT_TYPE_LATEST

from .auth import build_auth_dependency
from .config import Settings
from .metrics import PortalMetrics
from .storage import PortalStorage


def _route_name(request: Request) -> str:
    """Nom de route borné, jamais le chemin brut (cardinalité maîtrisée)."""
    route = request.scope.get("route")
    name = getattr(route, "name", None)
    if name:
        return str(name)
    endpoint = request.scope.get("endpoint")
    return getattr(endpoint, "__name__", "unmatched")


def create_app(
    settings: Settings | None = None,
    storage: PortalStorage | None = None,
) -> FastAPI:
    cfg = settings if settings is not None else Settings.from_env()
    metrics = storage.metrics if storage is not None else PortalMetrics()
    portal_storage = (
        storage if storage is not None else PortalStorage(cfg, metrics)
    )
    require_auth = build_auth_dependency(cfg)
    jinja_env = Environment(
        loader=PackageLoader("portal", "templates"),
        autoescape=True,
    )

    app = FastAPI(
        title="MinVault Portal API",
        description="Portail applicatif de MinVault (v1.3).",
        version="1.3.0",
    )
    app.state.settings = cfg
    app.state.metrics = metrics
    app.state.storage = portal_storage
    app.state.jinja = jinja_env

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
        summary="Lister les objets d'un bucket",
        dependencies=[Depends(require_auth)],
    )
    def list_files(
        bucket: Annotated[str, Depends(validate_bucket)],
        prefix: str = "",
        continuation_token: str | None = None,
        max_keys: Annotated[int, Query(ge=1, le=100)] = 100,
    ) -> dict[str, object]:
        return portal_storage.list_objects(
            bucket=bucket,
            prefix=prefix,
            continuation_token=continuation_token,
            max_keys=max_keys,
        )

    @app.get(
        "/api/v1/files/{bucket}/{key:path}/download-url",
        tags=["Files"],
        summary="Générer une URL de téléchargement pré-signée",
        dependencies=[Depends(require_auth)],
    )
    def get_download_url(
        bucket: Annotated[str, Depends(validate_bucket)],
        key: str,
    ) -> dict[str, object]:
        return portal_storage.generate_download_url(bucket=bucket, key=key)

    @app.post(
        "/api/v1/files/{bucket}",
        tags=["Files"],
        summary="Envoyer un fichier dans un bucket",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_auth)],
    )
    async def upload_file(
        bucket: Annotated[str, Depends(validate_bucket)],
        file: Annotated[UploadFile, File(...)],
        key: Annotated[str | None, Form()] = None,
    ) -> dict[str, object]:
        return await portal_storage.upload_file(bucket=bucket, file=file, key=key)

    @app.get(
        "/ui",
        include_in_schema=False,
        dependencies=[Depends(require_auth)],
    )
    def ui_root() -> RedirectResponse:
        default_bucket = (
            "documents"
            if "documents" in cfg.allowed_buckets
            else sorted(cfg.allowed_buckets)[0]
        )
        return RedirectResponse(
            url=f"/ui/files/{default_bucket}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    @app.get(
        "/ui/files/{bucket}",
        response_class=HTMLResponse,
        include_in_schema=False,
        dependencies=[Depends(require_auth)],
    )
    def ui_list_files(
        bucket: Annotated[str, Depends(validate_bucket)],
        prefix: str = "",
        continuation_token: str | None = None,
        message: str | None = None,
        error: str | None = None,
    ) -> HTMLResponse:
        listing = portal_storage.list_objects(
            bucket=bucket,
            prefix=prefix,
            continuation_token=continuation_token,
        )
        items = [
            {
                **item,
                "download_url": portal_storage.presign_download_url(
                    bucket, item["key"]
                ),
            }
            for item in listing["items"]
        ]
        template = jinja_env.get_template("files.html")
        html = template.render(
            bucket=bucket,
            allowed_buckets=sorted(cfg.allowed_buckets),
            prefix=prefix,
            items=items,
            is_truncated=listing["is_truncated"],
            next_continuation_token=listing["next_continuation_token"],
            message=message,
            error=error,
        )
        return HTMLResponse(content=html)

    @app.post(
        "/ui/files/{bucket}",
        include_in_schema=False,
        dependencies=[Depends(require_auth)],
    )
    async def ui_upload_file(
        bucket: Annotated[str, Depends(validate_bucket)],
        file: Annotated[UploadFile, File(...)],
        key: Annotated[str | None, Form()] = None,
    ) -> RedirectResponse:
        try:
            result = await portal_storage.upload_file(
                bucket=bucket, file=file, key=key
            )
            query = urlencode(
                {"message": f"Fichier envoyé : {result['key']}"}
            )
        except HTTPException as exc:
            query = urlencode({"error": str(exc.detail)})
        return RedirectResponse(
            url=f"/ui/files/{bucket}?{query}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return app
