from sqlalchemy import (Boolean,Column,Integer,String,DateTime, ForeignKey, Text)
from datetime import datetime
from app.db.database import (Base)
class User(Base):

    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    email = Column(
        String,
        unique=True,
        nullable=False
    )

    password_hash = Column(
        String,
        nullable=True
    )

    microsoft_id = Column(
        String,
        nullable=True
    )

    auth_provider = Column(
        String,
        default="EMAIL"
    )

    # DevOps config
    org = Column(
        String,
        nullable=True
    )

    project = Column(
        String,
        nullable=True
    )

    team = Column(
        String,
        nullable=True
    )

    devops_auth_type = Column(
        String,
        nullable=True
    )

    token = Column(
        Text,
        nullable=True
    )
    
class Violation(Base):

    __tablename__ = (
        "violations"
    )

    id = Column(
        Integer,
        primary_key=True
    )

    user_id = Column(
        Integer,
        ForeignKey(
            "users.id"
        ),
        nullable=False
    )

    work_item_id = Column(
        Integer
    )

    title = Column(
        String
    )

    assigned_to = Column(
        String
    )

    state = Column(
        String
    )

    work_item_url = Column(
        Text
    )

    violation_text = Column(
        Text
    )
    current_sprint = Column(
        String
    )

    expected_sprint = Column(
        String
    )