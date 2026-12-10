
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.database.schema import initialize_database
from app.routes.transaction import router as transaction_router
from app.routes.account import router as account_router
from app.services.transaction import (
    TransactionNotFoundError,
    TransactionConflictError,
)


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


# Register application routers
app.include_router(transaction_router)
app.include_router(account_router)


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
