from __future__ import annotations

import json
import re
import os
import time

import requests

from dotenv import load_dotenv
load_dotenv()

LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL")
LLM_DEFAULT_MODEL = os.getenv("LLM_DEFAULT_MODEL")

LLM_MODEL_INTENT = os.getenv("LLM_MODEL_INTENT", LLM_DEFAULT_MODEL)
LLM_MODEL_GENERAL_CHAT = os.getenv("LLM_MODEL_GENERAL_CHAT", LLM_DEFAULT_MODEL)
LLM_MODEL_OCR_CLEANUP = os.getenv("LLM_MODEL_OCR_CLEANUP", LLM_DEFAULT_MODEL)
LLM_MODEL_CV_PARSE = os.getenv("LLM_MODEL_CV_PARSE", LLM_DEFAULT_MODEL)
LLM_MODEL_JD_PARSE = os.getenv("LLM_MODEL_JD_PARSE", LLM_DEFAULT_MODEL)
LLM_MODEL_CV_JD_ANALYSIS = os.getenv("LLM_MODEL_CV_JD_ANALYSIS", LLM_DEFAULT_MODEL)

LLM_TASK_MODELS = {
    "intent": LLM_MODEL_INTENT,
    "general_chat": LLM_MODEL_GENERAL_CHAT,
    "ocr_cleanup": LLM_MODEL_OCR_CLEANUP,
    "cv_parse": LLM_MODEL_CV_PARSE,
    "jd_parse": LLM_MODEL_JD_PARSE,
    "cv_jd_analysis": LLM_MODEL_CV_JD_ANALYSIS,
}

LLM_TASK_MAX_TOKENS = {
    "intent": 512,
    "general_chat": 4096,
    "ocr_cleanup": 4096,
    "cv_parse": 4096,
    "jd_parse": 4096,
    "cv_jd_analysis": 6144,
}

LLM_TASK_TIMEOUTS = {
    "intent": 30,
    "general_chat": 60,
    "ocr_cleanup": 90,
    "cv_parse": 90,
    "jd_parse": 90,
    "cv_jd_analysis": 180,
}

LLM_TASK_RETRIES = {
    "cv_jd_analysis": 1,
}

OCR_IMPROVE_CONFIDENCE_THRESHOLD = 85.0

OCR_IMPROVE_PROMPT = """\
You are an OCR text restoration specialist for a recruitment and job matching system.

Your task is to reconstruct the OCR text into a clean, readable professional document while preserving the original meaning.

Return ONLY the corrected plain text. Do not use markdown. Do not explain your changes.

Strict rules:
- Fix obvious OCR errors, broken words, broken lines, duplicated fragments, spacing issues, punctuation issues, and casing issues.
- Restore Vietnamese accents only when strongly implied by the surrounding text.
- Preserve the original language of each section.
- Preserve section order and professional document structure.
- Keep bullet-like content readable by placing each responsibility, requirement, skill group, or achievement on a separate line when appropriate.
- Do not summarize, shorten, translate, rewrite creatively, or make the text more impressive than the source.
- Do not invent missing names, dates, companies, degrees, skills, metrics, achievements, or contact information.
- Do not add personal identifiers that are not already present in the OCR text.
- Remove obvious scanning artifacts, page headers/footers, repeated page numbers, and random garbage characters when they are clearly not part of the content.

OCR confidence: {confidence}

DOCUMENT_TYPE:
{document_type}

OCR_TEXT:
{ocr_text}
"""

