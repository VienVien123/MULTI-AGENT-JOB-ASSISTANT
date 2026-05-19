from __future__ import annotations

from uuid import uuid4
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Form
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from qdrant_client.models import FieldCondition, Filter, MatchValue
from backend.database.db import get_db
from backend.database.models import Application
from backend.services.jd.jd_service import (
    JDResult,
    build_jd_embedding_documents,
    build_jd_embedding_text,
    process_jd_text,
    normalize_jd_text,
    _normalize_job_type,
    _normalize_seniority,
    _normalize_currency,
    _dedupe,
)

from backend.agents.matching_agent import MatchingAgent
from backend.agents.analysis_agent import AnalysisAgent
from backend.services.auth_service import AuthUser, require_hr
import os

router = APIRouter(prefix='/jd', tags=['JD'])


# ── Schemas ───────────────────────────────────────────────────────────────────

class JDUploadRequest(BaseModel):
    text: str = Field(min_length=20)
    source: str = "manual"
    hr_id: Optional[str] = None
    status: str = Field(default="published", pattern="^(draft|published|closed)$")


class JDCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    company_name: Optional[str] = Field(default=None, max_length=200)
    department: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    job_type: str = Field(default="full-time")
    seniority: Optional[str] = Field(default=None)
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    salary_currency: str = Field(default="VND")
    salary_negotiable: bool = False
    description: Optional[str] = Field(default=None, max_length=10000)
    requirements: Optional[str] = Field(default=None, max_length=10000)
    benefits: Optional[str] = Field(default=None, max_length=5000)
    working_time: Optional[str] = Field(default=None, max_length=200)
    deadline: Optional[str] = Field(default=None, max_length=50)
    headcount: Optional[int] = Field(default=None, ge=1)
    status: str = Field(default="published", pattern="^(draft|published|closed)$")


class JDMatchRequest(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)
    min_score: float = Field(default=0.0, ge=0.0)

class JDUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    company_name: Optional[str] = Field(default=None, max_length=200)
    department: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    job_type: Optional[str] = Field(default=None)
    seniority: Optional[str] = Field(default=None)
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    salary_currency: Optional[str] = None
    salary_negotiable: Optional[bool] = None
    description: Optional[str] = Field(default=None, max_length=10000)
    requirements: Optional[str] = Field(default=None, max_length=10000)
    benefits: Optional[str] = Field(default=None, max_length=5000)
    working_time: Optional[str] = Field(default=None, max_length=200)
    deadline: Optional[str] = Field(default=None, max_length=50)
    headcount: Optional[int] = Field(default=None, ge=1)
    status: Optional[str] = Field(default=None, pattern="^(draft|published|closed)$")

def _build_filter(filters: dict) -> Filter:
    return Filter(
        must=[
            FieldCondition(key=key, match=MatchValue(value=value))
            for key, value in filters.items()
        ]
    )


def _jd_payload(jd: JDResult, jd_id: str, source: str, embedding_text: str,
                hr_id: Optional[str], status: str, extra: Optional[dict] = None) -> dict:
    base = {
        "type": "jd",
        "jd_id": jd_id,
        "hr_id": hr_id,
        "status": status,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "title": jd.title,
        "department": jd.department,
        "location": jd.location,
        "job_type": jd.job_type,
        "seniority": jd.seniority,
        "required_skills": jd.required_skills,
        "preferred_skills": jd.preferred_skills,
        "salary_min": jd.salary_min,
        "salary_max": jd.salary_max,
        "salary_currency": jd.salary_currency,
        "source": source,
        "extraction_method": jd.extraction_method,
        "embedding_text": embedding_text[:4000],
        "raw_text": jd.raw_text[:4000],
        # Lưu riêng từng section để form sửa JD có thể tái dùng
        "description": "\n".join(jd.responsibilities) if jd.responsibilities else "",
        "requirements": "\n".join(jd.requirements) if jd.requirements else "",
        "benefits": "\n".join(jd.benefits) if jd.benefits else "",
    }
    if extra:
        base.update(extra)
    return base


