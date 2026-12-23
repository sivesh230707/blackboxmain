from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings, get_settings
from .models.schemas import HealthOut
from .routers import ask, auth, devices, ingest, lectures, search, settings as settings_router, share, simulations, teacher, ws
from .services.container import Runtime
from .services.jobs import JobWorker
from .services.providers import ProviderError
from .utils import iso

logger = logging.getLogger("blackbox")


def configure_logging(settings: Settings) -> None:
    root = logging.getLogger()
    if getattr(root, "_blackbox_configured", False):
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    root.addHandler(stream)
    try:
        settings.logs_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(
            settings.logs_dir / "backend.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except Exception:
        pass
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
    root._blackbox_configured = True  # type: ignore[attr-defined]


def _katex_candidates() -> list[Path]:
    here = Path(__file__).resolve().parent
    return [
        here / "assets" / "katex",
        here.parent.parent.parent / "frontend" / "node_modules" / "katex" / "dist",
        here.parent / "node_modules" / "katex" / "dist",
    ]


def find_katex_dist() -> Path | None:
    for p in _katex_candidates():
        if (p / "katex.min.js").exists() and (p / "katex.min.css").exists():
            return p
    return None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        import asyncio

        from .seed import ensure_seeded

        rt = Runtime(settings)
        app.state.rt = rt
        # First run: seed the demo accounts and lectures through the real indexing pipeline.
        seed_result = await asyncio.to_thread(ensure_seeded, rt)
        if seed_result.get("status") == "seeded":
            logger.info("First-run demo seed created: %s", seed_result)
        worker = JobWorker(rt, poll_interval=0.4)
        rt.worker = worker
        await worker.start()
        # Warm up the local embedding model in the background so the first search is fast.
        app.state.warmup_task = asyncio.create_task(asyncio.to_thread(rt.embeddings.warmup))
        logger.info(
            "Blackbox backend %s ready | data=%s | stt=%s | embeddings=%s | vectors=%s",
            settings.version, settings.data_dir, rt.stt.backend, rt.embeddings.backend, rt.vectors.name,
        )
        try:
            yield
        finally:
            await worker.stop()
            logger.info("Blackbox backend stopped")

    app = FastAPI(
        title="Blackbox API",
        version=settings.version,
        description=(
            "Classroom Intelligence System backend: device ingestion, local Whisper transcription, "
            "board understanding, hybrid vector + keyword retrieval, grounded RAG chat, summaries and teacher analytics."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^(app://.*|http://(localhost|127\.0\.0\.1)(:\d+)?|https?://[^/]+)$",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        # Keep only JSON-serialisable fields (ctx may hold live exception objects).
        errors = [
            {"loc": list(e.get("loc", [])), "msg": str(e.get("msg", "invalid")), "type": str(e.get("type", ""))}
            for e in exc.errors()[:8]
        ]
        msg = "; ".join(
            f"{'.'.join(str(x) for x in e['loc'][1:]) or 'request'}: {e['msg']}" for e in errors[:4]
        )
        return JSONResponse(status_code=422, content={"detail": msg or "Invalid request.", "errors": errors})

    @app.exception_handler(ProviderError)
    async def provider_handler(request: Request, exc: ProviderError):
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": f"Unexpected server error: {type(exc).__name__}"})

    for r in (
        auth.router, devices.router, ingest.router, lectures.router, lectures.capture_router, simulations.router,
        ask.router, search.router, teacher.router, settings_router.router, share.router, ws.router,
    ):
        app.include_router(r)

    katex = find_katex_dist()
    if katex:
        app.mount("/share-assets/katex", StaticFiles(directory=str(katex)), name="share-katex")
    else:
        logger.warning("KaTeX dist not found; shared pages will not render math until assets are available.")

    @app.get("/health", response_model=HealthOut, tags=["system"])
    def health(request: Request):
        rt: Runtime = request.app.state.rt
        providers, demo_ai = rt.health_providers()
        return {
            "status": "ok",
            "version": settings.version,
            "data_dir": str(settings.data_dir),
            "providers": providers,
            "stt_backend": rt.stt.backend,
            "embedding_backend": rt.embeddings.backend,
            "demo_ai": demo_ai,
        }

    @app.get("/api/meta", tags=["system"])
    def meta(request: Request):
        rt: Runtime = request.app.state.rt
        providers, demo_ai = rt.health_providers()
        return {
            "version": settings.version,
            "server_time": iso(),
            "providers": providers,
            "demo_ai": demo_ai,
            "ssrf_guard": True,
            "vector_backend": rt.vectors.name,
            "vector_count": rt.vector_count(),
        }

    return app


app = create_app()


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="blackbox-backend", description="Blackbox FastAPI backend")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--seed-only", action="store_true", help="Seed demo data into the data directory and exit")
    parser.add_argument("--export-openapi", default=None, help="Write OpenAPI JSON to this path and exit")
    args = parser.parse_args(argv)

    settings = Settings()
    if args.host:
        settings.host = args.host
    if args.port:
        settings.port = args.port
    settings.ensure_dirs()
    configure_logging(settings)

    if args.seed_only:
        from .seed.run import seed_demo

        result = seed_demo(settings, force=True)
        print(f"Seeded Blackbox demo: {result}")
        return 0

    if args.export_openapi:
        import json

        export_app = create_app(settings)
        Path(args.export_openapi).parent.mkdir(parents=True, exist_ok=True)
        Path(args.export_openapi).write_text(json.dumps(export_app.openapi(), indent=2), encoding="utf-8")
        print(f"Wrote OpenAPI spec to {args.export_openapi}")
        return 0

    import uvicorn

    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level=settings.log_level)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
