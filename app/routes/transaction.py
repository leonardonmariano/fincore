
from typing import Annotated

from fastapi import APIRouter, Path, Response, status

from app.database.connection import get_connection
from app.repositories.transaction import TransactionRepository
from app.services.transaction import TransactionService
from app.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
    TransactionResponse,
)


router = APIRouter(
    prefix="/transactions",
    tags=["Transactions"],
)

TransactionId = Annotated[
    int,
    Path(gt=0, le=2**63 - 1),
]


@router.post(
    "",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create transaction",
    description="Create a new financial transaction.",
)
def create_transaction(
    data: TransactionCreate,
) -> TransactionResponse:
    with get_connection() as connection:
        service = TransactionService(
            TransactionRepository(connection)
        )

        return service.create(data)


@router.get(
    "",
    response_model=list[TransactionResponse],
    summary="List transactions",
    description="Retrieve all financial transactions.",
)
def list_transactions() -> list[TransactionResponse]:
    with get_connection() as connection:
        service = TransactionService(
            TransactionRepository(connection)
        )

        return service.find_all()


@router.get(
    "/{transaction_id}",
    response_model=TransactionResponse,
    summary="Get transaction",
    description="Retrieve a financial transaction by its ID.",
    responses={
        404: {"description": "Transaction not found"},
    },
)
def get_transaction(
    transaction_id: TransactionId,
) -> TransactionResponse:
    with get_connection() as connection:
        service = TransactionService(
            TransactionRepository(connection)
        )

        return service.find_by_id(transaction_id)


@router.put(
    "/{transaction_id}",
    response_model=TransactionResponse,
    summary="Update transaction",
    description="Update the editable fields of a pending transaction.",
    responses={
        404: {"description": "Transaction not found"},
        409: {"description": "Transaction operation conflict"},
    },
)
def update_transaction(
    transaction_id: TransactionId,
    data: TransactionUpdate,
) -> TransactionResponse:
    with get_connection() as connection:
        service = TransactionService(
            TransactionRepository(connection)
        )

        return service.update(transaction_id, data)


@router.delete(
    "/{transaction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete transaction",
    description="Delete a pending, non-recurring transaction.",
    responses={
        404: {"description": "Transaction not found"},
        409: {"description": "Transaction operation conflict"},
    },
)
def delete_transaction(
    transaction_id: TransactionId,
) -> Response:
    with get_connection() as connection:
        service = TransactionService(
            TransactionRepository(connection)
        )

        service.delete(transaction_id)

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