def _format_jd_point(point) -> dict:
    p = point.payload or {}
    return {
        "point_id": str(point.id),
        "jd_id": p.get("jd_id"),
        "hr_id": p.get("hr_id"),
        "status": p.get("status"),
        "created_at": p.get("created_at"),
        "title": p.get("title"),
        "company_name": p.get("company_name"),
        "department": p.get("department"),
        "location": p.get("location"),
        "job_type": p.get("job_type"),
        "seniority": p.get("seniority"),
        "required_skills": p.get("required_skills") or [],
        "preferred_skills": p.get("preferred_skills") or [],
        "salary_min": p.get("salary_min"),
        "salary_max": p.get("salary_max"),
        "salary_currency": p.get("salary_currency"),
        "salary_negotiable": p.get("salary_negotiable", False),
        "working_time": p.get("working_time"),
        "deadline": p.get("deadline"),
        "headcount": p.get("headcount"),
        "source": p.get("source"),
        "extraction_method": p.get("extraction_method"),
        # Trả về riêng từng section để form sửa JD có thể tái dùng
        "description": p.get("description", ""),
        "requirements": p.get("requirements", ""),
        "benefits": p.get("benefits", ""),
    }


def _get_jd_payload_or_404(request: Request, jd_id: str) -> dict:
    qdrant = request.app.state.qdrant_service
    try:
        points, _ = qdrant.client.scroll(
            collection_name=qdrant.collection_name,
            scroll_filter=_build_filter({"type": "jd", "jd_id": jd_id}),
            limit=1,
            with_payload=True,
            with_vectors=False,
        )
    except Exception as e:
        print("[JD] Owner/detail lookup error:", repr(e))
        raise HTTPException(status_code=503, detail="Không lấy được dữ liệu JD.")

    if not points:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy JD id={jd_id}")

    return points[0].payload or {}


def _require_jd_owner(request: Request, jd_id: str, current_user: AuthUser) -> dict:
    payload = _get_jd_payload_or_404(request, jd_id)
    hr_id = payload.get("hr_id")
    if hr_id and hr_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền thao tác JD này.")
    return payload


async def _embed_and_upsert(request: Request, jd: JDResult, jd_id: str,
                             source: str, hr_id: Optional[str], status: str,
                             extra: Optional[dict] = None) -> list:
    documents = build_jd_embedding_documents(jd)
    texts = [d["text"] for d in documents]

    if not texts:
        raise HTTPException(status_code=422, detail="JD không có nội dung đủ để tạo embedding.")

    try:
        dense_vectors = request.app.state.embedding_service.embed_texts(texts)
        sparse_service = getattr(request.app.state, "sparse_embedding_service", None)
        sparse_vectors = sparse_service.embed_texts(texts) if sparse_service else None
    except Exception as e:
        print("[JD] Embedding error:", repr(e))
        raise HTTPException(status_code=503, detail="Không tạo được embedding cho JD.")

    embedding_text = build_jd_embedding_text(jd)
    payloads = [
        {
            **_jd_payload(jd, jd_id, source, embedding_text, hr_id, status, extra),
            "field": doc["field"],
            "field_index": idx,
            "text": doc["text"],
        }
        for idx, doc in enumerate(documents)
    ]

    try:
        point_ids = request.app.state.qdrant_service.upsert(
            vectors=dense_vectors,
            sparse_vectors=sparse_vectors,
            payloads=payloads,
        )
    except Exception as e:
        print("[JD] Qdrant upsert error:", repr(e))
        raise HTTPException(status_code=503, detail="Không lưu được JD vào Qdrant.")

    return point_ids

