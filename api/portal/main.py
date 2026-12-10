"""Application FastAPI du portail MinVault."""

import time
from pathlib import Path
from typing import Annotated
from urllib.parse import quote, urlencode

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
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, PackageLoader
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import BaseModel

from .auth import (
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    build_auth_dependency,
    create_session_token,
    credentials_are_valid,
    session_username,
)
from .config import Settings
from .metrics import PortalMetrics
from .storage import PortalStorage


class RestoreRequest(BaseModel):
    version_id: str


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
        servers=[{"url": cfg.public_url, "description": "Portail HTTPS"}],
    )
    app.mount(
        "/static",
        StaticFiles(directory=Path(__file__).resolve().parent / "static"),
        name="static",
    )
    app.state.settings = cfg
    app.state.metrics = metrics
    app.state.storage = portal_storage
    app.state.jinja = jinja_env

    def safe_next_path(value: str | None) -> str:
        """Keep post-login redirects inside the portal."""
        if (
            value
            and value.startswith("/ui/")
            and not value.startswith("//")
            and "\\" not in value
        ):
            return value
        if value == "/ui":
            return value
        return "/ui"

    def require_ui_session(request: Request) -> str:
        username = session_username(cfg, request.cookies.get(SESSION_COOKIE))
        if username:
            return username
        query = request.url.query
        destination = request.url.path + (f"?{query}" if query else "")
        login_url = "/login?" + urlencode({"next": safe_next_path(destination)})
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": login_url},
        )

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

    @app.middleware("http")
    async def protect_api_writes(request: Request, call_next):
        if request.method == "POST" and request.url.path.startswith("/api/v1/files/"):
            try:
                require_same_origin(request)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
            if request.url.path.endswith("/restore"):
                media_type = request.headers.get("content-type", "").split(";", 1)[0]
                if media_type.strip().lower() != "application/json":
                    return JSONResponse(
                        {"detail": "Content-Type application/json requis"}, status_code=415
                    )
        return await call_next(request)

    @app.get(
        "/health",
        tags=["Health"],
        summary="Sonde de vie du portail",
        openapi_extra={"security": []},
    )
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse, include_in_schema=False)
    def login_page(
        request: Request, next: str = "/ui"
    ) -> Response:
        destination = safe_next_path(next)
        if session_username(cfg, request.cookies.get(SESSION_COOKIE)):
            return RedirectResponse(destination, status_code=status.HTTP_303_SEE_OTHER)
        template = jinja_env.get_template("login.html")
        return HTMLResponse(template.render(next=destination, error=None))

    @app.post("/login", response_class=HTMLResponse, include_in_schema=False)
    def login(
        request: Request,
        username: Annotated[str, Form()],
        password: Annotated[str, Form()],
        next: Annotated[str, Form()] = "/ui",
    ) -> Response:
        require_same_origin(request)
        destination = safe_next_path(next)
        if not credentials_are_valid(cfg, username, password):
            template = jinja_env.get_template("login.html")
            return HTMLResponse(
                template.render(
                    next=destination,
                    error="Identifiant ou mot de passe incorrect.",
                ),
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        response = RedirectResponse(destination, status_code=status.HTTP_303_SEE_OTHER)
        response.set_cookie(
            key=SESSION_COOKIE,
            value=create_session_token(cfg, username),
            max_age=SESSION_TTL_SECONDS,
            httponly=True,
            secure=cfg.public_url.lower().startswith("https://"),
            samesite="lax",
            path="/",
        )
        return response

    @app.post("/logout", include_in_schema=False)
    def logout(request: Request) -> RedirectResponse:
        require_same_origin(request)
        response = RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
        return response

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

    def require_same_origin(request: Request) -> None:
        origin = request.headers.get("origin")
        if origin is not None and origin.rstrip("/").lower() != cfg.public_url.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="origine non autorisée",
            )
        sec_fetch_site = request.headers.get("sec-fetch-site")
        if (
            sec_fetch_site is not None
            and sec_fetch_site.lower() not in ("same-origin", "none")
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="requête cross-site refusée",
            )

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
        "/api/v1/files/{bucket}/{key:path}/versions",
        tags=["Files"],
        summary="Lister les versions d'un objet",
        dependencies=[Depends(require_auth)],
    )
    def list_versions(
        bucket: Annotated[str, Depends(validate_bucket)],
        key: str,
        key_marker: str | None = None,
        version_id_marker: str | None = None,
        max_keys: Annotated[int, Query(ge=1, le=100)] = 100,
    ) -> dict[str, object]:
        return portal_storage.list_object_versions(
            bucket=bucket,
            key=key,
            key_marker=key_marker,
            version_id_marker=version_id_marker,
            max_keys=max_keys,
        )

    @app.post(
        "/api/v1/files/{bucket}/{key:path}/restore",
        tags=["Files"],
        summary="Restaurer une version antérieure d'un objet",
        dependencies=[Depends(require_auth)],
    )
    def restore_file_version(
        bucket: Annotated[str, Depends(validate_bucket)],
        key: str,
        payload: RestoreRequest,
    ) -> dict[str, object]:
        return portal_storage.restore_version(
            bucket=bucket,
            key=key,
            version_id=payload.version_id,
        )

    @app.get(
        "/ui",
        include_in_schema=False,
        dependencies=[Depends(require_ui_session)],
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
        dependencies=[Depends(require_ui_session)],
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
        dependencies=[Depends(require_ui_session), Depends(require_same_origin)],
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

    @app.get(
        "/ui/files/{bucket}/{key:path}/versions",
        response_class=HTMLResponse,
        include_in_schema=False,
        dependencies=[Depends(require_ui_session)],
    )
    def ui_list_versions(
        bucket: Annotated[str, Depends(validate_bucket)],
        key: str,
        key_marker: str | None = None,
        version_id_marker: str | None = None,
        message: str | None = None,
        error: str | None = None,
    ) -> HTMLResponse:
        history = portal_storage.list_object_versions(
            bucket=bucket,
            key=key,
            key_marker=key_marker,
            version_id_marker=version_id_marker,
        )
        template = jinja_env.get_template("versions.html")
        html = template.render(
            bucket=bucket,
            allowed_buckets=sorted(cfg.allowed_buckets),
            key=history["key"],
            versions=history["versions"],
            is_truncated=history["is_truncated"],
            next_key_marker=history["next_key_marker"],
            next_version_id_marker=history["next_version_id_marker"],
            message=message,
            error=error,
        )
        return HTMLResponse(content=html)

    @app.post(
        "/ui/files/{bucket}/{key:path}/restore",
        include_in_schema=False,
        dependencies=[Depends(require_ui_session), Depends(require_same_origin)],
    )
    def ui_restore_version(
        bucket: Annotated[str, Depends(validate_bucket)],
        key: str,
        version_id: Annotated[str, Form(...)],
    ) -> RedirectResponse:
        try:
            result = portal_storage.restore_version(
                bucket=bucket,
                key=key,
                version_id=version_id,
            )
            query = urlencode(
                {
                    "message": (
                        f"Version {result['restored_from_version_id']} restaurée"
                        f" (nouvelle version : {result['version_id']})"
                    )
                }
            )
        except HTTPException as exc:
            query = urlencode({"error": str(exc.detail)})
        return RedirectResponse(
            url=f"/ui/files/{bucket}/{quote(key, safe='/')}/versions?{query}",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    return app
