# Phase 2 - Agent Layer

Phase 2 bổ sung lớp agent để xử lý logic nghiệp vụ sau khi JD và CV đã được parse, embedding và lưu vào Qdrant.

## Mục tiêu

- Tách logic ranking/phân tích ra khỏi route.
- Dùng dữ liệu JD/CV đã lưu trong Qdrant làm nguồn chính.
- Trả response có schema ổn định cho frontend.
- Hỗ trợ hai luồng chính:
  - HR xem danh sách CV phù hợp với một JD.
  - Ứng viên upload CV và nhận phân tích CV theo JD.

## MatchingAgent

File chính:

```text
backend/agents/matching_agent.py
```

Schema liên quan:

```text
backend/agents/schemas.py
```

Route sử dụng:

```text
POST /jd/{jd_id}/match
```

Vai trò:

- Nhận `jd_id`.
- Lấy các chunk JD từ Qdrant.
- Ghép nội dung JD thành query text.
- Tạo dense embedding và sparse embedding cho query.
- Search các CV chunk thuộc cùng `jd_id`.
- Group kết quả theo `cv_id`.
- Trả danh sách ứng viên đã được rank theo score.

Input:

```json
{
  "limit": 10,
  "min_score": 0.0
}
```

Output chính:

```json
{
  "success": true,
  "jd_id": "uuid",
  "jd_title": "Backend Developer",
  "search_mode": "hybrid",
  "total": 3,
  "results": [
    {
      "cv_id": "uuid",
      "score": 0.82,
      "best_field": "skills",
      "text_preview": "...",
      "matched_chunks": []
    }
  ]
}
```

Luồng xử lý:

```text
jd_id
  -> get JD chunks
  -> build query text
  -> embed query
  -> search CV chunks by jd_id
  -> group by cv_id
  -> return ranked candidates
```

Ghi chú:

- Agent này phù hợp cho HR lọc/ranking CV đã ứng tuyển vào một JD.
- `search_limit = max(limit * 20, 100)` giúp giảm rủi ro một CV có nhiều chunk chiếm hết kết quả search.
- `total` là tổng số candidate sau khi group, còn `results` bị giới hạn bởi `limit`.

## AnalysisAgent

File chính:

```text
backend/agents/analysis_agent.py
```

Schema liên quan:

```text
backend/agents/schemas.py
```

Route sử dụng:

```text
POST /cv/evaluate?jd_id={jd_id}
POST /jd/{jd_id}/analysis/{cv_id}
```

Vai trò:

- Nhận `jd_id` và `cv_id`.
- Lấy toàn bộ JD chunks theo `jd_id`.
- Lấy toàn bộ CV chunks theo `jd_id` và `cv_id`.
- Ghép JD/CV thành text context.
- Gửi sang LLM để phân tích độ phù hợp.
- Chuẩn hóa output theo `CandidateAnalysis`.

Output chính:

```json
{
  "jd_id": "uuid",
  "cv_id": "uuid",
  "fit_summary": "...",
  "strengths": [],
  "weaknesses": [],
  "missing_skills": [],
  "risks": [],
  "improvement_actions": [],
  "cv_keywords_to_highlight": [],
  "recommendation": "possible_match"
}
```

Luồng xử lý:

```text
jd_id + cv_id
  -> get JD text from Qdrant
  -> get CV text from Qdrant
  -> validate both exist
  -> analyze CV vs JD with LLM
  -> fallback if LLM fails
  -> return normalized analysis
```

Ghi chú:

- Agent này phù hợp cho ứng viên upload CV và hỏi CV đó có phù hợp JD không.
- `_get_combined_text` dùng scroll pagination để không bị thiếu chunk khi dữ liệu nhiều.
- Nếu LLM lỗi hoặc trả response không hợp lệ, agent trả fallback analysis thay vì làm hỏng toàn bộ flow.

## Route Mapping

```text
HR tạo JD
  -> POST /jd/upload

Ứng viên xem danh sách JD
  -> GET /jd/list

Ứng viên xem chi tiết JD
  -> GET /jd/{jd_id}

Ứng viên upload và phân tích CV theo JD
  -> POST /cv/evaluate?jd_id={jd_id}
  -> AnalysisAgent

HR ranking CV theo JD
  -> POST /jd/{jd_id}/match
  -> MatchingAgent

HR xem phân tích một CV cụ thể trong JD
  -> POST /jd/{jd_id}/analysis/{cv_id}
  -> AnalysisAgent
```

## Checklist

- `MatchingAgent` không parse file trực tiếp.
- `MatchingAgent` chỉ làm ranking CV đã lưu trong Qdrant.
- `AnalysisAgent` không upload file trực tiếp.
- `AnalysisAgent` chỉ phân tích dựa trên `jd_id` và `cv_id`.
- Route chịu trách nhiệm nhận request/response.
- Service chịu trách nhiệm parse, embedding và lưu dữ liệu.
- Agent chịu trách nhiệm reasoning, matching và analysis.

