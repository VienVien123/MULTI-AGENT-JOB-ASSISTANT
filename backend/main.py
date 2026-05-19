from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from backend.database.db import SessionLocal
from backend.database.init_db import init_db

from backend.routes.cv_route import router as cv_router
from backend.routes.jd_route import router as jd_router
from backend.routes.auth_route import router as auth_router
from backend.routes.chat_route import router as chat_router

from backend.services.qdrant_service import QdrantService
from backend.services.embedding_service import EmbeddingService, SparseEmbeddingService

async def lifespan(app: FastAPI):
    # Khởi tạo bảng DB
    init_db()

    embedding_service = EmbeddingService(
        model_name="BAAI/bge-m3",
        normalize_embeddings=True,
    )
    sparse_embedding_service = SparseEmbeddingService(model_name="Qdrant/bm25")
    qdrant_service = QdrantService(
        collection_name="jobs",
        url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        vector_size=embedding_service.dimension
    )

    app.state.embedding_service = embedding_service
    app.state.sparse_embedding_service = sparse_embedding_service
    app.state.qdrant_service = qdrant_service
    app.state.db = SessionLocal   # factory, không phải instance

    yield

app = FastAPI(title="Multi Agent Job Assistant", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(cv_router)
app.include_router(jd_router)
app.include_router(chat_router)

os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

@app.get("/")
async def health_check():
    return {"status": "ok"}
