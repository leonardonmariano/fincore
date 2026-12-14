
from typing import Annotated

from fastapi import APIRouter, Path, status

from app.database.connection import get_connection
from app.repositories.recurring import RecurringRepository
from app.schemas.recurring import (
    RecurringTransactionCreate,
    RecurringTransactionUpdate,
    RecurringTransactionResponse,
    RecurringGenerationRequest,
    RecurringGenerationResponse,
)
from app.services.recurring import RecurringService


router = APIRouter(
    prefix="/recurring",
    tags=["Recurring Transactions"],
)


RecurringId = Annotated[
    int,
    Path(gt=0, le=2**63 - 1),
]


@router.post(
    "",
    response_model=RecurringTransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_recurring(
    data: RecurringTransactionCreate,
) -> RecurringTransactionResponse:
    """Create a recurring transaction rule."""

    with get_connection() as connection:
        repository = RecurringRepository(connection)
        service = RecurringService(repository)

        return service.create(data)


@router.get(
    "",
    response_model=list[RecurringTransactionResponse],
)
def list_recurring() -> list[RecurringTransactionResponse]:
    """List all recurring transaction rules."""

    with get_connection() as connection:
        repository = RecurringRepository(connection)
        service = RecurringService(repository)

        return service.find_all()


@router.post(
    "/generate",
    response_model=RecurringGenerationResponse,
    status_code=status.HTTP_200_OK,
)
def generate_recurring(
    data: RecurringGenerationRequest,
) -> RecurringGenerationResponse:
    """Generate monthly occurrences of active rules for a period."""

    # The service must run first on this connection: it reserves the
    # write lock before reading the active rules.
    with get_connection() as connection:
        repository = RecurringRepository(connection)
        service = RecurringService(repository)

        return service.generate(data)


@router.get(
    "/{recurring_id}",
    response_model=RecurringTransactionResponse,
)
def get_recurring(
    recurring_id: RecurringId,
) -> RecurringTransactionResponse:
    """Retrieve a recurring transaction rule by ID."""

    with get_connection() as connection:
        repository = RecurringRepository(connection)
        service = RecurringService(repository)

        return service.find_by_id(recurring_id)


@router.put(
    "/{recurring_id}",
    response_model=RecurringTransactionResponse,
)
def update_recurring(
    recurring_id: RecurringId,
    data: RecurringTransactionUpdate,
) -> RecurringTransactionResponse:
    """Update a recurring transaction rule."""

    with get_connection() as connection:
        repository = RecurringRepository(connection)
        service = RecurringService(repository)

        return service.update(recurring_id, data)


@router.patch(
    "/{recurring_id}/deactivate",
    response_model=RecurringTransactionResponse,
)
def deactivate_recurring(
    recurring_id: RecurringId,
) -> RecurringTransactionResponse:
    """Deactivate a recurring transaction rule."""

    with get_connection() as connection:
        repository = RecurringRepository(connection)
        service = RecurringService(repository)

        return service.deactivate(recurring_id)