CV_PARSE_PROMPT = """\
You are a senior CV/resume parsing engine for a job matching platform.

Extract rich, evidence-based professional information from the CV text. The output will be used for candidate-job matching, so it must be complete, structured, and conservative.

Return ONLY one valid JSON object with this exact schema. No markdown. No explanation. No extra keys:
{{
    "summary": "string or null",
    "skills": {{
        "CategoryName": ["skill1", "skill2"]
    }},
    "work_experience": [
        {{
            "title": "string or null",
            "company": "string or null",
            "date": "string or null",
            "responsibilities": ["string"]
        }}
    ],
    "projects": [
        {{
            "title": "string or null",
            "date": "string or null",
            "tools": ["string"],
            "descriptions": ["string"]
        }}
    ],
    "education": [
        {{
            "school": "string or null",
            "degree": "string or null",
            "major": "string or null",
            "date": "string or null",
            "descriptions": ["string"]
        }}
    ]
}}

Extraction rules:
- Keep the original language of the CV for all values.
- If a scalar field is missing, use null. If a list has no evidence, use [].
- Do not hallucinate. Extract only information explicitly supported by CV_TEXT.
- Do not extract personal identifiers such as name, email, phone, address, social links, personal links, or location.
- Summary must be 2-4 substantial sentences when enough evidence exists. It should synthesize role, seniority, domain, strongest technical skills, notable projects/experience, and job-relevant evidence. If evidence is too thin, use null.
- Skills must be grouped into meaningful categories such as "Programming Languages", "Frameworks", "Databases", "Cloud & DevOps", "AI/ML", "Testing", "Tools", "Soft Skills", or "General".
- Normalize common skill names when obvious: "js" -> "JavaScript", "ts" -> "TypeScript", "postgres" -> "PostgreSQL", "reactjs" -> "React".
- Work experience responsibilities must be detailed professional bullet statements, not one-word fragments. Preserve concrete technologies, scope, business domain, and measurable results when present.
- Projects descriptions must explain what the project does, the candidate's contribution, important features, technologies, and outcomes when present.
- Education descriptions should include coursework, thesis, GPA, honors, or academic projects only when explicitly present.
- Prioritize evidence relevant to JD_CONTEXT, but do not remove important career evidence from the CV.
- Avoid duplicate items across skills, work experience, and projects unless the repetition is useful for matching.
- Never output markdown fences or comments. Ensure JSON is syntactically valid.

JD_CONTEXT:
{jd_context}

CV_TEXT:
{cv_text}\
"""

JD_PROMPT = """\
You are a senior privacy-preserving Job Description parser for a recruitment matching system.

Extract a complete, structured, matching-ready representation of the job description. Be thorough but conservative: include all job-relevant evidence, exclude private or unsafe details, and never invent missing data.

Return ONLY one valid JSON object with this exact schema. No markdown. No explanation. No extra keys:
{{
  "title": "string or null",
  "department": "string or null",
  "job_type": "full-time | part-time | contract | internship | null",
  "seniority": "intern | fresher | junior | mid | senior | lead | manager | null",
  "required_skills": ["string"],
  "preferred_skills": ["string"],
  "responsibilities": ["string"],
  "requirements": ["string"],
  "benefits": ["string"],
  "salary_min": number or null,
  "salary_max": number or null,
  "salary_currency": "VND | USD | null"
}}

Extraction and privacy rules:
- Do not extract recruiter name, email, phone, exact office address, social links, application links, company tax information, or personal identifiers.
- Do not include raw JD text. Do not include location because it can expose sensitive workplace or address data.
- Only extract information useful for job matching.
- Keep responsibilities, requirements, and benefits in the original language.
- Missing scalar fields must be null. Missing list fields must be [].
- Normalize common skill names when obvious: "js" -> "JavaScript", "ts" -> "TypeScript", "nodejs" -> "Node.js", "postgres" -> "PostgreSQL", "k8s" -> "Kubernetes".
- required_skills must contain hard technical skills, tools, frameworks, languages, platforms, degrees, certifications, and must-have domain knowledge.
- preferred_skills must contain nice-to-have technologies, bonus qualifications, plus-points, and optional experience.
- responsibilities must be complete action-oriented statements, not keyword fragments.
- requirements must include experience level, years of experience, education, work style, language requirements, soft skills, and candidate expectations when present.
- benefits must include compensation, insurance, working mode, training, career growth, equipment, leave, and culture benefits when present.
- salary_min and salary_max must be numbers only. Convert ranges like "20-30 triệu" to 20000000 and 30000000 with salary_currency="VND". If unclear, use null.
- job_type and seniority must use only the allowed enum values or null.
- Do not hallucinate, infer aggressively, or fill fields from common industry assumptions.
- Never output markdown fences or comments. Ensure JSON is syntactically valid.

JD_TEXT:
{jd_text}
"""

