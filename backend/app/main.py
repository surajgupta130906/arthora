from pathlib import Path

from fastapi.staticfiles import StaticFiles

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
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

@app.exception_handler(RequestValidationError)
async def safe_validation(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/v1/auth/"):
        return JSONResponse(status_code=422, content={"detail":[
            {"loc":list(error["loc"]), "msg":error["msg"]} for error in exc.errors()]})
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if (
        request.url.path.startswith("/api/v1/auth/")
        and settings.AUTH_MAIL_MODE == "local"
        and settings.APP_ENV in ("development", "test")
    ):
        response.headers["X-Arthora-Mail"] = "local"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
    if settings.APP_ENV in ("production", "staging"):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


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
