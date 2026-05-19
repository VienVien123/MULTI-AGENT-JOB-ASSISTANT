from fastapi import HTTPException
from qdrant_client.models import FieldCondition, Filter, MatchValue

from backend.agents.schemas import CandidateAnalysis
from backend.services.llm_extractor import analyze_cv_jd_with_llm

class AnalysisAgent:
    # Ý tưởng:
    # 1. Lấy toàn bộ JD chunks từ Qdrant theo jd_id.
    # 2. Lấy toàn bộ CV chunks từ Qdrant theo jd_id + cv_id.
    # 3. Ghép chunks thành JD_TEXT và CV_TEXT.
    # 4. Gửi sang Groq để phân tích fit/missing/risk.
    # 5. Trả về JSON có schema ổn định cho frontend.

    def __init__(self, qdrant_service):
        self.qdrant = qdrant_service

    def analyze_candidate(self, jd_id: str, cv_id: str) -> CandidateAnalysis:
        jd_text = self._get_combined_text({
            "type": "jd",
            "jd_id": jd_id,
        })

        cv_text = self._get_combined_text({
            "type":"cv",
            "jd_id": jd_id,
            "cv_id": cv_id,
        })

        if not jd_text.strip():
            raise HTTPException(status_code=404, detail=f"Không tìm thấy JD id={jd_id}")

        if not cv_text.strip():
            raise HTTPException(status_code=404, detail=f"Không tìm thấy CV id={cv_id} trong JD này.")
        
        analysis = analyze_cv_jd_with_llm(jd_text=jd_text, cv_text=cv_text)

        if not analysis:
            analysis = self._fallback_analysis()

        return CandidateAnalysis(
            jd_id=jd_id,
            cv_id=cv_id,
            fit_summary=str(analysis.get("fit_summary") or "").strip(),
            strengths=self._to_str_list(analysis.get("strengths")),
            weaknesses=self._to_str_list(analysis.get("weaknesses")),
            missing_skills=self._to_str_list(analysis.get("missing_skills")),
            risks=self._to_str_list(analysis.get("risks")),
            improvement_actions=self._to_str_list(analysis.get("improvement_actions")),
            cv_keywords_to_highlight=self._to_str_list(analysis.get("cv_keywords_to_highlight")),
            recommendation=self._normalize_recommendation(analysis.get("recommendation")),
        )
    
    def _get_combined_text(self, filters: dict) -> str:
        parts = []
        next_offset = None

        try:
            while True:
                points, next_offset = self.qdrant.client.scroll(
                    collection_name=self.qdrant.collection_name,
                    scroll_filter=self._build_filter(filters),
                    limit=100,
                    offset=next_offset,
                    with_payload=True,
                    with_vectors=False,
                )

                for point in points:
                    payload = point.payload or {}
                    field = payload.get("field")
                    text = payload.get("text") or payload.get("embedding_text") or ""

                    if text.strip():
                        parts.append(f"{field or 'content'}:\n{text}")

                if next_offset is None:
                    break
        except Exception as e:
            print("[AnalysisAgent] Qdrant scroll error:", repr(e))
            raise HTTPException(status_code=503, detail="Không lấy được dữ liệu phân tích.")
        
        return "\n\n".join(parts).strip()
    
    @staticmethod
    def _build_filter(filters: dict) -> Filter:
        return Filter(
            must=[
                FieldCondition(
                    key=key,
                    match=MatchValue(value=value),
                )
                for key, value in filters.items()
            ]
        )
    
    @staticmethod
    def _to_str_list(value) -> list[str]:
        if not isinstance(value, list):
            return []

        return [
            str(item).strip()
            for item in value
            if item is not None and str(item).strip()
        ]
    
    @staticmethod
    def _normalize_recommendation(value) -> str:
        value = str(value or "").strip().lower()

        if value in {"strong_match", "possible_match", "weak_match"}:
            return value

        return "possible_match"
    
    @staticmethod
    def _fallback_analysis() -> dict:
        return {
            "fit_summary": "Không tạo được phân tích chi tiết từ LLM.",
            "strengths": [],
            "weaknesses": [],
            "missing_skills": [],
            "risks": ["LLM analysis failed or returned invalid JSON."],
            "improvement_actions": ["Kiểm tra lại CV và JD, sau đó thử phân tích lại."],
            "cv_keywords_to_highlight": [],
            "recommendation": "possible_match",
        }
