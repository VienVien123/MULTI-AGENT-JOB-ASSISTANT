from fastapi import APIRouter, File, UploadFile, HTTPException, Request, Depends
from qdrant_client.models import FieldCondition, Filter, MatchValue
from sqlalchemy.orm import Session
from backend.database.db import get_db
from backend.database.models import Application, User
from backend.services.auth_service import require_hr, require_candidate, AuthUser
from uuid import uuid4 
import os
import shutil
from backend.services.cv.cv_service import process_cv_pdf, build_cv_embedding_documents
from backend.agents.analysis_agent import AnalysisAgent

router = APIRouter(prefix="/cv", tags=["CV"])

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

def _ensure_jd_exists(request: Request, jd_id: str) -> dict:
    qdrant = request.app.state.qdrant_service

    try:
        points, _ = qdrant.client.scroll(
            collection_name=qdrant.collection_name,
            scroll_filter=_build_filter({
                "type": "jd",
                "jd_id": jd_id
            }),
            limit=1,
            with_payload=True,
            with_vectors=False,
        )
    except Exception as e:
        print("Check JD error:", repr(e))
        raise HTTPException(status_code=503, detail='Không kiểm tra được JD.')
    
    if not points:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy JD id={jd_id}")
    
    return points[0].payload or {}

def _require_jd_owner(request: Request, jd_id: str, current_user: AuthUser) -> dict:
    payload = _ensure_jd_exists(request, jd_id)
    hr_id = payload.get("hr_id")
    if hr_id and hr_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền thao tác JD này.")
    return payload

def _build_jd_context(payload: dict) -> str:
    parts = [
        f"Title: {payload.get('title')}" if payload.get("title") else "",
        f"Seniority: {payload.get('seniority')}" if payload.get("seniority") else "",
        f"Required skills: {', '.join(payload.get('required_skills') or [])}" if payload.get("required_skills") else "",
        f"Preferred skills: {', '.join(payload.get('preferred_skills') or [])}" if payload.get("preferred_skills") else "",
        payload.get("embedding_text") or payload.get("raw_text") or payload.get("text") or "",
    ]

    return "\n".join(part for part in parts if part).strip()

async def _process_and_store_cv(request: Request, file: UploadFile, jd_id: str, *, require_embedding_text: bool) -> dict:
    if not jd_id:
        raise HTTPException(status_code=400, detail="Thiếu jd_id khi upload CV.")
    
    jd_payload = _ensure_jd_exists(request, jd_id)
    jd_context = _build_jd_context(jd_payload)

    cv_id = str(uuid4())
    result = await process_cv_pdf(file, jd_context=jd_context)

    documents = build_cv_embedding_documents(result)
    texts = [document['text'] for document in documents]

    if not texts:
        if require_embedding_text:
            raise HTTPException(status_code=422, detail="CV không có nội dung đủ rõ để tạo embedding và phân tích.")
        
        return {
            "jd_id": jd_id,
            "cv_id": cv_id,
            "page_count": result.page_count,
            "extraction_method": result.extraction_method,
            "embedding_count": 0,
            "point_ids": [],
            "has_sparse": False,
            "details": result.details,
        }

    try:
        dense_vectors = request.app.state.embedding_service.embed_texts(texts)

        sparse_service = getattr(request.app.state, "sparse_embedding_service", None)
        sparse_vectors = sparse_service.embed_texts(texts) if sparse_service else None
    except Exception as e:
        print("Embedding error:", repr(e))
        raise HTTPException(status_code=503, detail="Không tạo được embedding cho CV.")

    payloads = [
        {
            "type": "cv",
            "jd_id": jd_id,
            "cv_id": cv_id,
            "page_count": result.page_count,
            "extraction_method": result.extraction_method,
            "field": document['field'],
            "field_index": document.get('index'),
            "text": document['text'],
        }
        for document in documents
    ]

    try:
        point_ids = request.app.state.qdrant_service.upsert(
            vectors=dense_vectors,
            sparse_vectors=sparse_vectors,
            payloads=payloads
        )
    except Exception as e:
        print("Qdrant error:", repr(e))
        raise HTTPException(status_code=503, detail="Không lưu được CV vào Qdrant.")

    return {
        "jd_id": jd_id,
        "cv_id": cv_id,
        "page_count": result.page_count,
        "extraction_method": result.extraction_method,
        "embedding_count": len(point_ids),
        "point_ids": point_ids,
        "has_sparse": sparse_vectors is not None,
        "details": result.details,
    }

