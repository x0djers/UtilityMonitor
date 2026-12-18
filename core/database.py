import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from core.models import Base

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
  raise RuntimeError(
      "DATABASE_URL не задан. Скопируйте .env.example в .env и выполните: "
      "set -a; source .env; set +a"
  )

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    class_=Session,
)

_admin_engine = None


def get_session() -> Session:
  return SessionLocal()


def get_admin_engine():
  global _admin_engine
  if _admin_engine is None:
    admin_url = os.getenv("ADMIN_DATABASE_URL")
    if not admin_url:
      raise RuntimeError(
          "ADMIN_DATABASE_URL не задан. Он нужен для init_db.py и создания "
          "схемы. Укажите его в .env."
      )
    _admin_engine = create_engine(admin_url, pool_pre_ping=True)
  return _admin_engine


def get_admin_session() -> Session:
  return Session(get_admin_engine())


def init_db() -> None:
  admin_engine = get_admin_engine()
  with admin_engine.begin() as conn:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))

  Base.metadata.create_all(bind=admin_engine)

  with admin_engine.begin() as conn:
    conn.execute(
        text(
            "SELECT create_hypertable('measurements', 'time', if_not_exists =>"
            " TRUE);"
        )
    )
