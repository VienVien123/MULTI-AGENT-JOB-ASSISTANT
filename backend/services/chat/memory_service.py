from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.database.models import Conversation, Message
from backend.services.chat.schemas import (
    ChatMessage, Conversation as ConvSchema,
    CreateConversationRequest,
)


class MemoryService:
    def __init__(self, db: Session):
        self.db = db

    def _to_schema(self, conv: Conversation) -> ConvSchema:
        msgs = (
            self.db.query(Message)
            .filter(Message.conversation_id == conv.conversation_id)
            .order_by(Message.created_at)
            .all()
        )
        return ConvSchema(
            conversation_id=conv.conversation_id,
            user_id=conv.user_id,
            role=conv.role,
            active_jd_id=conv.active_jd_id,
            active_cv_id=conv.active_cv_id,
            last_intent=conv.last_intent,
            messages=[
                ChatMessage(
                    role=m.role,
                    content=m.content,
                    intent=m.intent,
                    metadata=m.metadata_ or {},
                    created_at=m.created_at.isoformat() if m.created_at else "",
                )
                for m in msgs
            ],
            created_at=conv.created_at.isoformat() if conv.created_at else "",
            updated_at=conv.updated_at.isoformat() if conv.updated_at else "",
        )

    def create_conversation(self, body: CreateConversationRequest) -> ConvSchema:
        conv = Conversation(
            conversation_id=str(uuid4()),
            user_id=body.user_id,
            role=body.role,
            active_jd_id=body.jd_id,
            active_cv_id=body.cv_id,
        )
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return self._to_schema(conv)

    def get_conversation(self, conversation_id: str) -> ConvSchema:
        conv = self.db.query(Conversation).filter(
            Conversation.conversation_id == conversation_id
        ).first()
        if not conv:
            raise HTTPException(status_code=404, detail=f"Conversation id={conversation_id} not found.")
        return self._to_schema(conv)

    def delete_conversation(self, conversation_id: str) -> None:
        conv = self.db.query(Conversation).filter(
            Conversation.conversation_id == conversation_id
        ).first()
        if not conv:
            raise HTTPException(status_code=404, detail=f"Conversation id={conversation_id} not found.")
        self.db.delete(conv)
        self.db.commit()

    def update_context(self, conversation: ConvSchema, *, jd_id=None, cv_id=None, intent=None) -> ConvSchema:
        conv = self.db.query(Conversation).filter(
            Conversation.conversation_id == conversation.conversation_id
        ).first()
        if conv:
            if jd_id: conv.active_jd_id = jd_id
            if cv_id: conv.active_cv_id = cv_id
            if intent: conv.last_intent = intent
            conv.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(conv)
        # Cập nhật schema object đang dùng
        if jd_id: conversation.active_jd_id = jd_id
        if cv_id: conversation.active_cv_id = cv_id
        if intent: conversation.last_intent = intent
        return conversation

    def append_message(self, conversation: ConvSchema, *, role, content, intent=None, metadata=None) -> ConvSchema:
        msg = Message(
            id=str(uuid4()),
            conversation_id=conversation.conversation_id,
            role=role,
            content=content,
            intent=intent,
            metadata_=metadata or {},
        )
        self.db.add(msg)
        self.db.commit()
        conversation.messages.append(
            ChatMessage(role=role, content=content, intent=intent, metadata=metadata or {})
        )
        return conversation

    def build_context(self, conversation: ConvSchema, limit: int = 8) -> str:
        messages = conversation.messages[-limit:]
        return "\n".join(
            f"{m.role}: {m.content}"
            for m in messages if m.content.strip()
        )
