# Phase 3 - Chat Layer

Phase 3 hiện đã được triển khai một phần trong project. Chat layer không còn là bản thiết kế thuần túy: backend đã có route `/chat`, service điều phối, memory lưu trong database, `IntentAgent`, và LangGraph workflow để định tuyến yêu cầu của người dùng.

Tài liệu này mô tả trạng thái hiện tại của codebase và các phần còn cần hoàn thiện để chat layer ổn định hơn.

## Mục Tiêu Hiện Tại

- Cho phép ứng viên và HR tạo phiên chat theo ngữ cảnh JD/CV.
- Lưu lịch sử hội thoại vào database thay vì in-memory.
- Dùng agent để phân loại intent trước khi trả lời.
- Dùng LangGraph workflow để điều phối flow chat.
- Tận dụng Qdrant context của JD/CV khi trả lời câu hỏi.
- Hỗ trợ HR hỏi danh sách ứng viên matching cho một JD.
- Hỗ trợ ứng viên hoặc HR hỏi phân tích CV/JD theo ngữ cảnh hiện tại.

## File Đang Có

```text
backend/routes/chat_route.py
backend/services/chat/chat_service.py
backend/services/chat/memory_service.py
backend/services/chat/schemas.py
backend/agents/workflow.py
backend/agents/intent_agent.py
backend/agents/matching_agent.py
backend/agents/analysis_agent.py
backend/database/models.py
frontend/src/main.jsx
```

Ghi chú: project hiện không có `backend/services/chat/intent_classifier.py`. Intent classification đang nằm trong `backend/agents/intent_agent.py`.

## Conversation API

Router hiện tại:

```text
POST   /chat/conversations
GET    /chat/conversations/{conversation_id}
POST   /chat/conversations/{conversation_id}/messages
DELETE /chat/conversations/{conversation_id}
```

Tạo conversation:

```json
POST /chat/conversations

{
  "user_id": "optional-user-id",
  "role": "candidate",
  "jd_id": "optional-jd-id",
  "cv_id": "optional-cv-id"
}
```

Response hiện tại:

```json
{
  "success": true,
  "data": {
    "conversation_id": "...",
    "user_id": "...",
    "role": "candidate",
    "active_jd_id": "...",
    "active_cv_id": "...",
    "last_intent": null,
    "messages": [],
    "created_at": "...",
    "updated_at": "..."
  }
}
```

Gửi message:

```json
POST /chat/conversations/{conversation_id}/messages

{
  "message": "CV của tôi có phù hợp với JD này không?",
  "jd_id": "optional-jd-id",
  "cv_id": "optional-cv-id"
}
```

Response message:

```json
{
  "success": true,
  "conversation_id": "...",
  "intent": "analyze_cv_jd",
  "reply": "...",
  "data": {},
  "missing_context": []
}
```

## Memory

Memory hiện được lưu bằng SQLAlchemy trong database, không phải in-memory dict.

Database models:

```text
backend/database/models.py
```

Bảng `conversations` lưu:

```text
conversation_id
user_id
role
active_jd_id
active_cv_id
last_intent
created_at
updated_at
```

Bảng `messages` lưu:

```text
id
conversation_id
role
content
intent
metadata
created_at
```

`MemoryService` đang chịu trách nhiệm:

- Tạo conversation.
- Lấy conversation kèm messages.
- Xóa conversation.
- Cập nhật context đang active: `jd_id`, `cv_id`, `last_intent`.
- Append user/assistant message.
- Build conversation context ngắn để gửi vào LLM.

## Schemas

Schemas đang nằm trong:

```text
backend/services/chat/schemas.py
```

Các schema chính:

```python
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

class ChatResponse(BaseModel):
    success: bool
    conversation_id: str
    intent: str
    reply: str
    data: dict = Field(default_factory=dict)
    missing_context: list[str] = Field(default_factory=list)
```

## Intent Agent

Intent classification hiện nằm ở:

```text
backend/agents/intent_agent.py
```

Intent đang hỗ trợ:

```text
analyze_cv_jd
match_candidates
general_chat
```

Cách hoạt động:

- Gọi Groq JSON thông qua `_call_groq_json`.
- Fallback về `general_chat` nếu LLM lỗi hoặc trả intent không hợp lệ.
- Với `analyze_cv_jd`, yêu cầu đủ `jd_id` và `cv_id`.
- Với `match_candidates`, chỉ giữ intent này nếu conversation role là `hr`; nếu không sẽ chuyển về `general_chat`.

Các intent trong bản kế hoạch cũ như `list_jds`, `view_jd_detail`, `upload_cv`, `explain_analysis`, `unknown` chưa được implement trong chat workflow hiện tại.

## Chat Workflow

Workflow hiện nằm ở:

```text
backend/agents/workflow.py
```

Project đang dùng LangGraph:

```text
START
  -> prepare_context
  -> classify_intent
  -> validate_context
  -> analyze_cv_jd | match_candidates | general_chat | END
```

Các bước chính:

```text
prepare_context
  -> cập nhật active_jd_id / active_cv_id từ request nếu có
  -> lưu user message vào DB

classify_intent
  -> gọi IntentAgent.classify()
  -> cập nhật last_intent

validate_context
  -> nếu thiếu jd_id/cv_id thì trả ChatResponse success=false

analyze_cv_jd
  -> lấy JD/CV text từ Qdrant bằng active_jd_id/active_cv_id
  -> gọi general_chat_with_groq với conversation_context, jd_context, cv_context
  -> lưu assistant reply

match_candidates
  -> kiểm tra role phải là hr
  -> gọi MatchingAgent.match_jd(active_jd_id)
  -> trả structured data trong data.match

general_chat
  -> lấy context hội thoại và JD/CV liên quan nếu có
  -> gọi general_chat_with_groq
  -> lưu assistant reply
```

