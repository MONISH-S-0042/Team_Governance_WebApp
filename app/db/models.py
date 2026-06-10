from sqlalchemy import (Boolean,Column,Integer,String,DateTime, ForeignKey, Text)
from datetime import datetime
from app.db.database import (Base)
from sqlalchemy.orm import relationship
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

    devops_auth_type = Column(
        String,
        nullable=True
    )

    token = Column(
        Text,
        nullable=True
    )
    
    team_id =Column(
        Integer,
        ForeignKey("team.id"),
        nullable= True
    )
    team = relationship(
        "Team",
        backref="users"
    )

class Team(Base):
    __tablename__ = (
        "team"
    )
    
    id = Column(
        Integer,
        primary_key=True    
    )
    
    org = Column(
        String,
        nullable=True
    )

    project = Column(
        String,
        nullable=True
    )

    team_name = Column(
        String,
        nullable=True
    )
    
    query_id = Column(
        String,
        nullable=True
    )
    team_code = Column(
        String,
        unique=True,
        nullable=False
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
    work_item_type = Column(
        String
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
    
class Sprint(Base):

    __tablename__ = "sprints"

    id = Column(
        Integer,
        primary_key=True
    )

    team_id = Column(
        Integer,
        ForeignKey("team.id"),
        nullable=False
    )

    sprint_parent = Column(
        String,
        nullable=False
    )

    sprint_name = Column(
        String,
        nullable=False
    )

    sprint_path = Column(
        String,
        nullable=False
    )

    start_date = Column(
        DateTime,
        nullable=True
    )

    end_date = Column(
        DateTime,
        nullable=True
    )

    is_active = Column(
        Boolean,
        default=False
    )
    
class WorkItem(Base):

    __tablename__ = (
        "work_items"
    )

    id = Column(
        Integer,
        primary_key=True
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    work_item_id = Column(
        Integer,
        nullable=False,
        index=True
    )

    work_item_type = Column(
        String,
        nullable=True
    )

    title = Column(
        String,
        nullable=False
    )

    assigned_to = Column(
        String,
        nullable=True
    )

    state = Column(
        String,
        nullable=True
    )

    work_item_url = Column(
        Text,
        nullable=True
    )

    comment_count = Column(
        Integer,
        default=0
    )

    last_commented_at = Column(
        DateTime,
        nullable=True
    )

    last_comment_author = Column(
        String,
        nullable=True
    )

    last_comment_msg = Column(
        Text,
        nullable=True
    )
    comments = relationship(
        "WorkItemComment",
        cascade=
            "all, delete-orphan",
        back_populates=
            "work_item"
    )
    iteration_path = Column(
        String,
        nullable=True
    )
    
class WorkItemComment(Base):

    __tablename__ = (
        "work_item_comments"
    )

    id = Column(
        Integer,
        primary_key=True
    )

    work_item_ref_id = Column(
        Integer,
        ForeignKey(
            "work_items.id"
        ),
        nullable=False
    )

    comment_id = Column(
        Integer,
        nullable=False,
        index=True
    )

    comment_date = Column(
        DateTime,
        nullable=True
    )

    commented_author = Column(
        String,
        nullable=True
    )

    comment_msg = Column(
        Text,
        nullable=True
    )
    work_item = relationship(
        "WorkItem",
        back_populates=
            "comments"
    )