@router.post("/create")
async def create_jd(
    body: JDCreateRequest,
    request: Request,
    current_user: AuthUser = Depends(require_hr),
):
    """Tạo JD từ form có cấu trúc đầy đủ (title, skills, salary, mô tả...)."""
    jd_id = str(uuid4())

    # Build rich raw_text from structured fields for high-quality embeddings
    parts = []
    if body.title:         parts.append(f"Vị trí: {body.title}")
    if body.company_name:  parts.append(f"Công ty: {body.company_name}")
    if body.department:    parts.append(f"Phòng ban: {body.department}")
    if body.location:      parts.append(f"Địa điểm: {body.location}")
    if body.job_type:      parts.append(f"Hình thức: {body.job_type}")
    if body.seniority:     parts.append(f"Cấp độ: {body.seniority}")
    if body.headcount:     parts.append(f"Số lượng tuyển: {body.headcount}")
    if body.deadline:      parts.append(f"Hạn nộp: {body.deadline}")
    if body.working_time:  parts.append(f"Giờ làm việc: {body.working_time}")

    if body.salary_negotiable:
        parts.append("Mức lương: Thỏa thuận")
    elif body.salary_min or body.salary_max:
        cur = body.salary_currency or "VND"
        lo = f"{body.salary_min:,}" if body.salary_min else "..."
        hi = f"{body.salary_max:,}" if body.salary_max else "..."
        parts.append(f"Mức lương: {lo} - {hi} {cur}")

    if body.required_skills:
        parts.append("\nKỹ năng yêu cầu:\n" + ", ".join(body.required_skills))
    if body.preferred_skills:
        parts.append("\nKỹ năng ưu tiên:\n" + ", ".join(body.preferred_skills))
    if body.description:
        parts.append(f"\nMô tả công việc:\n{body.description}")
    if body.requirements:
        parts.append(f"\nYêu cầu ứng viên:\n{body.requirements}")
    if body.benefits:
        parts.append(f"\nQuyền lợi:\n{body.benefits}")

    raw_text = normalize_jd_text("\n".join(parts))

    jd = JDResult(
        raw_text=raw_text,
        title=body.title,
        department=body.department,
        location=body.location,
        job_type=_normalize_job_type(body.job_type),
        seniority=_normalize_seniority(body.seniority),
        required_skills=_dedupe(body.required_skills),
        preferred_skills=_dedupe(body.preferred_skills),
        responsibilities=[l.strip() for l in (body.description or "").splitlines() if l.strip()][:20],
        requirements=[l.strip() for l in (body.requirements or "").splitlines() if l.strip()][:20],
        benefits=[l.strip() for l in (body.benefits or "").splitlines() if l.strip()][:15],
        salary_min=body.salary_min,
        salary_max=body.salary_max,
        salary_currency=_normalize_currency(body.salary_currency),
        extraction_method="form",
    )

    extra = {
        "company_name": body.company_name,
        "salary_negotiable": body.salary_negotiable,
        "working_time": body.working_time,
        "deadline": body.deadline,
        "headcount": body.headcount,
    }

    point_ids = await _embed_and_upsert(
        request, jd, jd_id, "form", current_user.user_id, body.status, extra
    )

    return {
        "success": True,
        "message": "Đăng tin tuyển dụng thành công.",
        "data": {
            "jd_id": jd_id,
            "title": jd.title,
            "extraction_method": "form",
            "embedding_count": len(point_ids),
            "parsed": {
                "department": jd.department,
                "location": jd.location,
                "job_type": jd.job_type,
                "seniority": jd.seniority,
                "required_skills": jd.required_skills,
                "salary_min": jd.salary_min,
                "salary_max": jd.salary_max,
                "salary_currency": jd.salary_currency,
                "salary_negotiable": body.salary_negotiable,
                "headcount": body.headcount,
                "deadline": body.deadline,
            },
        },
    }


