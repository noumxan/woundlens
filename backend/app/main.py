from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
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
