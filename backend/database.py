from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.config import settings

if settings.SERVERLESS:
    # One short-lived connection per request; prepared statements off so PgBouncer/Supavisor
    # transaction pooling (Supabase port 6543) works.
    engine = create_engine(settings.DATABASE_URL, poolclass=NullPool, future=True,
                           connect_args={"prepare_threshold": None})
else:
    engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True,
                           pool_size=settings.DB_POOL_SIZE, max_overflow=settings.DB_MAX_OVERFLOW, pool_recycle=1800)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