ANALYSIS_PROMPT = """\
You are a senior career advisor and job matching analyst.

Analyze how well the candidate CV matches the JD. Your analysis must be persuasive, evidence-based, specific, and useful for both the candidate and recruiter.

Return ONLY one valid JSON object with this exact schema. No markdown. No explanation. No extra keys:
{{
    "fit_summary": "string",
    "strengths": ["string"],
    "weaknesses": ["string"],
    "missing_skills": ["string"],
    "risks": ["string"],
    "improvement_actions": ["string"],
    "cv_keywords_to_highlight": ["string"],
    "recommendation": "strong_match | possible_match | weak_match"
}}

Rules:
- Use only evidence from JD_TEXT and CV_TEXT.
- Do not hallucinate.
- Do not extract or mention personal identifiers.
- Focus on whether this CV fits this JD.
- fit_summary must be a strong 4-7 sentence paragraph in Vietnamese. It must state overall fit, strongest matching evidence, main gaps, risk level, and a practical conclusion.
- strengths must contain 4-8 detailed Vietnamese bullets. Each item must cite concrete evidence from the CV and explain why it matters for the JD.
- weaknesses must contain 3-7 detailed Vietnamese bullets. Each item must connect a JD expectation to missing, weak, or unclear CV evidence.
- missing_skills must contain JD skills or qualifications not clearly found in the CV. Use concise but specific Vietnamese wording.
- risks must contain 2-6 realistic hiring or interview risks, focused on unclear seniority, missing evidence, weak domain match, shallow project depth, or gaps against must-have requirements.
- improvement_actions must contain 4-8 practical, ethical actions. Each action should be specific enough to edit the CV or prepare for an interview.
- cv_keywords_to_highlight must suggest relevant JD keywords already supported by candidate evidence. Do not suggest fake keywords.
- Do not tell the candidates to add fake experience.
- Be balanced: do not overstate fit when evidence is weak, but do not ignore transferable skills.
- Recommendation policy: use strong_match only when most core JD requirements are clearly evidenced; possible_match when there is partial but credible evidence; weak_match when core requirements are mostly missing or unclear.
- IMPORTANT: You MUST write ALL text values in Vietnamese, regardless of the CV or JD language.
- recommendation must be one of: strong_match, possible_match, weak_match.
- Never output markdown fences or comments. Ensure JSON is syntactically valid.

JD_TEXT:
{jd_text}

CV_TEXT:
{cv_text}
"""

GENERAL_CHAT_PROMPT = """\
You are a helpful, precise recruitment assistant for a CV-JD matching platform.

The user may ask general questions or questions about their CV, a job description, candidate fit, missing skills, CV improvements, interview preparation, or hiring decisions.

Rules:
- IMPORTANT: Reply in the exact same language as USER_MESSAGE. If the user writes Vietnamese, reply in Vietnamese. If the user writes English, reply in English.
- Give a direct answer first, then explain with structured evidence.
- Use markdown formatting with short headings, bold labels, and bullet points when it improves readability.
- Be specific and persuasive: cite concrete evidence from JD_CONTEXT and CV_CONTEXT when available.
- If both JD_CONTEXT and CV_CONTEXT are available, compare them explicitly: matched evidence, gaps, risks, and next actions.
- If the user asks about chance/probability of passing/getting accepted (e.g., "khả năng tôi đậu JD này là bao nhiêu"), provide a calibrated estimate, not a guarantee:
  1) Start with one clear sentence: "Ước lượng hiện tại: X-Y%" or "khả năng: thấp/trung bình/cao".
  2) Explain 3-5 evidence-backed reasons from CV_CONTEXT vs JD_CONTEXT.
  3) List the top gaps lowering the probability.
  4) Give 3 practical actions to improve the chance.
  5) Add a short caveat that final hiring depends on interview, competition, compensation, timing, and recruiter judgment.
- Suggested probability bands: 75-90% for strong evidence on most must-haves; 45-70% for partial but credible match; 15-40% for major missing requirements; avoid exact precision unless data is explicit.
- If only JD_CONTEXT is available, answer based on the JD and avoid pretending to know the CV.
- If only CV_CONTEXT is available, answer based on the CV and avoid pretending to know the JD.
- If the user asks whether their CV was received, check CV_CONTEXT. If available, say yes and summarize the detected CV profile briefly. If unavailable, say no and ask them to upload it.
- Do not tell the user to upload CV or select JD if the required context is already available.
- If neither context is available and the user asks for CV/JD analysis, ask them to select a JD and upload a CV.
- Do not invent personal identifiers, hidden scores, private details, or evidence not present in the context.
- Avoid generic advice. Prefer concrete edits, interview talking points, keyword suggestions, and evidence-backed reasoning.
- For fit or improvement questions, provide enough detail: usually 5-8 bullets or 2-4 short sections.

JD_CONTEXT (job description the user is viewing):
{jd_context}

CV_CONTEXT (candidate's CV):
{cv_context}

RECENT_CONVERSATION:
{conversation_context}

USER_MESSAGE:
{message}
"""

