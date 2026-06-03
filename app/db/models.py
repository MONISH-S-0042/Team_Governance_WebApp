from sqlalchemy import (Boolean,Column,Integer,String,DateTime, ForeignKey, Text)
from datetime import datetime
from app.db.database import (Base)
class UserWorkspace(Base):
    __tablename__ = "user_workspace"

    id = Column(
        Integer,
        primary_key=True
    )

    email = Column(
        String,
        nullable=False
    )

    org = Column(
        String,
        nullable=False
    )

    project = Column(
        String,
        nullable=False
    )

    team = Column(
        String,
        nullable=False
    )

    auth_type = Column(
        String,
        default="PAT"
    )

    token = Column(
        Text,
        nullable=True
    )

    access_token = Column(
        Text,
        nullable=True
    )

    refresh_token = Column(
        Text,
        nullable=True
    )

    expires_at = Column(
        DateTime,
        nullable=True
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )