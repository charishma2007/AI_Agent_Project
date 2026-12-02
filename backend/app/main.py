"""FastAPI application entry point for RK Fashion World – Autonomous AI Business Agent."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import agent_router, auth_router, modules_router
from app.scheduler import start_scheduler, stop_scheduler
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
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

app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")
app.mount("/pdfs", StaticFiles(directory=str(settings.pdfs_dir)), name="pdfs")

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
