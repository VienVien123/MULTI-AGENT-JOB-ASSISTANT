from fastapi import HTTPException
from qdrant_client.models import FieldCondition, Filter, MatchValue

from backend.agents.schemas import CandidateMatch, MatchedChunk, MatchResult

class MatchingAgent:
    def __init__(self, qdrant_service, embedding_service, sparse_embedding_service=None):
       self.qdrant = qdrant_service
       self.embedding_service = embedding_service
       self.sparse_embedding_service = sparse_embedding_service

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

    def match_jd(self, jd_id: str, limit: int = 10, min_score: float = 0.0) -> MatchResult:
        jd_points = self._get_jd_points(jd_id)
        jd_payload = jd_points[0].payload or {}

        query_text = self._build_query_text(jd_points, jd_payload)

        dense_query, sparse_query = self._build_query_vectors(query_text)

        raw_results, search_mode = self._search_cv_chunks(
            jd_id=jd_id,
            dense_query=dense_query,
            sparse_query=sparse_query,
            limit=limit
        )

        if min_score > 0:
            raw_results = [
                point for point in raw_results
                if float(getattr(point, "score", 0.0)) >= min_score
            ]
        
        candidates = self._group_candidates(raw_results)

        return MatchResult(
            jd_id=jd_id,
            jd_title=jd_payload.get("title"),
            search_mode=search_mode,
            total=len(candidates),
            results=candidates[:limit],
        )
    
    def _get_jd_points(self, jd_id: str):
        try:
            jd_points, _ = self.qdrant.client.scroll(
                collection_name=self.qdrant.collection_name,
                scroll_filter=self._build_filter({
                    "type": "jd",
                    "jd_id": jd_id,
                }),
                limit=20,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as e:
            print("[MatchingAgent] Find JD error:", repr(e))
            raise HTTPException(status_code=503, detail="Lỗi khi tìm JD.")
        
        if not jd_points:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy JD id={jd_id}")
        
        return jd_points
    
    def _build_query_text(self, jd_points, jd_payload: dict) -> str:
        query_text = "\n\n".join(
            (point.payload or {}).get("text") or ""
            for point in jd_points
        ).strip()

        if not query_text:
            query_text = jd_payload.get("embedding_text") or jd_payload.get("raw_text") or ""

        if not query_text.strip():
            raise HTTPException(status_code=422, detail="JD không có text để match.")

        return query_text
    
    def _build_query_vectors(self, query_text: str):
        try:
            dense_query = self.embedding_service.embed_text(query_text)
            sparse_query = (
                self.sparse_embedding_service.embed_text(query_text)
                if self.sparse_embedding_service
                else None
            )
        except Exception as e:
            print("[MatchingAgent] Query embedding error:", repr(e))
            raise HTTPException(status_code=503, detail="Không tạo được query embedding.")

        return dense_query, sparse_query
    
    def _search_cv_chunks(self, jd_id: str, dense_query, sparse_query, limit: int):
        cv_filter = {
            "type": "cv",
            "jd_id": jd_id,
        }

        search_limit = max(limit * 20, 100)

        try:
            if sparse_query:
                raw_results = self.qdrant.hybrid_search(
                    query_dense=dense_query,
                    query_sparse=sparse_query,
                    limit=search_limit,
                    filters=cv_filter,
                )
                search_mode = "hybrid"
            else:
                raw_results = self.qdrant.search(
                    query_vector=dense_query,
                    limit=search_limit,
                    filters=cv_filter,
                )
                search_mode = "dense"
        except Exception as e:
            print("[MatchingAgent] Search error:", repr(e))
            raise HTTPException(status_code=503, detail="Lỗi khi search CV.")

        return raw_results, search_mode
    
    def _group_candidates(self, raw_results) -> list[CandidateMatch]:
        candidate_map = {}

        for point in raw_results:
            payload = point.payload or {}
            score = round(float(point.score), 4)
            candidate_key = payload.get("cv_id") or str(point.id)

            if candidate_key not in candidate_map:
                candidate_map[candidate_key] = {
                    "score": score,
                    "cv_id": payload.get("cv_id"),
                    "best_field": payload.get("field"),
                    "text_preview": (payload.get("text") or "")[:200],
                    "matched_chunks": [],
                }

            candidate_map[candidate_key]["matched_chunks"].append(
                MatchedChunk(
                    point_id=str(point.id),
                    field=payload.get("field"),
                    score=score,
                    text_preview=(payload.get("text") or "")[:120],
                )
            )

            if score > candidate_map[candidate_key]["score"]:
                candidate_map[candidate_key]["score"] = score
                candidate_map[candidate_key]["best_field"] = payload.get("field")
                candidate_map[candidate_key]["text_preview"] = (payload.get("text") or "")[:200]

        candidates = [
            CandidateMatch(
                cv_id=item["cv_id"],
                score=item["score"],
                best_field=item["best_field"],
                text_preview=item["text_preview"],
                matched_chunks=sorted(
                    item["matched_chunks"],
                    key=lambda chunk: chunk.score,
                    reverse=True,
                )[:5],
            )
            for item in candidate_map.values()
        ]

        return sorted(
            candidates,
            key=lambda item: item.score,
            reverse=True,
        )



