from app.config.settings import DATABASE_URL
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = DATABASE_URL
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={
        "check_same_thread": False,
        "timeout": 30
    },
    echo=False
)
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

