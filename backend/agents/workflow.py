from __future__ import annotations

from typing import Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.agents.intent_agent import IntentAgent
from backend.agents.matching_agent import MatchingAgent
from backend.agents.analysis_agent import AnalysisAgent
from backend.services.chat.memory_service import MemoryService
from backend.services.chat.schemas import ChatMessageRequest, ChatResponse, Conversation, IntentResult
from backend.services.llm_extractor import general_chat_with_llm


class WorkflowState(TypedDict):
    conversation: Conversation
    body: ChatMessageRequest
    intent: NotRequired[IntentResult]
    response: NotRequired[ChatResponse]


class Workflow:
    """LangGraph workflow that orchestrates chat intents across recruitment agents."""

    def __init__(self, *, qdrant_service, embedding_service, memory_service: MemoryService, sparse_embedding_service=None):
        self.qdrant = qdrant_service
        self.embedding_service = embedding_service
        self.sparse_embedding_service = sparse_embedding_service
        self.memory = memory_service
        self.intent_agent = IntentAgent()
        self.graph = self._build_graph()

    def invoke(self, *, conversation: Conversation, body: ChatMessageRequest) -> ChatResponse:
        state = self.graph.invoke({"conversation": conversation, "body": body})
        response = state.get("response")
        if response:
            return response

        return self._reply(
            conversation=conversation,
            intent="general_chat",
            reply="Tôi chưa xử lý được yêu cầu này. Bạn thử nói rõ hơn một chút nhé.",
            success=False,
        )

    def _build_graph(self):
        graph = StateGraph(WorkflowState)
        graph.add_node("prepare_context", self._prepare_context)
        graph.add_node("classify_intent", self._classify_intent)
        graph.add_node("validate_context", self._validate_context)
        graph.add_node("analyze_cv_jd", self._analyze_cv_jd)
        graph.add_node("match_candidates", self._match_candidates)
        graph.add_node("general_chat", self._general_chat)

        graph.add_edge(START, "prepare_context")
        graph.add_edge("prepare_context", "classify_intent")
        graph.add_edge("classify_intent", "validate_context")
        graph.add_conditional_edges(
            "validate_context",
            self._route_after_validation,
            {
                "analyze_cv_jd": "analyze_cv_jd",
                "match_candidates": "match_candidates",
                "general_chat": "general_chat",
                "end": END,
            },
        )
        graph.add_edge("analyze_cv_jd", END)
        graph.add_edge("match_candidates", END)
        graph.add_edge("general_chat", END)
        return graph.compile()

    def _prepare_context(self, state: WorkflowState) -> dict:
        conversation = state["conversation"]
        body = state["body"]

        self.memory.update_context(
            conversation,
            jd_id=body.jd_id,
            cv_id=body.cv_id,
        )
        self.memory.append_message(
            conversation,
            role="user",
            content=body.message,
            metadata={
                "jd_id": body.jd_id,
                "cv_id": body.cv_id,
            },
        )
        return {"conversation": conversation}

    def _classify_intent(self, state: WorkflowState) -> dict:
        conversation = state["conversation"]
        body = state["body"]
        intent = self.intent_agent.classify(body.message, conversation)
        self.memory.update_context(conversation, intent=intent.intent)
        return {"intent": intent, "conversation": conversation}

    def _validate_context(self, state: WorkflowState) -> dict:
        intent = state["intent"]
        if not intent.missing_context:
            return {}

        conversation = state["conversation"]
        missing_context = list(intent.missing_context)

        if intent.intent == "analyze_cv_jd" and "cv_id" in missing_context and conversation.active_jd_id:
            candidates = self._get_cv_options(conversation.active_jd_id)
            if len(candidates) == 1:
                self.memory.update_context(conversation, cv_id=candidates[0]["cv_id"])
                missing_context.remove("cv_id")
                intent.missing_context = missing_context
                if not missing_context:
                    return {}
            elif len(candidates) > 1:
                options = "\n".join(
                    f"- {idx}. {item['name']} (CV ID: {item['cv_id']})"
                    for idx, item in enumerate(candidates[:10], start=1)
                )
                response = self._reply(
                    conversation=conversation,
                    intent=intent.intent,
                    reply=(
                        f"Mình thấy {len(candidates)} CV đang gắn với JD này. "
                        "Bạn muốn mình so sánh CV nào?\n\n"
                        f"{options}"
                    ),
                    success=False,
                    missing_context=["cv_id"],
                )
                return {"response": response}

        labels = {"jd_id": "chọn một vị trí việc làm", "cv_id": "chọn hoặc upload CV"}
        actions = " và ".join(labels.get(k, k) for k in missing_context)
        response = self._reply(
            conversation=conversation,
            intent=intent.intent,
            reply=f"Bạn cần {actions} trước để tôi có thể phân tích nhé.",
            success=False,
            missing_context=missing_context,
        )
        return {"response": response}
    def _get_cv_options(self, jd_id: str) -> list[dict]:
        options: dict[str, dict] = {}
        try:
            points, _ = self.qdrant.client.scroll(
                collection_name=self.qdrant.collection_name,
                scroll_filter=self._build_filter({"type": "cv", "jd_id": jd_id}),
                limit=100,
                with_payload=True,
                with_vectors=False,
            )
            for point in points:
                payload = point.payload or {}
                cv_id = payload.get("cv_id")
                if not cv_id or cv_id in options:
                    continue
                options[cv_id] = {
                    "cv_id": cv_id,
                    "name": payload.get("candidate_name") or "Ứng viên",
                }
        except Exception as e:
            print("[Workflow] CV options lookup error:", repr(e), "jd_id=", jd_id)
        return list(options.values())
    @staticmethod
    def _route_after_validation(state: WorkflowState) -> Literal["analyze_cv_jd", "match_candidates", "general_chat", "end"]:
        if state.get("response"):
            return "end"

        intent = state.get("intent")
        if not intent:
            return "general_chat"

        if intent.intent in {"analyze_cv_jd", "match_candidates"}:
            return intent.intent
        return "general_chat"

    def _analyze_cv_jd(self, state: WorkflowState) -> dict:
        conversation = state["conversation"]
        agent = AnalysisAgent(qdrant_service=self.qdrant)
        analysis = agent.analyze_candidate(
            jd_id=conversation.active_jd_id,
            cv_id=conversation.active_cv_id
        )

        reply = "\n".join([
            analysis.fit_summary,
                "",
                "Điểm mạnh:",
                *[f"- {item}" for item in analysis.strengths[:5]],
                "",
                "Điểm cần cải thiện:",
                *[f"- {item}" for item in analysis.improvement_actions[:5]],
                "",
                f"Kết luận: {analysis.recommendation}",
            ])

        return {
            "response": self._reply(
                conversation=conversation,
                intent="analyze_cv_jd",
                reply=reply,
                data={"analysis": analysis.model_dump()}
            )
        }

    def _match_candidates(self, state: WorkflowState) -> dict:
        conversation = state["conversation"]
        if conversation.role != "hr":
            return {
                "response": self._reply(
                    conversation=conversation,
                    intent="match_candidates",
                    reply="Chức năng xem danh sách ứng viên matching cao chỉ dành cho HR.",
                    success=False,
                )
            }

        agent = MatchingAgent(
            qdrant_service=self.qdrant,
            embedding_service=self.embedding_service,
            sparse_embedding_service=self.sparse_embedding_service,
        )
        result = agent.match_jd(jd_id=conversation.active_jd_id)
        return {
            "response": self._reply(
                conversation=conversation,
                intent="match_candidates",
                reply=f"Tìm thấy {result.total} ứng viên matching với JD này.",
                data={"match": result.model_dump()},
            )
        }

    def _general_chat(self, state: WorkflowState) -> dict:
        conversation = state["conversation"]
        body = state["body"]
        conversation_context = self.memory.build_context(conversation)

        jd_context = ""
        if conversation.active_jd_id:
            jd_context = self._get_text({"type": "jd", "jd_id": conversation.active_jd_id})

        cv_context = ""
        if conversation.role == "hr" and conversation.active_jd_id:
            cv_context = self._get_text({
                "type": "cv",
                "jd_id": conversation.active_jd_id,
            })
        elif conversation.active_cv_id and conversation.active_jd_id:
            cv_context = self._get_text({
                "type": "cv",
                "jd_id": conversation.active_jd_id,
                "cv_id": conversation.active_cv_id,
            })

        reply = general_chat_with_llm(
            message=body.message,
            conversation_context=conversation_context,
            jd_context=jd_context,
            cv_context=cv_context,
        )
        return {
            "response": self._reply(
                conversation=conversation,
                intent="general_chat",
                reply=reply,
            )
        }

    def _get_text(self, filters: dict) -> str:
        parts = []
        try:
            points, _ = self.qdrant.client.scroll(
                collection_name=self.qdrant.collection_name,
                scroll_filter=self._build_filter(filters),
                limit=50,
                with_payload=True,
                with_vectors=False,
            )
            for point in points:
                payload = point.payload or {}
                text = payload.get("text") or payload.get("embedding_text") or payload.get("raw_text") or ""
                if not text.strip():
                    continue

                cv_id = payload.get("cv_id")
                candidate_name = payload.get("candidate_name") or "Ứng viên"
                if cv_id and "cv_id" not in filters:
                    parts.append(f"--- [CV ID: {cv_id}] [Họ tên: {candidate_name}] ---\n{text.strip()}")
                else:
                    parts.append(text.strip())
        except Exception as e:
            print("[Workflow] Qdrant context lookup error:", repr(e), "filters=", filters)
            return ""
        return "\n\n".join(parts)[:16000]

    @staticmethod
    def _build_filter(filters: dict):
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        return Filter(must=[
            FieldCondition(key=key, match=MatchValue(value=value))
            for key, value in filters.items()
        ])

    def _reply(self, *, conversation: Conversation, intent: str, reply: str, data: dict | None = None, success: bool = True, missing_context: list[str] | None = None) -> ChatResponse:
        self.memory.append_message(
            conversation,
            role="assistant",
            content=reply,
            intent=intent,
            metadata=data or {},
        )

        return ChatResponse(
            success=success,
            conversation_id=conversation.conversation_id,
            intent=intent,
            reply=reply,
            data=data or {},
            missing_context=missing_context or [],
        )


