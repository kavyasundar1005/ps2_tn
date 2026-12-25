from contextlib import asynccontextmanager
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from app.api.routes import router as api_router
from app.core.auth import hash_password
from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.logging import logger
from app.core.migrations import run_safe_migrations
from app.models.models import Role, UploadBatch, User
from app.schemas.schemas import HealthResponse


def _init_db_and_seed() -> None:
    run_safe_migrations(engine)
    db = SessionLocal()
    try:
        role_defs = {
            "officer": "Cyber Crime Investigating Officer",
            "admin": "System Administrator",
            "viewer": "Read-Only Analyst",
        }
        roles: dict[str, Role] = {}
        for r_name, r_desc in role_defs.items():
            role = db.scalar(select(Role).where(Role.name == r_name))
            if not role:
                role = Role(name=r_name, description=r_desc)
                db.add(role)
                db.flush()
            roles[r_name] = role

        seed_users = [
            (
                "karthikeyan@cyberpatrol.local",
                "Insp. R. Karthikeyan",
                "Cyber Crime Wing • Officer",
                roles["officer"].id,
                settings.DEFAULT_OFFICER_PASSWORD,
            ),
            (
                "admin@cyberpatrol.local",
                "System Administrator",
                "Cyber Crime Wing • Admin",
                roles["admin"].id,
                settings.DEFAULT_ADMIN_PASSWORD,
            ),
            (
                "viewer@cyberpatrol.local",
                "Read-Only Desk",
                "Cyber Crime Wing • Viewer",
                roles["viewer"].id,
                settings.DEFAULT_VIEWER_PASSWORD,
            ),
        ]
        for email, full_name, designation, role_id, raw_pw in seed_users:
            existing = db.scalar(select(User).where(User.email == email))
            if not existing:
                db.add(
                    User(
                        email=email,
                        password_hash=hash_password(raw_pw),
                        full_name=full_name,
                        designation=designation,
                        role_id=role_id,
                    )
                )
            elif not existing.password_hash:
                existing.password_hash = hash_password(raw_pw)

        interrupted = db.scalars(
            select(UploadBatch).where(UploadBatch.processing_status == "processing")
        ).all()
        for batch in interrupted:
            batch.processing_status = "interrupted_needs_retry"
            logger.warning("Marked interrupted upload batch %s as interrupted_needs_retry", batch.id)

        db.commit()
    finally:
        db.close()


def _scheduled_monitoring_tick() -> None:
    from datetime import datetime, timedelta, timezone
    from app.models.models import MonitoringRecord
    from app.services.monitoring import run_monitoring_check

    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        active_records = db.scalars(
            select(MonitoringRecord).where(MonitoringRecord.is_active == True)  # noqa: E712
        ).all()
        for rec in active_records:
            if rec.last_checked_at is not None:
                last_dt = rec.last_checked_at.replace(tzinfo=timezone.utc)
                if (now - last_dt) < timedelta(hours=rec.frequency_hours):
                    continue
            run_monitoring_check(db, rec, actor_name="APScheduler Monitoring")
    except Exception:
        logger.exception("Scheduled monitoring tick failed")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_storage_dirs()
    _init_db_and_seed()
    scheduler = None
    if settings.MONITORING_ENABLED:
        scheduler = BackgroundScheduler()
        scheduler.add_job(
            _scheduled_monitoring_tick,
            "interval",
            hours=1,
            id="periodic_monitoring_tick",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler monitoring started")
    logger.info("Backend initialized (%s)", settings.ENVIRONMENT)
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title=settings.APP_NAME, version="0.2.1", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health_check():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        logger.exception("Database health check failed")
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.APP_NAME,
        environment=settings.ENVIRONMENT,
        database_connected=db_ok,
    )
