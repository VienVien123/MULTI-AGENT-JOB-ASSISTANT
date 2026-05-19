from fastapi import APIRouter, Request, Depends, HTTPException

from sqlalchemy.orm import Session
from backend.database.db import get_db

from backend.services.chat.chat_service import ChatService
from backend.services.chat.memory_service import MemoryService
from backend.services.chat.schemas import CreateConversationRequest, ChatMessageRequest
from backend.services.auth_service import AuthUser, get_current_user

router = APIRouter(prefix="/chat", tags=["Chat"])

def _memory(db: Session) -> MemoryService:
    return MemoryService(db=db)

def _require_conversation_owner(conversation, current_user: AuthUser):
    if conversation.user_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="You do not own this conversation.")

@router.post("/conversations")
async def create_conversation(body: CreateConversationRequest, current_user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):
    body.user_id = current_user.user_id
    body.role = current_user.role

    conversation = _memory(db).create_conversation(body)
    return {"success": True, "data": conversation.model_dump()}

@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, current_user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = _memory(db).get_conversation(conversation_id)
    _require_conversation_owner(conversation, current_user)
    return {"success": True, "data": conversation.model_dump()}

@router.post("/conversations/{conversation_id}/messages")
async def send_message(conversation_id: str, request: Request, body: ChatMessageRequest, current_user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):
    memory = _memory(db)
    conversation = memory.get_conversation(conversation_id)
    _require_conversation_owner(conversation, current_user)

    svc = ChatService(
        qdrant_service=request.app.state.qdrant_service,
        embedding_service=request.app.state.embedding_service,
        sparse_embedding_service=getattr(request.app.state, "sparse_embedding_service", None),
        memory_service=memory,
    )

    response = svc.handle_message(conversation=conversation, body=body)
    return response.model_dump()

@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, current_user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)):
    memory = _memory(db)
    conversation = memory.get_conversation(conversation_id)
    _require_conversation_owner(conversation, current_user)
    memory.delete_conversation(conversation_id)
    
    return {"success": True, "message": f"Deleted conversation {conversation_id}."}
