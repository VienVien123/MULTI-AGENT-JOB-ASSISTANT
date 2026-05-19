# 🤖 Multi-Agent Job Search

> Hệ thống tuyển dụng thông minh dùng AI để quản lý JD, phân tích CV, so khớp ứng viên và hỗ trợ hội thoại theo ngữ cảnh.

![React](https://img.shields.io/badge/Frontend-React-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Vector%20DB-Qdrant-DC244C)
![Docker](https://img.shields.io/badge/DevOps-Docker-2496ED?logo=docker&logoColor=white)

---

## ✨ Giới Thiệu

**Multi-Agent Job Search** giúp HR và candidate xử lý quy trình tuyển dụng nhanh hơn bằng AI:

- 🧑‍💼 HR tạo, quản lý và phân tích **Job Description (JD)**.
- 📄 Candidate upload **CV PDF** để hệ thống trích xuất và chuẩn hóa dữ liệu.
- 🧠 AI tạo embedding cho JD/CV và lưu vào **Qdrant**.
- 🎯 Hệ thống so khớp CV với JD bằng **vector search / hybrid search**.
- 💬 Chatbot trả lời theo ngữ cảnh JD, CV và lịch sử hội thoại.

---

## 🚀 Tính Năng Chính

| Nhóm | Chức năng |
| --- | --- |
| 👤 Tài khoản | Đăng ký, đăng nhập, phân quyền HR/candidate |
| 📝 JD | Tạo, quản lý, embedding và tìm kiếm JD |
| 📄 CV | Upload PDF, OCR/trích xuất nội dung, chuẩn hóa thông tin |
| 🔎 Matching | So khớp CV ↔ JD bằng dense embedding, BM25 và hybrid search |
| 🧠 Analysis | Phân tích độ phù hợp CV/JD bằng LLM |
| 💬 Chat | Hội thoại theo ngữ cảnh, có memory conversation |

---

## 🧱 Tech Stack

| Layer | Công nghệ |
| --- | --- |
| 🎨 Frontend | React, Vite, CSS |
| ⚙️ Backend | FastAPI, Python |
| 🗄️ Database | PostgreSQL, SQLAlchemy |
| 🧬 Vector DB | Qdrant |
| 🤖 AI/LLM | Gemini, Groq, Ollama |
| 🔍 Search | Dense embedding, sparse/BM25, hybrid search |
| 📦 DevOps | Docker, Docker Compose, Nginx |

---

## 📁 Cấu Trúc Dự Án

```text
multi-agent-job-search/
├── backend/
│   ├── agents/
│   │   ├── matching_agent.py      # Đo độ tương đồng CV/JD
│   │   ├── analysis_agent.py      # Phân tích độ phù hợp CV/JD
│   │   ├── intent_agent.py        # Nhận diện intent chat
│   │   └── workflow.py            # Điều phối luồng agent/service
│   ├── database/
│   │   ├── db.py                  # Kết nối database
│   │   └── models.py              # Model dữ liệu
│   ├── routes/
│   │   ├── auth_route.py          # API xác thực
│   │   ├── chat_route.py          # API chat
│   │   ├── cv_route.py            # API CV
│   │   └── jd_route.py            # API JD
│   ├── services/
│   │   ├── chat/                  # Hội thoại/bộ nhớ
│   │   ├── cv/                    # CV, PDF, OCR, embedding
│   │   ├── jd/                    # JD parser, embedding
│   │   ├── auth_service.py        # Logic xác thực user
│   │   ├── llm_extractor.py       # Gọi LLM + chuẩn hóa dữ liệu
│   │   └── vector_store.py        # Qdrant/vector search
│   ├── Dockerfile
│   └── main.py                    # FastAPI app
├── frontend/
│   ├── src/
│   │   ├── main.jsx               # React app
│   │   └── styles.css             # UI styles
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docs/                          # Tài liệu thiết kế/phase notes
├── uploads/                       # CV upload khi chạy local
├── docker-compose.yml             # Full stack Docker
├── requirements.txt               # Python dependencies
├── .env.example                   # Biến môi trường mẫu
└── README.md
```

---

## ✅ Yêu Cầu Môi Trường

Trước khi chạy project, cần cài:

- 🐳 **Docker** và **Docker Compose**.
- 🟢 **Node.js** nếu chạy frontend thủ công.
- 🐍 **Python 3.10+** nếu chạy backend thủ công.
- 🔑 API key cho **Gemini/Groq** nếu dùng cloud LLM.
- 🦙 **Ollama** nếu muốn chạy LLM local.

---

## ⚙️ Cấu Hình `.env`

Tạo file môi trường từ mẫu:

```powershell
Copy-Item .env.example .env
```

Cập nhật API key/model cần dùng:

```env
GEMINI_MODEL=gemini-2.0-flash
GEMINI_API_KEY=your_key_here

GROQ_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=your_key_here

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:3b
```

> Khi chạy bằng Docker Compose, PostgreSQL và Qdrant đã được cấu hình sẵn trong `docker-compose.yml`.

---

## 🐳 Chạy Bằng Docker

Khởi động toàn bộ hệ thống:

```powershell
docker compose up --build
```

Truy cập các service:

| Service | URL |
| --- | --- |
| 🎨 Frontend | `http://localhost:5173` |
| ⚙️ Backend | `http://localhost:8000` |
| 🧬 Qdrant | `http://localhost:6333` |
| 🗄️ PostgreSQL | `localhost:5432` |

Dừng hệ thống:

```powershell
docker compose down
```

Dừng và xóa volume dữ liệu:

```powershell
docker compose down -v
```

---

## 🛠️ Chạy Thủ Công

### 1. Backend

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

Backend chạy tại:

```text
http://localhost:8000
```

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Frontend chạy tại:

```text
http://localhost:5173
```

### 3. Qdrant/PostgreSQL

Nếu chỉ muốn chạy hạ tầng:

```powershell
docker compose up qdrant postgres
```

---

## 🧭 Quy Trình Sử Dụng

1. 🌐 Mở frontend tại `http://localhost:5173`.
2. 🔐 Đăng ký hoặc đăng nhập tài khoản.
3. 🧑‍💼 HR tạo JD tuyển dụng mới.
4. 📄 Candidate upload CV PDF.
5. 🎯 HR chọn JD để xem danh sách CV phù hợp.
6. 💬 Mở chat để hỏi thêm về JD, CV hoặc mức độ phù hợp.
7. 📊 Xem kết quả phân tích/đánh giá từ hệ thống.

---

## 🧠 Luồng Xử Lý AI

```mermaid
flowchart LR
    A[Upload JD/CV] --> B[Extract & Normalize]
    B --> C[Generate Embedding]
    C --> D[Store in Qdrant]
    D --> E[Hybrid Search]
    E --> F[LLM Analysis]
    F --> G[Contextual Chat]
```

---

## 📌 Ghi Chú

- Dữ liệu upload local được lưu trong `uploads/`.
- Thiết kế và ghi chú theo phase nằm trong `docs/`.
- Có thể chuyển provider LLM bằng cách cập nhật biến trong `.env`.

---

## 🏁 Tóm Tắt

**Multi-Agent Job Search** = React UI + FastAPI API + PostgreSQL + Qdrant + LLM agents → hỗ trợ tuyển dụng thông minh, nhanh và có ngữ cảnh.