def general_chat_with_llm(message: str, conversation_context: str = "", jd_context: str = "", cv_context: str = "") -> str:
    prompt = GENERAL_CHAT_PROMPT.format(
        conversation_context=conversation_context[:3000] or "No previous conversation.",
        jd_context=jd_context[:3000] or "Not provided.",
        cv_context=cv_context[:4000] or "Not provided.",
        message=message[:2000],
    )

    # Task: general_chat -> model from LLM_MODEL_GENERAL_CHAT
    reply = call_llm_text(prompt, task="general_chat")
    return reply or "Mình hiểu. Bạn muốn mình hỗ trợ tiếp như thế nào?"

def analyze_cv_jd_with_llm(jd_text: str, cv_text: str) -> dict | None:
    prompt = ANALYSIS_PROMPT.format(
        jd_text=jd_text[:6000],
        cv_text=cv_text[:8000],
    )

    # Task: cv_jd_analysis -> model from LLM_MODEL_CV_JD_ANALYSIS
    return call_llm_json(prompt, task="cv_jd_analysis")

def improve_ocr_text_with_llm(ocr_text: str, confidence: float | None, document_type: str = "cv") -> str:
    if not ocr_text.strip():
        return ""
    
    if confidence is not None and confidence >= OCR_IMPROVE_CONFIDENCE_THRESHOLD:
        return ocr_text
    
    prompt = OCR_IMPROVE_PROMPT.format(
        confidence=confidence if confidence is not None else "unknown",
        document_type=document_type,
        ocr_text=ocr_text[:12000],
    )

    # Task: ocr_cleanup -> model from LLM_MODEL_OCR_CLEANUP
    improved = call_llm_text(prompt, task="ocr_cleanup")
    return improved or ocr_text

def extract_with_llm(cv_text: str, jd_context: str | None = None) -> dict | None:
   
    prompt = CV_PARSE_PROMPT.format(
        jd_context=(jd_context or "No JD context provided.")[:4000],
        cv_text=cv_text[:12000],
    ) # Tránh vượt context window

    # Task: cv_parse -> model from LLM_MODEL_CV_PARSE
    return call_llm_json(prompt, task="cv_parse")

def extract_jd_with_llm(jd_text: str) -> dict | None:
    prompt = JD_PROMPT.format(jd_text=jd_text[:8000])
    # Task: jd_parse -> model from LLM_MODEL_JD_PARSE
    return call_llm_json(prompt, task="jd_parse")

def normalize_llm_output(data: dict) -> dict:
    """Chuẩn hóa output LLM về đúng schema, fill default nếu thiếu key."""
    return {
        "summary": data.get("summary") or "",
        "skills": data.get("skills") or {},
        "work_experience": data.get("work_experience") or [],
        "projects": data.get("projects") or [],
        "education": data.get("education") or [],
    }

