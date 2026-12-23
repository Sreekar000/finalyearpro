import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.routers import alerts, auth, backtest, decisions, ml, stocks, strategies
from app.services.predefined_strategies import seed_predefined_strategies
from app.services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure schema exists for local/dev startup; production uses `alembic upgrade head`.
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        created = seed_predefined_strategies(db)
        if created:
            logger.info("Seeded %d predefined strategies.", created)
    finally:
        db.close()

    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title=settings.APP_TITLE,
    description=settings.APP_SUBTITLE,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


app.include_router(auth.router)
app.include_router(stocks.router)
app.include_router(strategies.router)
app.include_router(backtest.router)
app.include_router(ml.router)
app.include_router(decisions.router)
app.include_router(alerts.router)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "stock-dss-fastapi", "version": settings.APP_VERSION}


@app.get("/", tags=["Root"])
def root():
    return {
        "title": settings.APP_TITLE,
        "subtitle": settings.APP_SUBTITLE,
        "docs": "/docs",
        "health": "/api/health",
    }
