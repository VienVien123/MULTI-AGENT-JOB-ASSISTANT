from pydantic import BaseModel, Field

class MatchedChunk(BaseModel):
    point_id: str
    field: str | None = None
    score: float
    text_preview: str

class CandidateMatch(BaseModel):
    cv_id: str | None = None
    score: float
    best_field: str | None = None
    text_preview: str
    matched_chunks: list[MatchedChunk] = Field(default_factory=list)

class MatchResult(BaseModel):
    jd_id: str
    jd_title: str | None = None
    search_mode: str
    total: int
    results: list[CandidateMatch]

class CandidateAnalysis(BaseModel):
    jd_id: str
    cv_id: str
    fit_summary: str
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    improvement_actions: list[str] = Field(default_factory=list)
    cv_keywords_to_highlight: list[str] = Field(default_factory=list)
    recommendation: str
