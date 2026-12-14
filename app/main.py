
import logging
import sqlite3

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.database.schema import initialize_database

from app.routes.transaction import router as transaction_router
from app.routes.account import router as account_router
from app.routes.recurring import router as recurring_router
from app.routes.report import router as report_router

from app.services.transaction import (
    TransactionNotFoundError,
    TransactionConflictError,
)

from app.services.recurring import RecurringNotFoundError


logger = logging.getLogger(__name__)

FRONTEND_DIRECTORY = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize application resources on startup."""
    initialize_database()
    yield


app = FastAPI(
    title="FinCore API",
    description="Financial Management System",
    version="1.0.0",
    lifespan=lifespan,
)


app.include_router(transaction_router)
app.include_router(account_router)
app.include_router(recurring_router)
app.include_router(report_router)

app.mount(
    "/app",
    StaticFiles(directory=FRONTEND_DIRECTORY, html=True),
    name="frontend",
)


@app.exception_handler(TransactionNotFoundError)
async def transaction_not_found_handler(
    request: Request,
    exception: TransactionNotFoundError,
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": str(exception)},
    )


@app.exception_handler(TransactionConflictError)
async def transaction_conflict_handler(
    request: Request,
    exception: TransactionConflictError,
) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={"detail": str(exception)},
    )


@app.exception_handler(RecurringNotFoundError)
async def recurring_not_found_handler(
    request: Request,
    exception: RecurringNotFoundError,
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": str(exception)},
    )


@app.exception_handler(sqlite3.Error)
async def database_error_handler(
    request: Request,
    exception: sqlite3.Error,
) -> JSONResponse:
    """Handle database errors without exposing internal details."""

    error_code = getattr(
        exception,
        "sqlite_errorcode",
        None,
    )

    if error_code is not None:
        primary_code = error_code & 0xFF

        if primary_code in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        ):
            return JSONResponse(
                status_code=503,
                content={
                    "detail": (
                        "Database temporarily unavailable. "
                        "Please try again shortly."
                    )
                },
                headers={"Retry-After": "1"},
            )

    logger.error(
        "Unexpected database error.",
        exc_info=exception,
    )

    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected database error occurred."
        },
    )


@app.get("/", tags=["System"])
def root() -> dict[str, str]:
    return {
        "application": "FinCore",
        "version": "1.0.0",
        "status": "online",
    }


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    return {"status": "healthy"}
