
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool


DATABASE_URL = os.getenv("DATABASE_URL")
IS_VERCEL = os.getenv("VERCEL") == "1"
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()

if not DATABASE_URL:
    if IS_VERCEL or ENVIRONMENT == "production":
        raise RuntimeError(
            "DATABASE_URL is required in production"
        )

    DATABASE_URL = "sqlite:///./paynova_dev.db"


# Normalize PostgreSQL URLs for psycopg 3.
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


engine_options = {
    "pool_pre_ping": True
}

if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {
        "check_same_thread": False
    }

elif IS_VERCEL:
    # Serverless deployment: no persistent connection pool.
    engine_options["poolclass"] = NullPool

else:
    # Standard connection pooling outside Vercel.
    engine_options.update({
        "pool_size": 5,
        "max_overflow": 5,
        "pool_recycle": 300,
        "pool_timeout": 30
    })


engine = create_engine(
    DATABASE_URL,
    **engine_options
)


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False
)


Base = declarative_base()


def get_db():
    db = SessionLocal()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
      