## Kết Nối Agents

### MatchingAgent

Chat workflow đã gọi trực tiếp:

```text
MatchingAgent.match_jd(jd_id=conversation.active_jd_id)
```

Điều kiện:

```text
role = hr
active_jd_id != null
```

Response có structured data:

```json
{
  "data": {
    "match": {
      "jd_id": "...",
      "jd_title": "...",
      "search_mode": "hybrid",
      "total": 3,
      "results": []
    }
  }
}
```

### AnalysisAgent

`AnalysisAgent` đã tồn tại và đang được route JD dùng tại:

```text
POST /jd/{jd_id}/analysis/{cv_id}
```

Tuy nhiên chat workflow hiện chưa gọi `AnalysisAgent.analyze_candidate()` trực tiếp. Intent `analyze_cv_jd` trong chat hiện đang lấy JD/CV context từ Qdrant rồi gọi `general_chat_with_groq`.

Nếu muốn response chat có JSON phân tích ổn định giống endpoint `/jd/{jd_id}/analysis/{cv_id}`, bước tiếp theo nên đổi node `analyze_cv_jd` để gọi `AnalysisAgent`.

## Frontend Chat

Frontend chat nằm trong:

```text
frontend/src/main.jsx
```

Component chính:

```text
ChatBubble
```

Luồng frontend hiện tại:

- Khi gửi tin nhắn, gọi `ensureConversation()`.
- Nếu chưa có conversation thì gọi `POST /chat/conversations`.
- Gửi message qua `POST /chat/conversations/{conversation_id}/messages`.
- Truyền `jd_id` từ `selectedJob`.
- Truyền `cv_id` từ `lastCvId` nếu ứng viên vừa upload/evaluate hoặc HR vừa phân tích CV.
- Render markdown bằng `ReactMarkdown`.
- Hiển thị `intent` dưới bubble assistant.
- Có nút reset để xóa conversation hiện tại.

## Context Với Qdrant

Chat workflow lấy context bằng `qdrant.client.scroll()` với payload filters:

```json
{ "type": "jd", "jd_id": "..." }
```

```json
{ "type": "cv", "jd_id": "...", "cv_id": "..." }
```

Với HR, nếu hỏi trong một JD, workflow có thể lấy nhiều CV cùng `jd_id` để làm context. Với candidate, workflow chỉ lấy CV theo `active_cv_id`.

## Main Endpoints Liên Quan

Chat:

```text
POST   /chat/conversations
GET    /chat/conversations/{conversation_id}
POST   /chat/conversations/{conversation_id}/messages
DELETE /chat/conversations/{conversation_id}
```

JD:

```text
POST   /jd/create
POST   /jd/upload
GET    /jd/list
GET    /jd/{jd_id}
PUT    /jd/{jd_id}
DELETE /jd/{jd_id}
POST   /jd/{jd_id}/match
POST   /jd/{jd_id}/analysis/{cv_id}
```

CV:

```text
POST   /cv/upload
POST   /cv/evaluate
POST   /cv/apply
GET    /cv/jd/{jd_id}/applications
DELETE /cv/application/{application_id}
```

Auth:

```text
POST /auth/register
POST /auth/login
POST /auth/logout
GET  /auth/me
```

## Những Phần Đã Lệch So Với Plan Cũ

- Memory không còn là in-memory dict; hiện đã lưu database.
- Không có `intent_classifier.py`; intent được xử lý bằng `IntentAgent`.
- Intent set hiện nhỏ hơn plan cũ: chỉ có `analyze_cv_jd`, `match_candidates`, `general_chat`.
- Chat route không gọi Qdrant trực tiếp; route chỉ tạo `MemoryService` và `ChatService`.
- `ChatService` mỏng, chỉ delegate sang `Workflow`.
- `AnalysisAgent` chưa được tích hợp trực tiếp vào node chat `analyze_cv_jd`.
- Frontend chat đã được tích hợp trong `ChatBubble`.

## Việc Còn Nên Làm

1. Tích hợp `AnalysisAgent.analyze_candidate()` vào node `analyze_cv_jd` nếu cần structured analysis trong chat.
2. Thêm intent `list_jds` và `view_jd_detail` nếu muốn chat hỗ trợ duyệt job không cần thao tác UI.
3. Thêm auth vào chat route để conversation gắn chắc với user hiện tại thay vì chỉ nhận `user_id` từ body.
4. Đóng session database đúng vòng đời request, vì `MemoryService` hiện tạo session từ `request.app.state.db()` nhưng chưa thấy cleanup rõ ràng trong route.
5. Bổ sung test cho `MemoryService`, `IntentAgent`, và `Workflow`.
6. Chuẩn hóa tiếng Việt trong source code vì một số file hiện đang bị mojibake khi đọc bằng terminal.

## Checklist Kỹ Thuật

- Route chat chỉ nên parse request/response, không xử lý business logic trực tiếp.
- `MemoryService` phải cập nhật `active_jd_id` và `active_cv_id` khi request truyền context mới.
- `IntentAgent` phải trả `missing_context` rõ khi thiếu JD/CV.
- Candidate chỉ được phân tích CV của chính mình khi auth được siết lại.
- HR mới được dùng matching/ranking candidate.
- Response chat luôn có `reply` dạng text để UI hiển thị.
- Response có `data` dạng structured JSON khi handler tạo được dữ liệu phụ.
- Khi thêm intent mới, cập nhật đồng thời `IntentAgent`, `Workflow`, frontend display nếu cần, và tài liệu này.

## Commit Gợi Ý

```bash
git status
git add docs/phase-3-chat-layer.md
git commit -m "docs: update phase 3 chat layer"
```
