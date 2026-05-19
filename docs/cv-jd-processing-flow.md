# Cách hoạt động của hệ thống xử lý CV và JD

Tài liệu này mô tả luồng xử lý chính của hệ thống khi nhận CV PDF và nội dung Job Description (JD), từ bước đọc dữ liệu đầu vào đến khi tạo dữ liệu có cấu trúc phục vụ job matching.

## Tổng quan

Hệ thống có hai luồng chính:

- Luồng CV: đọc PDF, trích xuất text, xử lý OCR khi cần, parse nội dung CV thành JSON có cấu trúc.
- Luồng JD: nhận text JD, parse thông tin tuyển dụng thành JSON có cấu trúc.

Cả hai luồng đều ưu tiên dùng LLM để trích xuất thông tin. Nếu LLM lỗi hoặc không trả về JSON hợp lệ, hệ thống fallback về regex parser.

## Luồng xử lý CV

Khi user upload file CV PDF, `backend/services/cv/cv_service.py` là service điều phối chính.

### 1. Validate file PDF

Hệ thống kiểm tra:

- File có đúng định dạng PDF không.
- Content-Type có hợp lệ không.
- File có rỗng không.
- File có vượt giới hạn kích thước không.
- PDF có bị mã hóa hoặc quá nhiều page không.

Nếu file không hợp lệ, API trả về lỗi tương ứng.

### 2. Trích xuất text từ PDF

`cv_service.py` gọi `extract_pages()` trong `backend/services/cv/pdf_extractor.py`.

Mỗi page được xử lý riêng:

- Nếu PDF có text layer đủ chất lượng, hệ thống lấy text trực tiếp bằng PyMuPDF.
- Nếu text layer yếu hoặc page có nhiều ảnh, hệ thống chạy OCR bằng Tesseract.
- Nếu page vừa có text layer vừa có ảnh cần OCR, hệ thống merge text layer và OCR text.

Kết quả mỗi page được lưu thành `PageResult`, gồm:

- `page_number`
- `text`
- `method`
- `ocr_confidence`

### 3. Merge text các page

Sau khi xử lý từng page, `merge_page_results()` gom text lại thành một chuỗi lớn.

`method` cho biết nguồn text:

- `text`: chỉ lấy text layer.
- `ocr`: chỉ lấy OCR.
- `text+ocr`: kết hợp text layer và OCR.
- `mixed`: nhiều page có nhiều cách trích xuất khác nhau.

### 4. Làm sạch OCR bằng Groq nếu cần

Nếu text đến từ OCR và confidence thấp, hệ thống có thể gửi text sang Groq để sửa lỗi OCR.

Groq chỉ được phép:

- Sửa lỗi OCR rõ ràng.
- Sửa từ bị vỡ, sai khoảng trắng, sai xuống dòng.
- Thêm dấu tiếng Việt khi ngữ cảnh đủ mạnh.

Groq không được phép:

- Bịa thêm nội dung.
- Thêm thông tin cá nhân.
- Thay đổi ngôn ngữ gốc.
- Thêm phần giải thích hoặc markdown.

Bước này chỉ làm sạch text, không parse CV.

### 5. Normalize text CV

Text sau khi trích xuất được normalize bằng `normalize_cv_text()` trong `backend/services/cv/regex_parser.py`.

Mục tiêu là làm text gọn hơn, để LLM hoặc regex parser xử lý ổn định hơn.

### 6. Parse CV bằng Groq

Nếu `USE_LLM = True`, `cv_service.py` gọi `extract_with_llm()` trong `backend/services/llm_extractor.py`.

Groq nhận:

- `CV_TEXT`: nội dung CV đã normalize.
- `JD_CONTEXT`: thông tin JD nếu có, để ưu tiên trích xuất nội dung liên quan đến job matching.

Groq trả về JSON theo schema:

```json
{
  "summary": "string or null",
  "skills": {
    "CategoryName": ["skill1", "skill2"]
  },
  "work_experience": [
    {
      "title": "string or null",
      "company": "string or null",
      "date": "string or null",
      "responsibilities": ["string"]
    }
  ],
  "projects": [
    {
      "title": "string or null",
      "date": "string or null",
      "tools": ["string"],
      "descriptions": ["string"]
    }
  ],
  "education": [
    {
      "school": "string or null",
      "degree": "string or null",
      "major": "string or null",
      "date": "string or null",
      "descriptions": ["string"]
    }
  ]
}
```

Privacy rule của CV parser:

- Không trích xuất tên ứng viên.
- Không trích xuất email, phone, address, link, location.
- Chỉ lấy thông tin nghề nghiệp phục vụ job matching.

### 7. Fallback regex nếu Groq lỗi