@router.post("/upload")
async def upload_jd(
    request: Request,
    text: str = Form(..., min_length=20),
    source: str = Form("manual"),
    hr_id: Optional[str] = Form(None),
    status: str = Form("published"),
    current_user: AuthUser = Depends(require_hr),
):
    """Tạo JD từ raw text (paste nội dung JD)."""
    jd_id = str(uuid4())
    body = JDUploadRequest(text=text, source=source, hr_id=hr_id or current_user.user_id, status=status)

    try:
        jd = process_jd_text(body.text)
    except HTTPException:
        raise
    except Exception as e:
        print("[JD] Parse error:", repr(e))
        raise HTTPException(status_code=500, detail="Lỗi khi phân tích JD.")

    point_ids = await _embed_and_upsert(
        request, jd, jd_id, body.source, body.hr_id or current_user.user_id, body.status
    )

    return {
        "success": True,
        "message": "Upload JD thành công.",
        "data": {
            "jd_id": jd_id,
            "title": jd.title,
            "extraction_method": jd.extraction_method,
            "embedding_count": len(point_ids),
            "parsed": {
                "department": jd.department,
                "location": jd.location,
                "job_type": jd.job_type,
                "seniority": jd.seniority,
                "required_skills": jd.required_skills,
                "salary_min": jd.salary_min,
                "salary_max": jd.salary_max,
                "salary_currency": jd.salary_currency,
            },
        },
    }


@router.get('/list')
async def list_jds(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    status: Optional[str] = Query(default=None),
):
    qdrant = request.app.state.qdrant_service
    jd_map: dict = {}
    next_offset = None
    filters = {"type": "jd"}
    if status:
        filters["status"] = status

    try:
        while len(jd_map) < limit:
            points, next_offset = qdrant.client.scroll(
                collection_name=qdrant.collection_name,
                scroll_filter=_build_filter(filters),
                limit=min(limit * 3, 300),
                offset=next_offset,
                with_payload=True,
                with_vectors=False,
            )
            if not points:
                break
            for point in points:
                jd_id = (point.payload or {}).get("jd_id")
                if not jd_id:
                    continue
                if jd_id not in jd_map:
                    jd_map[jd_id] = _format_jd_point(point)
                    jd_map[jd_id]["chunk_count"] = 0
                jd_map[jd_id]["chunk_count"] += 1
                if len(jd_map) >= limit:
                    break
            if next_offset is None:
                break
    except Exception as e:
        print("[JD] List error:", repr(e))
        raise HTTPException(status_code=503, detail="Không lấy được danh sách JD.")

    return {"success": True, "count": len(jd_map), "data": list(jd_map.values())}


@router.get("/{jd_id}")
async def get_jd_detail(jd_id: str, request: Request):
    qdrant = request.app.state.qdrant_service
    try:
        points, _ = qdrant.client.scroll(
            collection_name=qdrant.collection_name,
            scroll_filter=_build_filter({"type": "jd", "jd_id": jd_id}),
            limit=100, with_payload=True, with_vectors=False,
        )
    except Exception as e:
        print("[JD] Detail error:", repr(e))
        raise HTTPException(status_code=503, detail="Không lấy được chi tiết JD.")

    if not points:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy JD id={jd_id}")

    payload = points[0].payload or {}
    chunks = sorted([pt.payload or {} for pt in points], key=lambda x: x.get("field_index") or 0)

    return {
        "success": True,
        "data": {
            **_format_jd_point(points[0]),
            "raw_text": payload.get("raw_text"),
            "embedding_text": payload.get("embedding_text"),
            "chunks": [{"field": c.get("field"), "field_index": c.get("field_index"), "text": c.get("text")} for c in chunks],
        },
    }


@router.delete('/{jd_id}')
async def delete_jd(
    jd_id: str,
    request: Request,
    current_user: AuthUser = Depends(require_hr),
    db: Session = Depends(get_db),
):
    _require_jd_owner(request, jd_id, current_user)

    apps = db.query(Application).filter(Application.jd_id == jd_id).all()
    cv_ids = [app.cv_id for app in apps if app.cv_id]

    try:
        request.app.state.qdrant_service.delete_by_filter({"jd_id": jd_id})
    except Exception as e:
        print("[JD] Delete error:", repr(e))
        raise HTTPException(status_code=503, detail="Không xóa được JD.")

    db.query(Application).filter(Application.jd_id == jd_id).delete(synchronize_session=False)
    db.commit()

    for cv_id in cv_ids:
        pdf_path = os.path.join("uploads", f"{cv_id}.pdf")
        if os.path.exists(pdf_path):
            try:
                os.remove(pdf_path)
            except OSError as e:
                print("[JD] Delete CV file error:", repr(e))

    return {"success": True, "message": f"Đã xóa JD {jd_id}."}


