
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool


# ==================================
# ENVIRONMENT CONFIGURATION
# ==================================

DATABASE_URL = os.getenv("DATABASE_URL")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()

IS_VERCEL = os.getenv("VERCEL") == "1"
IS_PRODUCTION = ENVIRONMENT == "production" or IS_VERCEL

if not DATABASE_URL:
    if IS_PRODUCTION:
        raise RuntimeError(
            "DATABASE_URL is required in production."
        )

    DATABASE_URL = "sqlite:///./paynova_dev.db"


# ==================================
# DATABASE URL NORMALIZATION
# ==================================

# Support PostgreSQL URLs from common providers.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+psycopg://",
        1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1
    )


# ==================================
# ENGINE CONFIGURATION
# ==================================

connect_args = {}

engine_options = {
    "pool_pre_ping": True,
}

if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    engine_options["connect_args"] = connect_args

    if IS_PRODUCTION:
        raise RuntimeError(
            "SQLite is not supported for PayNova production."
        )

else:
    engine_options.update({
        "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "5")),
        "pool_recycle": 300,
        "pool_timeout": 30,
    })

    if IS_VERCEL:
        # Serverless deployments should avoid retaining
        # database connections between function instances.
        engine_options["poolclass"] = NullPool


engine = create_engine(
    DATABASE_URL,
    **engine_options
)


# ==================================
# SESSION CONFIGURATION
# ==================================

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False
)


# ==================================
# SQLALCHEMY BASE
# ==================================

Base = declarative_base()


# ==================================
# DATABASE DEPENDENCY
# ==================================

def get_db():
    db = SessionLocal()

    try:
        yield db

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