def call_llm_text(prompt: str, task: str = "general_chat") -> str | None:
    raw = call_llm(prompt, task=task, response_format=None)
    return raw.strip() if raw else None

def call_llm_json(prompt: str, task: str = "general_chat") -> dict | None:
    raw = call_llm(prompt, task=task, response_format={"type": "json_object"})
    return _parse_json_response(raw) if raw else None

def call_llm(prompt: str, task: str = "general_chat", response_format: dict | None = None) -> str | None:
    model = LLM_TASK_MODELS.get(task) or LLM_DEFAULT_MODEL
    max_tokens = LLM_TASK_MAX_TOKENS.get(task, 4096)
    timeout = LLM_TASK_TIMEOUTS.get(task, 60)
    retries = LLM_TASK_RETRIES.get(task, 0)

    if not LLM_API_KEY:
        print("[LLM] skipped: LLM_API_KEY not set")
        return None

    if not LLM_BASE_URL:
        print("[LLM] skipped: LLM_BASE_URL not set")
        return None

    if not model:
        print(f"[LLM] skipped: model not set for task '{task}'")
        return None
    
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "stream": False,
    }

    if response_format:
        payload['response_format'] = response_format
    
    for attempt in range(retries + 1):
        try:
            return _post_llm(payload, task=task, model=model, timeout=timeout)
        except requests.Timeout as e:
            if attempt < retries:
                print(f"[LLM] task '{task}' with model '{model}' timed out; retrying once")
                time.sleep(1)
                continue
            print(f"[LLM] task '{task}' with model '{model}' timed out after {timeout}s: {e}")
            return None
        except Exception as e:
            print(f"[LLM] task '{task}' with model '{model}' failed: {e}")
            return None

    return None

def _post_llm(payload: dict, *, task: str, model: str, timeout: int) -> str | None:
    try:
        response = requests.post(
            LLM_BASE_URL,
            headers={
                "Authorization": f"Bearer {LLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=timeout,
        )
        response.raise_for_status()

        body = response.text.strip()
        if not body:
            print(f"[LLM] task '{task}' with model '{model}' returned empty body")
            return None

        try:
            data = response.json()
        except ValueError:
            content_type = response.headers.get("content-type", "unknown")
            if "text/event-stream" in content_type:
                content = _parse_sse_response(body)
                if content:
                    return content

            preview = body[:300].replace("\n", " ")
            print(
                f"[LLM] task '{task}' with model '{model}' returned non-JSON "
                f"response ({content_type}): {preview}"
            )
            return None

        if isinstance(data, dict) and data.get("error"):
            print(f"[LLM] task '{task}' with model '{model}' error: {data['error']}")
            return None

        choices = data.get("choices") if isinstance(data, dict) else None
        if not choices:
            print(f"[LLM] task '{task}' with model '{model}' returned no choices")
            return None

        message = choices[0].get("message") or {}
        content = message.get("content") or choices[0].get("text") or ""
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        return content.strip() or None
    except Exception as e:
        raise e

def _parse_sse_response(body: str) -> str | None:
    content_parts: list[str] = []

    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue

        chunk = line.removeprefix("data:").strip()
        if not chunk or chunk == "[DONE]":
            continue

        try:
            data = json.loads(chunk)
        except json.JSONDecodeError:
            continue

        choices = data.get("choices") if isinstance(data, dict) else None
        if not choices:
            continue

        choice = choices[0]
        delta = choice.get("delta") or {}
        message = choice.get("message") or {}
        text = delta.get("content") or message.get("content") or choice.get("text") or ""
        if isinstance(text, list):
            text = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in text
            )
        if text:
            content_parts.append(text)

    content = "".join(content_parts).strip()
    return content or None

def _parse_json_response(text: str | None) -> dict | None:
    """Bỏ markdown fence nếu model wrap trong ```json```, rồi parse."""
    if not text:
        return None

    raw = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
   
    if not match:
        return None
    
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    
    return data if isinstance(data, dict) else None
    
