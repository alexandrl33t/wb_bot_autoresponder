from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
import logging
import os

logger = logging.getLogger(__name__)

database_url = os.environ["DATABASE_URL"]

# Создаем движок базы данных
engine = create_engine(
    database_url,
    poolclass=StaticPool,
    connect_args={"check_same_thread": False} if "sqlite" in database_url else {},
    echo=False,  # Установите True для отладки SQL запросов
)

# Создаем фабрику сессий
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Session:
    """Получить сессию базы данных"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session() -> Session:
    """Получить сессию базы данных для прямого использования"""
    return SessionLocal()
