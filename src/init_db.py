#!/usr/bin/env python3
"""
Скрипт для инициализации базы данных
"""

import os
import sys

# Добавляем src в путь
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

from src.config import settings, setup_logging
from src.database.connection import create_tables
import logging

# Setup logging
setup_logging(settings)
logger = logging.getLogger(__name__)


def init_database():
    """Инициализировать базу данных"""
    try:
        logger.info("Creating database tables...")
        create_tables()
        logger.info("Database initialized successfully!")
    except Exception as e:
        logger.error(f"Error initializing database: {e}")
        sys.exit(1)


if __name__ == "__main__":
    init_database()
