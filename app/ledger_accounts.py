
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models import LedgerAccount, Merchant


# ==================================
# PLATFORM ACCOUNT DEFINITIONS
# ==================================

PLATFORM_ACCOUNTS = {
    "provider_clearing": {
        "account_code": "PN_PROVIDER_CLEARING",
        "account_name": "Payment Provider Clearing",
        "account_type": "asset",
    },
    "paynova_revenue": {
        "account_code": "PN_PAYNOVA_REVENUE",
        "account_name": "PayNova Revenue",
        "account_type": "revenue",
    },
}


# ==================================
# VALIDATION
# ==================================

def validate_currency(currency):
    if (
        not isinstance(currency, str)
        or len(currency) != 3
        or not currency.isalpha()
    ):
        raise ValueError("Invalid three-letter currency")

    return currency.upper()


# ==================================
# ACCOUNT CREATION
# ==================================

def get_or_create_account(
    db: Session,
    account_code: str,
    account_name: str,
    account_type: str,
    owner_type: str,
    owner_id: str = None,
    currency: str = "INR",
):
    currency = validate_currency(currency)

    account = (
        db.query(LedgerAccount)
        .filter(LedgerAccount.account_code == account_code)
        .with_for_update()
        .first()
    )

    if account:
        expected = (
            account.account_name == account_name
            and account.account_type == account_type
            and account.owner_type == owner_type
            and account.owner_id == owner_id
            and account.currency == currency
        )

        if not expected or account.status != "active":
            raise ValueError(
                "Existing ledger account configuration conflict"
            )

        return account

    try:
        with db.begin_nested():
            account = LedgerAccount(
                account_code=account_code,
                account_name=account_name,
                account_type=account_type,
                owner_type=owner_type,
                owner_id=owner_id,
                currency=currency,
                status="active",
            )

            db.add(account)
            db.flush()

        return account

    except IntegrityError:
        account = (
            db.query(LedgerAccount)
            .filter(LedgerAccount.account_code == account_code)
            .first()
        )

        if (
            account
            and account.status == "active"
            and account.account_name == account_name
            and account.account_type == account_type
            and account.owner_type == owner_type
            and account.owner_id == owner_id
            and account.currency == currency
        ):
            return account

        raise ValueError("Ledger account creation conflict")


# ==================================
# PLATFORM ACCOUNT SETUP
# ==================================

def ensure_platform_ledger_accounts(
    db: Session,
    currency: str = "INR",
):
    currency = validate_currency(currency)

    accounts = {}

    for key, config in PLATFORM_ACCOUNTS.items():
        accounts[key] = get_or_create_account(
            db=db,
            account_code=config["account_code"],
            account_name=config["account_name"],
            account_type=config["account_type"],
            owner_type="platform",
            owner_id=None,
            currency=currency,
        )

    return accounts


# ==================================
# MERCHANT PAYABLE ACCOUNT
# ==================================

def ensure_merchant_payable_account(
    db: Session,
    merchant_id: str,
):
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )

    if not merchant:
        raise ValueError("Merchant account does not exist")

    currency = validate_currency(merchant.account_currency)

    account_code = f"MERCHANT_PAYABLE_{merchant.id}"

    return get_or_create_account(
        db=db,
        account_code=account_code,
        account_name=f"{merchant.business_name} Merchant Payable",
        account_type="liability",
        owner_type="merchant",
        owner_id=merchant.id,
        currency=currency,
    )


# ==================================
# COMPLETE MERCHANT SETUP
# ==================================

def setup_merchant_ledger_accounts(
    db: Session,
    merchant_id: str,
):
    merchant = (
        db.query(Merchant)
        .filter(Merchant.id == merchant_id)
        .first()
    )

    if not merchant:
        raise ValueError("Merchant account does not exist")

    currency = validate_currency(merchant.account_currency)

    if currency != "INR":
        raise ValueError("Only INR is currently supported")

    platform_accounts = ensure_platform_ledger_accounts(
        db,
        currency=currency,
    )

    merchant_payable = ensure_merchant_payable_account(
        db,
        merchant_id=merchant.id,
    )

    return {
        "platform_accounts": platform_accounts,
        "merchant_payable": merchant_payable,
    }
  