Nếu Groq không có API key, request lỗi, hoặc output không parse được thành JSON hợp lệ, hệ thống fallback sang `extract_cv_details_regex()`.

Kết quả cuối cùng được normalize lại bằng `_normalize_cv_details()`.

### 8. Tạo document cho embedding

Sau khi có `details`, `build_cv_embedding_documents()` tạo các document nhỏ theo field:

- `summary`
- `skills`
- `work_experience`
- `projects`
- `education`

Các document này được dùng cho matching/search về sau.

## Luồng xử lý JD

Khi user gửi nội dung JD, `backend/services/jd/jd_service.py` là service điều phối chính.

### 1. Normalize text JD

`process_jd_text()` gọi `normalize_jd_text()` để:

- Xóa ký tự null.
- Gộp khoảng trắng thừa.
- Gộp các dòng trống quá dài.
- Trim text.

Nếu text rỗng hoặc quá dài, API trả về lỗi.

### 2. Parse JD bằng Groq

`jd_service.py` gọi `_extract_jd_with_llm()`, sau đó function này gọi Groq thông qua `extract_jd_with_groq()` trong `backend/services/llm_extractor.py`.

Groq trả về JSON theo schema:

```json
{
  "title": "string or null",
  "department": "string or null",
  "job_type": "full-time | part-time | contract | internship | null",
  "seniority": "intern | fresher | junior | mid | senior | lead | manager | null",
  "required_skills": ["string"],
  "preferred_skills": ["string"],
  "responsibilities": ["string"],
  "requirements": ["string"],
  "benefits": ["string"],
  "salary_min": "number or null",
  "salary_max": "number or null",
  "salary_currency": "VND | USD | null"
}
```

Privacy rule của JD parser:

- Không lấy recruiter name.
- Không lấy email, phone, address, exact office address.
- Không lấy social links, application links.
- Không lấy company tax info.
- Không lấy location vì có thể làm lộ thông tin địa điểm làm việc nhạy cảm.
- Chỉ lấy thông tin cần cho job matching.

### 3. Normalize output JD

Nếu Groq trả về JSON hợp lệ, `jd_service.py` gọi `_normalize_jd_output()`.

Bước này:

- Chuyển title rỗng thành `Unknown Position`.
- Chuẩn hóa `job_type`.
- Chuẩn hóa `seniority`.
- Chuẩn hóa `salary_currency`.
- Chuyển `salary_min` và `salary_max` về int nếu có thể.
- Dedupe skills.
- Đảm bảo list field luôn là list.

### 4. Backfill field thiếu bằng regex

Sau khi normalize, `_backfill_missing_fields()` bổ sung một số field nếu Groq bỏ sót:

- `required_skills`
- `seniority`
- `location`
- `salary_min`, `salary_max`, `salary_currency`

Lưu ý: parser Groq được prompt không extract location, nhưng system hiện tại vẫn có field `location` trong `JDResult` và có logic backfill location bằng regex.

### 5. Fallback regex nếu Groq lỗi

Nếu Groq lỗi hoặc không trả về JSON hợp lệ, hệ thống fallback sang `extract_jd_regex()`.

Kết quả regex cũng được đưa qua `_normalize_jd_output()` và `_backfill_missing_fields()`.

### 6. Tạo document cho embedding

Sau khi có `JDResult`, hệ thống tạo embedding documents bằng `build_jd_embedding_documents()`.

Các field được đưa vào embedding:

- `profile`: title, department, location, job type, seniority.
- `required_skills`
- `preferred_skills`
- `requirements`
- `responsibilities`
- `benefits`

`build_jd_embedding_text()` có thể gom tất cả document thành một chuỗi lớn để embedding.

## Tóm tắt flow

### CV

```text
Upload PDF
-> validate file
-> extract text layer hoặc OCR
-> merge page text
-> optional Groq clean OCR nếu confidence thấp
-> normalize CV text
-> Groq parse CV
-> fallback regex nếu Groq lỗi
-> normalize details
-> build CV embedding documents
```

### JD

```text
Input JD text
-> normalize JD text
-> Groq parse JD
-> normalize JD output
-> regex backfill field thiếu
-> fallback regex nếu Groq lỗi
-> build JD embedding documents
```

## Vai trò của `llm_extractor.py`

`backend/services/llm_extractor.py` là nơi tập trung logic gọi Groq.

File này đảm nhiệm:

- Clean OCR text khi OCR confidence thấp.
- Parse CV text thành JSON.
- Parse JD text thành JSON.
- Parse JSON response từ LLM.

Mục tiêu là tránh để nhiều service gọi nhiều provider khác nhau, giữ LLM layer gọn và thống nhất.