@router.post("/upload")
async def upload_cv(request: Request, file: UploadFile = File(...), jd_id: str | None = None):
    data = await _process_and_store_cv(
        request=request,
        file=file,
        jd_id=jd_id,
        require_embedding_text=False,
    )
    
    return {
        "success": True,
        "message": "Upload CV thành công.",
        "data": data,
    }
@router.post("/evaluate")
async def evaluate_cv(request: Request, file: UploadFile = File(...), jd_id: str | None = None):
    data = await _process_and_store_cv(
        request=request,
        file=file,
        jd_id=jd_id,
        require_embedding_text=True,
    )

    analysis_agent = AnalysisAgent(qdrant_service=request.app.state.qdrant_service)
    analysis = analysis_agent.analyze_candidate(
        jd_id=data['jd_id'],
        cv_id=data['cv_id'],
    )

    data['analysis'] = analysis.model_dump()

    return {
        "success": True,
        "message": "Đánh giá CV thành công.",
        "data": data,
    }

@router.post("/apply")
async def apply_cv(
    request: Request,
    file: UploadFile = File(...),
    jd_id: str = None,
    current_user: AuthUser = Depends(require_candidate),
    db: Session = Depends(get_db)
):
    if not jd_id:
        raise HTTPException(status_code=400, detail="Thiếu jd_id khi apply.")

    existing = (
        db.query(Application)
        .filter(Application.jd_id == jd_id, Application.user_id == current_user.user_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Bạn đã ứng tuyển vị trí này.")
    
    # Process and store in Qdrant
    data = await _process_and_store_cv(
        request=request,
        file=file,
        jd_id=jd_id,
        require_embedding_text=False,
    )
    
    # Optional: we can compute matching score right away using AnalysisAgent or MatchingAgent, 
    # but the prompt says "Khi hr bấm matching thì sắp xếp các ứng viên có điểm tương đồng..." 
    # so we might do it later or pre-compute it. We'll leave match_score as null for now, 
    # or just let the matching endpoint use Qdrant to rank.
    
    application_id = str(uuid4())
    app = Application(
        id=application_id,
        jd_id=jd_id,
        user_id=current_user.user_id,
        cv_id=data["cv_id"],
    )
    db.add(app)
    db.commit()
    
    # Save the file to uploads directory so HR can view it
    await file.seek(0)
    os.makedirs("uploads", exist_ok=True)
    with open(f"uploads/{data['cv_id']}.pdf", "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    return {
        "success": True,
        "message": "Ứng tuyển thành công.",
        "data": {"application_id": application_id, "cv_id": data["cv_id"]}
    }

@router.get("/jd/{jd_id}/applications")
async def get_applications(
    jd_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(require_hr)
):
    _require_jd_owner(request, jd_id, current_user)
    apps = db.query(Application, User).join(User, Application.user_id == User.user_id).filter(Application.jd_id == jd_id).all()
    results = []
    for app, user in apps:
        results.append({
            "application_id": app.id,
            "cv_id": app.cv_id,
            "email": user.email,
            "full_name": user.full_name,
            "match_score": app.match_score,
            "created_at": app.created_at.isoformat() if app.created_at else None
        })
    return {"success": True, "data": results}

@router.delete("/application/{application_id}")
async def delete_application(
    application_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AuthUser = Depends(require_hr)
):
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn ứng tuyển.")

    _require_jd_owner(request, app.jd_id, current_user)
    
    cv_id = app.cv_id
    
    # 1. Delete from DB
    db.delete(app)
    db.commit()
    
    # 2. Delete from Qdrant
    try:
        request.app.state.qdrant_service.delete_by_filter({"cv_id": cv_id})
    except Exception as e:
        print("[Delete Application] Qdrant delete error:", e)
        
    # 3. Delete PDF from disk
    pdf_path = f"uploads/{cv_id}.pdf"
    if os.path.exists(pdf_path):
        try:
            os.remove(pdf_path)
        except Exception as e:
            print("[Delete Application] File delete error:", e)
            
    return {"success": True, "message": "Đã xóa đơn ứng tuyển."}
