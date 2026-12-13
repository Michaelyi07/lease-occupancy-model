"""Database wiring. The connection string comes exclusively from the
environment (programme convention: 配置与密钥只从环境变量读取):

    DATABASE_URL, e.g. postgresql+psycopg://postgres@127.0.0.1:5434/lease_test
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
