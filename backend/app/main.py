from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import SERVERLESS, settings
from .db import get_db
from .evidence import segment
from .migrate import migrate
from .routers import auth, glass, lab, records


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_migrate:
        migrate()
    yield


app = FastAPI(
    title="WoundLens API",
    version="0.1.0",
    description="Research prototype. Fictional records only. Not a medical device.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, records.router, glass.router, lab.router):
    app.include_router(r)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, err: RequestValidationError) -> JSONResponse:
    """Says what is wrong without repeating what was sent, which could be a password, or a value JSON cannot hold."""
    return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in err.errors()]}, 422)


@app.middleware("http")
async def guard(request: Request, call_next):
    size = request.headers.get("content-length", "0")
    if not size.isdigit() or int(size) > (settings.max_upload_mb + 1) * 1024 * 1024:
        return JSONResponse({"detail": "That is too large to send."}, 413)
    r = await call_next(request)
    r.headers.setdefault("Cache-Control", "no-store")  # records must not stay in a browser or proxy
    r.headers["X-Content-Type-Options"] = "nosniff"
    return r


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "ok": True,
        # false means records live on one server's temporary disk and can vanish
        "durable_storage": not (SERVERLESS and settings.database_url.startswith("sqlite")),
        "boundary_model": segment.available("seg"),
        "tissue_model": segment.available("tissue"),
    }
