from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, JSON, Float
from sqlalchemy.dialects.postgresql import UUID
from backend.database.db import Base

def _now():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"

    user_id   = Column(String, primary_key=True)
    email     = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    full_name = Column(String(100), nullable=True)
    role      = Column(String(20), nullable=False, default="candidate")
    created_at = Column(DateTime(timezone=True), default=_now)


class Session(Base):
    __tablename__ = "sessions"

    token      = Column(String, primary_key=True)
    user_id    = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)


class Conversation(Base):
    __tablename__ = "conversations"

    conversation_id = Column(String, primary_key=True)
    user_id         = Column(String, nullable=True)
    role            = Column(String(20), default="candidate")
    active_jd_id    = Column(String, nullable=True)
    active_cv_id    = Column(String, nullable=True)
    last_intent     = Column(String, nullable=True)
    created_at      = Column(DateTime(timezone=True), default=_now)
    updated_at      = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class Message(Base):
    __tablename__ = "messages"

    id              = Column(String, primary_key=True)
    conversation_id = Column(String, ForeignKey("conversations.conversation_id", ondelete="CASCADE"), nullable=False, index=True)
    role            = Column(String(20), nullable=False)
    content         = Column(Text, nullable=False)
    intent          = Column(String, nullable=True)
    metadata_       = Column("metadata", JSON, default=dict)
    created_at      = Column(DateTime(timezone=True), default=_now)

class Application(Base):
    __tablename__ = "applications"

    id = Column(String, primary_key=True)
    jd_id = Column(String, nullable=False, index=True)
    user_id = Column(String, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    cv_id = Column(String, nullable=False)
    match_score = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
