from __future__ import annotations

from backend.agents.workflow import Workflow
from backend.services.chat.memory_service import MemoryService
from backend.services.chat.schemas import ChatMessageRequest, ChatResponse, Conversation

class ChatService:
    def __init__(self, *, qdrant_service, embedding_service, memory_service: MemoryService, sparse_embedding_service=None):
        self.qdrant = qdrant_service
        self.embedding_service = embedding_service
        self.sparse_embedding_service = sparse_embedding_service
        self.memory = memory_service
        self.workflow = Workflow(
            qdrant_service=qdrant_service,
            embedding_service=embedding_service,
            sparse_embedding_service=sparse_embedding_service,
            memory_service=memory_service,
        )

    def handle_message(self, conversation: Conversation, body: ChatMessageRequest) -> ChatResponse:
        return self.workflow.invoke(conversation=conversation, body=body)
