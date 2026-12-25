from pathlib import Path

from fastapi.staticfiles import StaticFiles

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.database.engine import engine

from app.modules.auth.models import User
from app.modules.auth.router import router as auth_router
from app.modules.workspace.router import router as workspace_router

from app.modules.organizations.models import (
    Organization,
    Membership,
)

from app.modules.demo.router import router as demo_router


app = FastAPI(
    title=settings.APP_NAME,
    description="Financial intelligence and operational planning API",
    version=settings.APP_VERSION
)

app.include_router(demo_router)
app.include_router(auth_router)
app.include_router(workspace_router)


@app.get("/api/v1/health")
def health_check():

    return {
        "status": "healthy",
        "version": settings.APP_VERSION
    }


@app.get("/api/v1/ready")
def readiness_check():

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected"
        }

    except SQLAlchemyError:

        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

# Serve the production React frontend.

PROJECT_ROOT = Path(__file__).resolve().parents[2]

FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

if FRONTEND_DIST.is_dir():

    app.mount(
        "/",
        StaticFiles(
            directory=str(FRONTEND_DIST),
            html=True,
        ),
        name="frontend",
    )    
