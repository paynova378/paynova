
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models import PlatformLedgerEntry


def record_platform_revenue(
    db: Session,
    reference_id: str,
    amount_paise: int,
    description: str,
    source: str = "sandbox"
):
    """
    Record platform revenue exactly once.
    Sandbox use only for now.
    """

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
        return existing

    entry = PlatformLedgerEntry(
        reference_id=reference_id,
        entry_type="platform_revenue",
        amount_paise=amount_paise,
        currency="INR",
        description=description,
        source="sandbox"
    )

    db.add(entry)

    try:
        db.commit()
        db.refresh(entry)
        return entry

    except IntegrityError:
        db.rollback()

        return (
            db.query(PlatformLedgerEntry)
            .filter(
                PlatformLedgerEntry.reference_id == reference_id
            )
            .first()
        )

