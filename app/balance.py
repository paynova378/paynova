
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Merchant,
    BalanceTransaction,
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
)
from app.auth import get_current_merchant

router = APIRouter(
    prefix="/balance",
    tags=["Merchant Balance"]
)


@router.get("/")
def get_balance(
    db: Session = Depends(get_db),
    merchant: Merchant = Depends(get_current_merchant)
):
    currency = merchant.account_currency or "INR"

    # ==================================
    # MERCHANT LEDGER ACCOUNTS
    # ==================================

    accounts = (
        db.query(LedgerAccount)
        .filter(
            LedgerAccount.owner_type == "merchant",
            LedgerAccount.owner_id == merchant.id,
            LedgerAccount.account_type == "liability",
            LedgerAccount.currency == currency,
        )
        .all()
    )

    account_ids = [account.id for account in accounts]

    # ==================================
    # POSTED LEDGER ENTRIES
    # ==================================

    ledger_entries = []

    if account_ids:
        ledger_entries = (
            db.query(LedgerEntry, LedgerTransaction)
            .join(
                LedgerTransaction,
                LedgerEntry.transaction_id == LedgerTransaction.id
            )
            .filter(
                LedgerEntry.ledger_account_id.in_(account_ids),
                LedgerTransaction.status == "posted",
                LedgerEntry.currency == currency,
            )
            .order_by(
                LedgerTransaction.posted_at.desc(),
                LedgerEntry.created_at.desc()
            )
            .all()
        )

    # A merchant payable is a liability:
    # credits increase the merchant balance;
    # debits decrease the merchant balance.

    balance_paise = 0

    for entry, transaction in ledger_entries:
        if entry.entry_type == "credit":
            balance_paise += entry.amount_paise
        elif entry.entry_type == "debit":
            balance_paise -= entry.amount_paise

    # ==================================
    # LEGACY SANDBOX TRANSACTIONS
    # ==================================

    sandbox_transactions = (
        db.query(BalanceTransaction)
        .filter(
            BalanceTransaction.merchant_id == merchant.id
        )
        .order_by(
            BalanceTransaction.created_at.desc()
        )
        .all()
    )

    sandbox_balance_paise = sum(
        transaction.amount_paise
        if transaction.transaction_type == "credit"
        else -transaction.amount_paise
        if transaction.transaction_type == "debit"
        else 0
        for transaction in sandbox_transactions
    )

    # ==================================
    # RESPONSE
    # ==================================

    return {
        "merchant_id": merchant.id,
        "account_reference": merchant.account_reference,
        "business_name": merchant.business_name,

        "currency": currency,

        "balance_paise": balance_paise,
        "balance_rupees": balance_paise / 100,

        "ledger_status": "active",

        "sandbox_balance_paise": sandbox_balance_paise,
        "sandbox_balance_rupees": sandbox_balance_paise / 100,

        "environment": "sandbox",
        "live_balance_enabled": False,
        "withdrawals_enabled": False,

        "transactions": [
            {
                "transaction_id": transaction.id,
                "reference_id": transaction.reference_id,
                "transaction_type": transaction.transaction_type,
                "entry_id": entry.id,
                "entry_type": entry.entry_type,
                "amount_paise": entry.amount_paise,
                "amount_rupees": entry.amount_paise / 100,
                "currency": entry.currency,
                "description": transaction.description,
                "posted_at": (
                    transaction.posted_at.isoformat()
                    if transaction.posted_at else None
                ),
            }
            for entry, transaction in ledger_entries
        ],

        "sandbox_transactions": [
            {
                "transaction_id": transaction.id,
                "amount_paise": transaction.amount_paise,
                "amount_rupees": transaction.amount_paise / 100,
                "type": transaction.transaction_type,
                "description": transaction.description,
                "source": transaction.source,
                "created_at": transaction.created_at.isoformat(),
            }
            for transaction in sandbox_transactions
        ],
    }
  