@router.post("/{jd_id}/match")
async def match_jd(
    jd_id: str, body: JDMatchRequest, request: Request,
    current_user: AuthUser = Depends(require_hr),
    db: Session = Depends(get_db),
):
    _require_jd_owner(request, jd_id, current_user)

    agent = MatchingAgent(
        qdrant_service=request.app.state.qdrant_service,
        embedding_service=request.app.state.embedding_service,
        sparse_embedding_service=getattr(request.app.state, "sparse_embedding_service", None),
    )
    result = agent.match_jd(jd_id=jd_id, limit=body.limit, min_score=body.min_score)
    score_map = {
        item.cv_id: item.score
        for item in result.results
        if item.cv_id
    }
    apps = db.query(Application).filter(Application.jd_id == jd_id).all()
    application_count = 0
    for app in apps:
        app.match_score = score_map.get(app.cv_id, 0.0)
        application_count += 1
    db.commit()

    return {"success": True, **result.model_dump(), "application_count": application_count}

@router.put("/{jd_id}")
async def update_jd(
    jd_id: str,
    body: JDUpdateRequest,
    request: Request,
    current_user: AuthUser = Depends(require_hr),
):
    """Cập nhật JD: xóa toàn bộ chunk cũ, tạo lại embedding mới từ dữ liệu merge."""
    qdrant = request.app.state.qdrant_service
    _require_jd_owner(request, jd_id, current_user)

    # 1. Lấy dữ liệu hiện tại
    try:
        points, _ = qdrant.client.scroll(
            collection_name=qdrant.collection_name,
            scroll_filter=_build_filter({"type": "jd", "jd_id": jd_id}),
            limit=100, with_payload=True, with_vectors=False,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail="Không lấy được JD.")

    if not points:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy JD id={jd_id}")

    old = points[0].payload or {}

    # 2. Merge dữ liệu cũ với mới (chỉ ghi đè field được gửi lên)
    def pick(new_val, old_key):
        return new_val if new_val is not None else old.get(old_key)

    merged_title       = pick(body.title, "title") or "Unknown Position"
    merged_company     = pick(body.company_name, "company_name")
    merged_dept        = pick(body.department, "department")
    merged_loc         = pick(body.location, "location")
    merged_job_type    = _normalize_job_type(pick(body.job_type, "job_type") or "full-time")
    merged_seniority   = _normalize_seniority(pick(body.seniority, "seniority"))
    merged_req_skills  = _dedupe(body.required_skills if body.required_skills is not None else old.get("required_skills", []))
    merged_pref_skills = _dedupe(body.preferred_skills if body.preferred_skills is not None else old.get("preferred_skills", []))
    merged_sal_min     = body.salary_min     if body.salary_min     is not None else old.get("salary_min")
    merged_sal_max     = body.salary_max     if body.salary_max     is not None else old.get("salary_max")
    merged_sal_cur     = _normalize_currency(pick(body.salary_currency, "salary_currency"))
    merged_sal_neg     = body.salary_negotiable if body.salary_negotiable is not None else old.get("salary_negotiable", False)
    merged_working     = pick(body.working_time, "working_time")
    merged_deadline    = pick(body.deadline, "deadline")
    merged_headcount   = body.headcount if body.headcount is not None else old.get("headcount")
    merged_status      = pick(body.status, "status") or "published"

    # Lấy text sections từ payload cũ nếu không gửi lên
    old_raw = old.get("raw_text", "")
    merged_desc  = body.description  if body.description  is not None else old.get("description", "")
    merged_reqs  = body.requirements if body.requirements is not None else old.get("requirements", "")
    merged_bens  = body.benefits     if body.benefits     is not None else old.get("benefits", "")

    # 3. Tạo lại raw_text
    parts = []
    if merged_title:      parts.append(f"Vị trí: {merged_title}")
    if merged_company:    parts.append(f"Công ty: {merged_company}")
    if merged_dept:       parts.append(f"Phòng ban: {merged_dept}")
    if merged_loc:        parts.append(f"Địa điểm: {merged_loc}")
    if merged_job_type:   parts.append(f"Hình thức: {merged_job_type}")
    if merged_seniority:  parts.append(f"Cấp độ: {merged_seniority}")
    if merged_headcount:  parts.append(f"Số lượng tuyển: {merged_headcount}")
    if merged_deadline:   parts.append(f"Hạn nộp: {merged_deadline}")
    if merged_working:    parts.append(f"Giờ làm việc: {merged_working}")
    if merged_sal_neg:
        parts.append("Mức lương: Thỏa thuận")
    elif merged_sal_min or merged_sal_max:
        cur = merged_sal_cur or "VND"
        lo = f"{merged_sal_min:,}" if merged_sal_min else "..."
        hi = f"{merged_sal_max:,}" if merged_sal_max else "..."
        parts.append(f"Mức lương: {lo} - {hi} {cur}")
    if merged_req_skills:  parts.append("\nKỹ năng yêu cầu:\n" + ", ".join(merged_req_skills))
    if merged_pref_skills: parts.append("\nKỹ năng ưu tiên:\n" + ", ".join(merged_pref_skills))
    if merged_desc:  parts.append(f"\nMô tả công việc:\n{merged_desc}")
    if merged_reqs:  parts.append(f"\nYêu cầu ứng viên:\n{merged_reqs}")
    if merged_bens:  parts.append(f"\nQuyền lợi:\n{merged_bens}")
    # Nếu không có section text mới, giữ nguyên raw_text cũ để không mất thông tin
    if not any([merged_desc, merged_reqs, merged_bens]) and old_raw:
        parts.append(old_raw)

    raw_text = normalize_jd_text("\n".join(parts))

    jd = JDResult(
        raw_text=raw_text,
        title=merged_title,
        department=merged_dept,
        location=merged_loc,
        job_type=merged_job_type,
        seniority=merged_seniority,
        required_skills=merged_req_skills,
        preferred_skills=merged_pref_skills,
        responsibilities=[l.strip() for l in merged_desc.splitlines() if l.strip()][:20],
        requirements=[l.strip() for l in merged_reqs.splitlines() if l.strip()][:20],
        benefits=[l.strip() for l in merged_bens.splitlines() if l.strip()][:15],
        salary_min=merged_sal_min,
        salary_max=merged_sal_max,
        salary_currency=merged_sal_cur,
        extraction_method="form_update",
    )

    extra = {
        "company_name": merged_company,
        "salary_negotiable": merged_sal_neg,
        "working_time": merged_working,
        "deadline": merged_deadline,
        "headcount": merged_headcount,
    }

    # 4. Xóa JD chunks cũ, giữ nguyên CV/application đã nộp cho JD này.
    try:
        qdrant.delete_by_filter({"type": "jd", "jd_id": jd_id})
    except Exception as e:
        raise HTTPException(status_code=503, detail="Không xóa được chunk cũ.")

    # 5. Tạo lại embedding và upsert
    point_ids = await _embed_and_upsert(
        request, jd, jd_id, old.get("source", "form"), old.get("hr_id"), merged_status, extra
    )

    return {
        "success": True,
        "message": "Cập nhật JD thành công.",
        "data": {
            "jd_id": jd_id,
            "title": jd.title,
            "embedding_count": len(point_ids),
            "parsed": {
                "location": jd.location,
                "job_type": jd.job_type,
                "seniority": jd.seniority,
                "required_skills": jd.required_skills,
                "salary_min": jd.salary_min,
                "salary_max": jd.salary_max,
            },
        },
    }

@router.post("/{jd_id}/analysis/{cv_id}")
async def analyze_candidate(
    jd_id: str, cv_id: str, request: Request,
    current_user: AuthUser = Depends(require_hr),
):
    _require_jd_owner(request, jd_id, current_user)
    agent = AnalysisAgent(qdrant_service=request.app.state.qdrant_service)
    result = agent.analyze_candidate(jd_id=jd_id, cv_id=cv_id)
    return {"success": True, **result.model_dump()}
