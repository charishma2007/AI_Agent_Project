"""FastAPI application entry point for RK Fashion World – Autonomous AI Business Agent."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import (
    Base,
    SessionLocal,
    engine,
    backfill_legacy_tenant_data,
    ensure_invoice_whatsapp_columns,
    ensure_owner_identity_columns,
    ensure_tenant_columns,
    ensure_owner_scoped_catalog_uniques,
)
from app.routers import agent_router, auth_router, modules_router
from app.scheduler import start_scheduler, stop_scheduler
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_owner_identity_columns(engine)
    ensure_tenant_columns(engine)
    backfill_legacy_tenant_data(engine)
    ensure_owner_scoped_catalog_uniques(engine)
    ensure_invoice_whatsapp_columns(engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    start_scheduler()
    yield
    stop_scheduler()


settings = get_settings()

app = FastAPI(
    title="RK Fashion World – Autonomous AI Business Agent",
    description="Owner-only autonomous AI business operations backend. You Command. AI Executes.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/uploads/products",
    StaticFiles(directory=str(settings.uploads_dir / "products")),
    name="product_images",
)

app.include_router(auth_router.router)
app.include_router(agent_router.router)
app.include_router(modules_router.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "brand": "RK Fashion World",
        "tagline": "You Command. AI Executes.",
    }
