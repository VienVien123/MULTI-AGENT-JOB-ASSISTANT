from __future__ import annotations

from backend.services.chat.schemas import Conversation, IntentResult
from backend.services.llm_extractor import call_llm_json

INTENT_PROMPT = """\
You are an intent classifier for a recruitment chatbot.

Classify the user message into exactly one of these intents:
- "analyze_cv_jd": User asks to analyze, evaluate, compare, estimate pass chance, or get feedback on one candidate/CV/profile vs a JD (e.g., "khả năng tôi đậu JD này là bao nhiêu", "compare a candidate's fit with this JD", "CV của tôi có phù hợp không", "cải thiện CV", "tôi thiếu kỹ năng gì").
- "match_candidates": HR asks to find, list, search, rank, or shortlist multiple matching candidates for a JD.
- "general_chat": Anything else — greetings, asking if the CV was received (e.g. "bạn nhận được cv chưa"), general questions, unrelated topics.

Return ONLY a valid JSON object:
{{"intent": "analyze_cv_jd" | "match_candidates" | "general_chat", "confidence": 0.0-1.0}}

USER_MESSAGE:
{message}
"""

class IntentAgent:
    def classify(self, message: str, conversation: Conversation) -> IntentResult:
        heuristic_intent = self._heuristic_intent(message)
        if heuristic_intent:
            intent, confidence = heuristic_intent, 0.9
        else:
            intent, confidence = self._classify_with_llm(message)

        if intent == "analyze_cv_jd":
            return self._with_context(
                conversation=conversation,
                intent="analyze_cv_jd",
                confidence=confidence,
                required_context=["jd_id", "cv_id"],
            )

        if intent == "match_candidates" and conversation.role == "hr":
            return self._with_context(
                conversation=conversation,
                intent="match_candidates",
                confidence=confidence,
                required_context=["jd_id"],
            )

        return IntentResult(
            intent="general_chat",
            confidence=confidence,
            required_context=[],
            missing_context=[],
        )

    def _classify_with_llm(self, message: str) -> tuple[str, float]:
        """Dùng Groq để classify intent. Fallback về general_chat nếu LLM lỗi."""
        try:
            prompt = INTENT_PROMPT.format(message=message[:1000])
            # Task: intent -> model from LLM_MODEL_INTENT
            result = call_llm_json(prompt, task="intent")
            if result and isinstance(result, dict):
                intent = result.get("intent", "general_chat")
                confidence = float(result.get("confidence", 0.7))
                if intent in {"analyze_cv_jd", "match_candidates", "general_chat"}:
                    return intent, confidence
        except Exception as e:
            print(f"[IntentAgent] LLM classification failed: {e}")
        return "general_chat", 0.5

    @staticmethod
    def _heuristic_intent(message: str) -> str | None:
        text = message.lower()
        analyze_terms = (
            "fit", "compare", "evaluate", "assess", "feedback", "chance", "probability", "pass",
            "phù hợp", "so sánh", "đánh giá", "phân tích", "thiếu kỹ năng", "cải thiện cv",
            "khả năng", "bao nhiêu", "đậu", "qua vòng", "trúng tuyển", "cơ hội",
        )
        candidate_terms = ("candidate", "cv", "resume", "profile", "jd", "job", "ứng viên", "hồ sơ")
        match_terms = ("find", "list", "rank", "shortlist", "search", "matching candidates", "tìm", "xếp hạng", "danh sách")


        explicit_analysis_terms = (
            "compare", "evaluate", "assess", "feedback", "chance", "probability", "pass",
            "so sánh", "đánh giá", "phân tích", "khả năng", "bao nhiêu", "đậu", "qua vòng", "trúng tuyển", "cơ hội",
        )

        if any(term in text for term in match_terms) and any(term in text for term in ("candidates", "ứng viên", "cv")) and not any(term in text for term in explicit_analysis_terms):
            return "match_candidates"

        if any(term in text for term in analyze_terms) and any(term in text for term in candidate_terms):
            return "analyze_cv_jd"


        return None

    def _with_context(self, *, conversation: Conversation, intent: str, confidence: float, required_context: list[str]) -> IntentResult:
        missing_context = []

        if "jd_id" in required_context and not conversation.active_jd_id:
            missing_context.append("jd_id")

        if "cv_id" in required_context and not conversation.active_cv_id:
            missing_context.append("cv_id")

        return IntentResult(
            intent=intent,
            confidence=confidence,
            required_context=required_context,
            missing_context=missing_context,
        )
