from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path

from app.database.connection import get_connection
from app.repositories.account import AccountRepository
from app.services.account import AccountService
from app.schemas.account import AccountResponse, AccountSettlement
from app.schemas.transaction import IsoDate


router = APIRouter(tags=["Accounts"])

TransactionId = Annotated[
    int,
    Path(gt=0, le=2**63 - 1),
]


@router.get(
    "/accounts/payable",
    response_model=list[AccountResponse],
    summary="List payable accounts",
)
def list_payable_accounts(
    reference_date: IsoDate | None = None,
) -> list[AccountResponse]:
    with get_connection() as connection:
        service = AccountService(
            AccountRepository(connection)
        )

        return service.find_payable(
            reference_date or date.today()
        )


@router.get(
    "/accounts/receivable",
    response_model=list[AccountResponse],
    summary="List receivable accounts",
)
def list_receivable_accounts(
    reference_date: IsoDate | None = None,
) -> list[AccountResponse]:
    with get_connection() as connection:
        service = AccountService(
            AccountRepository(connection)
        )

        return service.find_receivable(
            reference_date or date.today()
        )


@router.get(
    "/accounts/overdue",
    response_model=list[AccountResponse],
    summary="List overdue accounts",
)
def list_overdue_accounts(
    reference_date: IsoDate | None = None,
) -> list[AccountResponse]:
    with get_connection() as connection:
        service = AccountService(
            AccountRepository(connection)
        )

        return service.find_overdue(
            reference_date or date.today()
        )


@router.get(
    "/accounts/settled",
    response_model=list[AccountResponse],
    summary="List settled accounts",
)
def list_settled_accounts(
    reference_date: IsoDate | None = None,
) -> list[AccountResponse]:
    with get_connection() as connection:
        service = AccountService(
            AccountRepository(connection)
        )

        return service.find_settled(
            reference_date or date.today()
        )


@router.patch(
    "/transactions/{transaction_id}/settle",
    response_model=AccountResponse,
    summary="Settle a financial transaction",
    responses={
        404: {"description": "Transaction not found"},
        409: {"description": "Transaction operation conflict"},
    },
)
def settle_transaction(
    transaction_id: TransactionId,
    data: AccountSettlement,
) -> AccountResponse:
    with get_connection() as connection:
        service = AccountService(
            AccountRepository(connection)
        )

        return service.settle(transaction_id, data)


@router.patch(
    "/transactions/{transaction_id}/cancel",
    response_model=AccountResponse,
    summary="Cancel a financial transaction",
    responses={
        404: {"description": "Transaction not found"},
        409: {"description": "Transaction operation conflict"},
    },
)
def cancel_transaction(
    transaction_id: TransactionId,
) -> AccountResponse:
    with get_connection() as connection:
        service = AccountService(
            AccountRepository(connection)
        )

        return service.cancel(transaction_id)
