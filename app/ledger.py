
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.exc import IntegrityError

from app.models import (
    LedgerAccount,
    LedgerTransaction,
    LedgerEntry,
    PlatformLedgerEntry,
    utc_now,
)


# ==================================
# LEDGER VALIDATION
# ==================================

def validate_entries(entries, currency):
    if not isinstance(entries, list) or len(entries) < 2:
        raise ValueError("At least two ledger entries are required")

    total_debits = 0
    total_credits = 0

    for entry in entries:
        entry_type = entry.get("entry_type")
        amount = entry.get("amount_paise")
        entry_currency = entry.get("currency", currency)

        if entry_type not in ("debit", "credit"):
            raise ValueError("Entry type must be debit or credit")

        if not isinstance(amount, int) or isinstance(amount, bool):
            raise ValueError("Amount must be an integer in paise")

        if amount <= 0:
            raise ValueError("Entry amount must be positive")

        if entry_currency != currency:
            raise ValueError("All entries must use the transaction currency")

        if entry_type == "debit":
            total_debits += amount
        else:
            total_credits += amount

    if total_debits != total_credits:
        raise ValueError("Ledger transaction is not balanced")


# ==================================
# IDEMPOTENCY COMPARISON
# ==================================

def entries_match(transaction, entries):
    existing = sorted(
        [
            (
                item.ledger_account_id,
                item.entry_type,
                item.amount_paise,
                item.currency,
            )
            for item in transaction.entries
        ]
    )

    requested = sorted(
        [
            (
                item["ledger_account_id"],
                item["entry_type"],
                item["amount_paise"],
                item.get("currency", transaction.currency),
            )
            for item in entries
        ]
    )

    return existing == requested


# ==================================
# DOUBLE-ENTRY LEDGER POSTING
# ==================================

def post_ledger_transaction(
    db: Session,
    reference_id: str,
    transaction_type: str,
    entries: list,
    description: str = None,
    currency: str = "INR",
):
    """
    Create and post a balanced double-entry transaction.

    Does not commit the caller's entire database transaction.
    Uses a savepoint for atomic ledger posting.
    """

    if not reference_id or not reference_id.strip():
        raise ValueError("Transaction reference is required")

    if not transaction_type:
        raise ValueError("Transaction type is required")

    if not currency or len(currency) != 3:
        raise ValueError("A valid three-letter currency is required")

    validate_entries(entries, currency)

    existing = (
        db.query(LedgerTransaction)
        .options(selectinload(LedgerTransaction.entries))
        .filter(
            LedgerTransaction.reference_id == reference_id
        )
        .first()
    )

    if existing:
        if (
            existing.status == "posted"
            and existing.transaction_type == transaction_type
            and existing.currency == currency
            and entries_match(existing, entries)
        ):
            return existing

        raise ValueError(
            "Reference already exists with different transaction data"
        )

    try:
        with db.begin_nested():

            # Verify that every account exists, is active,
            # and uses the transaction currency.
            account_ids = {
                item["ledger_account_id"] for item in entries
            }

            accounts = (
                db.query(LedgerAccount)
                .filter(LedgerAccount.id.in_(account_ids))
                .all()
            )

            account_map = {
                account.id: account for account in accounts
            }

            if len(account_map) != len(account_ids):
                raise ValueError("One or more ledger accounts do not exist")

            for account_id in account_ids:
                account = account_map[account_id]

                if account.status != "active":
                    raise ValueError("Ledger account is not active")

                if account.currency != currency:
                    raise ValueError(
                        "Ledger account currency does not match"
                    )

            transaction = LedgerTransaction(
                reference_id=reference_id,
                transaction_type=transaction_type,
                description=description,
                currency=currency,
                status="pending",
            )

            db.add(transaction)
            db.flush()

            for item in entries:
                db.add(
                    LedgerEntry(
                        transaction_id=transaction.id,
                        ledger_account_id=item["ledger_account_id"],
                        entry_type=item["entry_type"],
                        amount_paise=item["amount_paise"],
                        currency=currency,
                    )
                )

            db.flush()

            # Mark posted only after all entries have been validated
            # and successfully inserted.
            transaction.status = "posted"
            transaction.posted_at = utc_now()

            db.flush()

        db.refresh(transaction)

        return transaction

    except IntegrityError:
        # The savepoint is rolled back, not the caller's outer transaction.
        existing = (
            db.query(LedgerTransaction)
            .options(selectinload(LedgerTransaction.entries))
            .filter(
                LedgerTransaction.reference_id == reference_id
            )
            .first()
        )

        if (
            existing
            and existing.status == "posted"
            and existing.transaction_type == transaction_type
            and existing.currency == currency
            and entries_match(existing, entries)
        ):
            return existing

        raise ValueError(
            "Ledger transaction could not be created because "
            "of a database integrity conflict"
        )


# ==================================
# LEGACY PLATFORM REVENUE RECORDING
# ==================================

def record_platform_revenue(
    db: Session,
    reference_id: str,
    amount_paise: int,
    description: str,
    source: str = "sandbox",
):
    """
    Legacy platform revenue record.
    Sandbox use only.
    """

    if not reference_id:
        raise ValueError("Revenue reference is required")

    if not isinstance(amount_paise, int) or isinstance(amount_paise, bool):
        raise ValueError("Revenue must be an integer in paise")

    if amount_paise <= 0:
        raise ValueError("Revenue amount must be positive")

    if source != "sandbox":
        raise ValueError("Only sandbox entries are allowed")

    existing = (
        db.query(PlatformLedgerEntry)
        .filter(
            PlatformLedgerEntry.reference_id == reference_id
        )
        .first()
    )

    if existing:
        if (
            existing.amount_paise == amount_paise
            and existing.entry_type == "platform_revenue"
        ):
            return existing

        raise ValueError(
            "Revenue reference already exists with different data"
        )

    try:
        with db.begin_nested():
            entry = PlatformLedgerEntry(
                reference_id=reference_id,
                entry_type="platform_revenue",
                amount_paise=amount_paise,
                currency="INR",
                description=description,
                source="sandbox",
            )

            db.add(entry)
            db.flush()

        return entry

    except IntegrityError:
        existing = (
            db.query(PlatformLedgerEntry)
            .filter(
                PlatformLedgerEntry.reference_id == reference_id
            )
            .first()
        )

        if (
            existing
            and existing.amount_paise == amount_paise
            and existing.entry_type == "platform_revenue"
        ):
            return existing

        raise ValueError("Revenue reference conflict")
      
