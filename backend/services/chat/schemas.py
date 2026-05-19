from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

UserRole = Literal["candidate", "hr"]
MessageRole = Literal["user", "assistant", "system"]

class CreateConversationRequest(BaseModel):
    user_id: str | None = None
    role: UserRole = "candidate"
    jd_id: str | None = None
    cv_id: str | None = None

class ChatMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    jd_id: str | None = None
    cv_id: str | None = None

class IntentResult(BaseModel):
    intent: str
    confidence: float = 0.0
    required_context: list[str] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: MessageRole
    content: str
    intent: str | None = None
    metadata: dict = Field(default_factory=dict)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class Conversation(BaseModel):
    conversation_id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str | None = None
    role: UserRole = "candidate"
    active_jd_id: str | None = None
    active_cv_id: str | None = None
    last_intent: str | None = None
    messages: list[ChatMessage] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ChatResponse(BaseModel):
    success: bool
    conversation_id: str
    intent: str
    reply: str
    data: dict = Field(default_factory=dict)
    missing_context: list[str] = Field(default_factory=list)