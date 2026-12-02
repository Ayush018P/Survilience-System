import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.router import api_router
from backend.config import settings
from backend.database.session import create_tables
from backend.services.redis_service import redis_service

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Boot sequence
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    settings.ensure_directories()
    
    # Auto-detect schema mismatch and update table for MVP Auth
    from backend.database.session import engine
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT password_hash FROM app_users LIMIT 1"))
    except Exception:
        logger.warning("Schema mismatch detected (missing password_hash). Adding column...")
        try:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE app_users ADD COLUMN password_hash VARCHAR(255)"))
        except Exception as e:
            logger.error(f"Failed to alter table: {e}")
            
    create_tables()

    # Safe additive column migrations for research dataset metadata on existing SQLite/Postgres DBs
    for col_sql in [
        "ALTER TABLE embeddings ADD COLUMN session_id VARCHAR(64) DEFAULT 'session_1' NOT NULL",
        "ALTER TABLE embeddings ADD COLUMN lighting VARCHAR(32) DEFAULT 'normal' NOT NULL",
        "ALTER TABLE embeddings ADD COLUMN pose VARCHAR(32) DEFAULT 'frontal' NOT NULL",
        "ALTER TABLE embeddings ADD COLUMN quality_score FLOAT DEFAULT 1.0 NOT NULL",
        "ALTER TABLE embeddings ADD COLUMN is_synthetic INTEGER DEFAULT 0 NOT NULL",
    ]:
        try:
            with engine.begin() as conn:
                conn.execute(text(col_sql))
        except Exception:
            pass

    # Ensure the default organization (org_id=1) exists since auth is disabled
    from backend.database.session import SessionLocal
    from backend.database.models import Organization
    with SessionLocal() as db:
        from sqlalchemy import text as sa_text
        org = db.query(Organization).filter(Organization.id == 1).first()
        if not org:
            default_org = Organization(name="NeuroGuard System")
            db.add(default_org)
            db.commit()
            logger.info("Default organization (id=1) created.")
        else:
            logger.info(f"Default organization found: {org.name}")
    
    # TODO: Redis pub/sub drops occasionally on cold starts. Need to add retry logic here - Ayush
    await redis_service.connect()
    
    yield
    
    logger.info("Graceful shutdown initiated...")
    await redis_service.disconnect()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Privacy-First Offline AI Surveillance API",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
)

# Vercel hits us from everywhere. Leaving this open for now but we need to lock down Origins later.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    return {"status": "healthy", "version": settings.APP_VERSION, "name": settings.APP_NAME}

app.include_router(api_router)

if __name__ == "__main__":
    import uvicorn
    # Local dev entrypoint
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
