import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import ReactMarkdown from "react-markdown";
import {
  BriefcaseBusiness, Building2, CheckCircle2, ChevronLeft, ChevronRight,
  ClipboardList, Clock, DollarSign, FileText, LogOut, MapPin, MessageCircle,
  Pencil, Plus, RefreshCw, Send, ShieldCheck, Sparkles, Star, Upload, UserRound,
  X, Bot, Trash2, Eye, AlertCircle, CheckCheck,
} from "lucide-react";
import "./styles.css";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

// ── API helper ────────────────────────────────────────────────────────────────
async function apiFetch(path, { token, method = "GET", body, formData } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(`${API_BASE_URL}${path}`, {
    method, headers,
    body: formData || (body ? JSON.stringify(body) : undefined),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || data.message || "Lỗi kết nối máy chủ.");
  return data;
}

// ── Toast ─────────────────────────────────────────────────────────────────────
function Toast({ toasts, removeToast }) {
  return (
    <div className="toast-container">
      {toasts.map(t => (
        <div key={t.id} className={`toast toast-${t.type}`} onClick={() => removeToast(t.id)}>
          {t.type === "success" ? <CheckCheck size={16} /> : <AlertCircle size={16} />}
          <span>{t.message}</span>
        </div>
      ))}
    </div>
  );
}

function useToast() {
  const [toasts, setToasts] = useState([]);
  const add = (message, type = "info") => {
    const id = Date.now();
    setToasts(p => [...p, { id, message, type }]);
    setTimeout(() => setToasts(p => p.filter(t => t.id !== id)), 4000);
  };
  const remove = id => setToasts(p => p.filter(t => t.id !== id));
  return { toasts, toast: add, removeToast: remove };
}

// ── App ───────────────────────────────────────────────────────────────────────
function App() {
  const [auth, setAuth] = useState(() => {
    try { return JSON.parse(localStorage.getItem("job_assistant_auth")); } catch { return null; }
  });
  const [page, setPage] = useState("home"); // "home" | "post-job"
  const [jobs, setJobs] = useState([]);
  const [selectedJob, setSelectedJob] = useState(null);
  const [editJob, setEditJob] = useState(null); // JD đang được sửa
  const [analysis, setAnalysis] = useState(null);
  const [matches, setMatches] = useState(null);
  const [conversation, setConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [lastCvId, setLastCvId] = useState(null);
  const [chatOpen, setChatOpen] = useState(false);
  const { toasts, toast, removeToast } = useToast();

  const isHr = auth?.user?.role === "hr";

  useEffect(() => {
    if (auth) localStorage.setItem("job_assistant_auth", JSON.stringify(auth));
    else localStorage.removeItem("job_assistant_auth");
  }, [auth]);

  useEffect(() => { loadJobs(); }, []);

  async function loadJobs() {
    try {
      const data = await apiFetch("/jd/list?limit=50");
      setJobs(data.data || []);
    } catch (e) { toast(e.message, "error"); }
  }

  async function selectJob(job) {
    setSelectedJob(job); setAnalysis(null); setMatches(null);
    try {
      const data = await apiFetch(`/jd/${job.jd_id}`);
      setSelectedJob(data.data);
    } catch (e) { toast(e.message, "error"); }
  }

  async function logout() {
    if (auth?.access_token) await apiFetch("/auth/logout", { method: "POST", token: auth.access_token }).catch(() => null);
    setAuth(null); setConversation(null); setMessages([]);
    toast("Đã đăng xuất.", "info");
  }

  async function ensureConversation({ jdId, cvId } = {}) {
    if (conversation) return conversation;
    const data = await apiFetch("/chat/conversations", {
      method: "POST",
      token: auth?.access_token,
      body: {
        jd_id: jdId || selectedJob?.jd_id,
        cv_id: cvId || lastCvId || null,
      },
    });
    const c = data.data; setConversation(c); return c;
  }

  return (
    <div className="app-shell">
      <Navbar auth={auth} isHr={isHr} logout={logout} page={page} setPage={setPage} />
      <Toast toasts={toasts} removeToast={removeToast} />

      {page === "post-job" && isHr ? (
        <PostJobPage auth={auth} toast={toast} reloadJobs={loadJobs} setPage={setPage} />
      ) : page === "edit-job" && isHr && editJob ? (
        <PostJobPage
          auth={auth} toast={toast} reloadJobs={loadJobs} setPage={setPage}
          editMode={true} initialJob={editJob}
          onEditDone={async () => {
            setEditJob(null);
            setPage("home");
            if (editJob?.jd_id) {
              await selectJob({ jd_id: editJob.jd_id });
            }
          }}
        />
      ) : (
        <>
          <HeroBanner />
          <div className="page-content">
            <aside className="left-sidebar">
              <AuthPanel auth={auth} setAuth={setAuth} toast={toast} />
              <JobListPanel jobs={jobs} selectedJob={selectedJob} onSelect={selectJob} onRefresh={loadJobs} isHr={isHr} setPage={setPage} />
            </aside>
            <div className="center-content">
              <JobDetailSection
                auth={auth} selectedJob={selectedJob} isHr={isHr}
                toast={toast} setLoading={setLoading} reloadJobs={loadJobs}
                setAnalysis={setAnalysis} setMatches={setMatches}
                setPage={setPage} setEditJob={setEditJob}
                setSelectedJob={setSelectedJob}
                setLastCvId={setLastCvId}
              />
              <AgentResults analysis={analysis} matches={matches} />
            </div>
          </div>
        </>
      )}

      <ChatBubble
        auth={auth} selectedJob={selectedJob} lastCvId={lastCvId}
        conversation={conversation} setConversation={setConversation}
        messages={messages} setMessages={setMessages}
        ensureConversation={ensureConversation} toast={toast}
        open={chatOpen} setOpen={setChatOpen}
      />

      {loading && (
        <div className="loading-overlay">
          <div className="loading-card"><div className="loading-spinner" /><span>Đang xử lý...</span></div>
        </div>
      )}
    </div>
  );
}

// ── Navbar ────────────────────────────────────────────────────────────────────
function Navbar({ auth, isHr, logout, page, setPage }) {
  return (
    <header className="navbar">
      <div className="navbar-inner">
        <button className="navbar-brand" onClick={() => setPage("home")}>
          <span className="brand-logo"><Sparkles size={17} /></span>
          <span className="brand-name">JobMatch<span className="brand-accent">AI</span></span>
        </button>
        <nav className="navbar-nav">
          <button className={`nav-link ${page === "home" ? "active" : ""}`} onClick={() => setPage("home")}>Việc làm</button>
          {isHr && <button className={`nav-link ${page === "post-job" ? "active" : ""}`} onClick={() => setPage("post-job")}>Đăng tuyển</button>}
        </nav>
        <div className="navbar-actions">
          {auth ? (
            <div className="user-menu">
              <div className="user-avatar-sm">{(auth.user.full_name || auth.user.email)[0].toUpperCase()}</div>
              <span className="user-name-sm">{auth.user.full_name || auth.user.email}</span>
              {isHr && <span className="hr-badge"><ShieldCheck size={11} /> HR</span>}
              <button className="btn-logout" onClick={logout}><LogOut size={14} /></button>
            </div>
          ) : <span className="muted-nav">Chưa đăng nhập</span>}
        </div>
      </div>
    </header>
  );
}

// ── Hero Banner ───────────────────────────────────────────────────────────────
function HeroBanner() {
  return (
    <div className="hero-bar">
      <div className="hero-inner">
        <h1 className="hero-title">Tìm kiếm việc làm phù hợp với bạn</h1>
        <p className="hero-sub">Hàng nghìn việc làm chất lượng cao đang chờ bạn</p>
      </div>
    </div>
  );
}

// ── Auth Panel ────────────────────────────────────────────────────────────────
function AuthPanel({ auth, setAuth, toast }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ email: "", password: "", full_name: "", role: "candidate" });
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault(); setBusy(true);
    try {
      const data = await apiFetch(`/auth/${mode === "login" ? "login" : "register"}`, { method: "POST", body: form });
      setAuth(data.data);
      toast(mode === "login" ? "Đăng nhập thành công!" : "Tạo tài khoản thành công!", "success");
    } catch (err) { toast(err.message, "error"); } finally { setBusy(false); }
  }

  if (auth) return null;

  return (
    <div className="auth-card">
      <div className="auth-tabs">
        <button className={`auth-tab ${mode === "login" ? "active" : ""}`} onClick={() => setMode("login")}>Đăng nhập</button>
        <button className={`auth-tab ${mode === "register" ? "active" : ""}`} onClick={() => setMode("register")}>Đăng ký</button>
      </div>
      <form className="auth-form" onSubmit={submit}>
        {mode === "register" && <input className="tc-input" value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} placeholder="Họ và tên" />}
        <input className="tc-input" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} placeholder="Email" type="email" required />
        <input className="tc-input" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} placeholder="Mật khẩu" type="password" required />
        {mode === "register" && (
          <select className="tc-input" value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}>
            <option value="candidate">Ứng viên</option>
            <option value="hr">Nhà tuyển dụng (HR)</option>
          </select>
        )}
        <button className="btn-primary" type="submit" disabled={busy}>{busy ? "Đang xử lý..." : (mode === "login" ? "Đăng nhập" : "Tạo tài khoản")}</button>
      </form>
    </div>
  );
}

// ── Job List Panel ────────────────────────────────────────────────────────────
function JobListPanel({ jobs, selectedJob, onSelect, onRefresh, isHr, setPage }) {
  const [query, setQuery] = useState("");
  const visible = useMemo(() => {
    const q = query.toLowerCase().trim();
    if (!q) return jobs;
    return jobs.filter(j => [j.title, j.department, j.location, ...(j.required_skills || [])].filter(Boolean).join(" ").toLowerCase().includes(q));
  }, [jobs, query]);

  return (
    <div className="job-list-wrap">
      <div className="jl-header">
        <span className="jl-title"><BriefcaseBusiness size={14} /> Việc làm ({jobs.length})</span>
        <div className="jl-header-actions">
          {isHr && (
            <button className="btn-post-mini" onClick={() => setPage("post-job")}>
              <Plus size={13} /> Đăng tin
            </button>
          )}
          <button className="btn-icon" onClick={onRefresh}><RefreshCw size={13} /></button>
        </div>
      </div>
      <div className="jl-search">
        <span>🔍</span>
        <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Tìm kiếm việc làm..." className="jl-search-input" />
      </div>
      <div className="job-cards-list">
        {visible.length === 0 && <div className="jl-empty">Không tìm thấy việc làm</div>}
        {visible.map(job => (
          <button key={job.jd_id} className={`job-card-sm ${selectedJob?.jd_id === job.jd_id ? "active" : ""}`} onClick={() => onSelect(job)}>
            <div className="jc-sm-title">{job.title || "Vị trí chưa đặt tên"}</div>
            <div className="jc-sm-meta">
              {job.location && <span><MapPin size={11} />{job.location}</span>}
              {job.job_type && <span><Clock size={11} />{job.job_type}</span>}
            </div>
            {job.required_skills?.length > 0 && (
              <div className="jc-sm-skills">{job.required_skills.slice(0, 3).map(s => <span key={s} className="skill-mini">{s}</span>)}</div>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}

// ── Job Detail Section ────────────────────────────────────────────────────────
function JobDetailSection({ auth, selectedJob, isHr, toast, setLoading, reloadJobs,
  setAnalysis, setMatches, setPage, setEditJob, setSelectedJob, setLastCvId }) {
  const [cvFile, setCvFile] = useState(null);
  const [applyFile, setApplyFile] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [applications, setApplications] = useState([]);

  useEffect(() => {
    if (isHr && selectedJob?.jd_id && auth?.access_token) {
       loadApplications();
    }
  }, [selectedJob?.jd_id, isHr, auth?.access_token]);

  async function loadApplications() {
     try {
       const data = await apiFetch(`/cv/jd/${selectedJob.jd_id}/applications`, { token: auth.access_token });
       setApplications(data.data || []);
     } catch (e) {}
  }

  async function applyJob(e) {
    e.preventDefault();
    if (!auth?.access_token) { toast("Vui lòng đăng nhập để sử dụng chat.", "error"); return; }
    if (!selectedJob?.jd_id) { toast("Vui lòng chọn một vị trí trước.", "error"); return; }
    if (!applyFile) { toast("Vui lòng chọn file CV PDF để ứng tuyển.", "error"); return; }
    const fd = new FormData(); fd.append("file", applyFile);
    try {
      setLoading(true);
      await apiFetch(`/cv/apply?jd_id=${selectedJob.jd_id}`, { method: "POST", token: auth.access_token, formData: fd });
      toast("Ứng tuyển thành công!", "success");
      setApplyFile(null);
      // Reload applications if HR is somehow viewing their own JD (edge case)
      if (isHr) loadApplications();
    } catch (err) { toast(err.message, "error"); } finally { setLoading(false); }
  }

  async function analyzeCandidate(cvId) {
    if (!auth?.access_token) { toast("Vui lòng đăng nhập với tư cách HR.", "error"); return; }
    try {
      setLoading(true);
      const data = await apiFetch(`/jd/${selectedJob.jd_id}/analysis/${cvId}`, { method: "POST", token: auth.access_token });
      setAnalysis(data);
      if (cvId) setLastCvId?.(cvId);
      toast("Phân tích CV hoàn tất! Kết quả hiển thị bên phải.", "success");
    } catch (err) { toast(err.message, "error"); } finally { setLoading(false); }
  }

  async function deleteApplication(appId) {
    if (!auth?.access_token) { toast("Vui lòng đăng nhập với tư cách HR.", "error"); return; }
    try {
      setLoading(true);
      await apiFetch(`/cv/application/${appId}`, { method: "DELETE", token: auth.access_token });
      toast("Đã xóa ứng viên khỏi danh sách.", "success");
      loadApplications();
    } catch (err) { toast(err.message, "error"); } finally { setLoading(false); }
  }

  async function evaluateCv(e) {
    e.preventDefault();
    if (!selectedJob?.jd_id) { toast("Vui lòng chọn một vị trí trước.", "error"); return; }
    if (!cvFile) { toast("Vui lòng chọn file CV PDF.", "error"); return; }
    const fd = new FormData(); fd.append("file", cvFile);
    try {
      setLoading(true);
      const data = await apiFetch(`/cv/evaluate?jd_id=${selectedJob.jd_id}`, { method: "POST", formData: fd });
      setAnalysis(data.data.analysis);
      if (data.data.cv_id) setLastCvId?.(data.data.cv_id);
      toast("Phân tích CV hoàn tất! CV đã sẵn sàng để hỏi chatbot.", "success");
    } catch (err) { toast(err.message, "error"); } finally { setLoading(false); }
  }

  async function matchCandidates() {
    if (!auth?.access_token) { toast("Vui lòng đăng nhập với tư cách HR.", "error"); return; }
    if (!selectedJob?.jd_id) { toast("Vui lòng chọn một vị trí trước.", "error"); return; }
    try {
      setLoading(true);
      const data = await apiFetch(`/jd/${selectedJob.jd_id}/match`, { method: "POST", token: auth.access_token, body: { limit: 50, min_score: 0 } });
      
      if (data.results && applications.length > 0) {
         const scoreMap = {};
         data.results.forEach(r => { scoreMap[r.cv_id] = r.score; });
         const newApps = applications.map(app => ({...app, match_score: scoreMap[app.cv_id] || 0}));
         newApps.sort((a,b) => b.match_score - a.match_score);
         setApplications(newApps);
      }
      await loadApplications();
      toast("Sắp xếp ứng viên hoàn tất!", "success");
    } catch (err) { toast(err.message, "error"); } finally { setLoading(false); }
  }

  async function deleteJob() {
    if (!auth?.access_token) { toast("Cần đăng nhập HR.", "error"); return; }
    try {
      setLoading(true);
      await apiFetch(`/jd/${selectedJob.jd_id}`, { method: "DELETE", token: auth.access_token });
      toast("Đã xóa tin tuyển dụng.", "success");
      setSelectedJob(null);
      setConfirmDelete(false);
      await reloadJobs();
    } catch (err) { toast(err.message, "error"); } finally { setLoading(false); }
  }

  function openEdit() {
    // Dùng normalizeJobToForm để điền đầy đủ tất cả trường, bao gồm requirements và benefits
    setEditJob({ ...normalizeJobToForm(selectedJob), jd_id: selectedJob.jd_id });
    setPage("edit-job");
  }

  const fmtSalary = (job) => {
    if (job.salary_negotiable) return "Thỏa thuận";
    if (!job.salary_min && !job.salary_max) return null;
    const cur = job.salary_currency || "VND";
    if (job.salary_min && job.salary_max) return `${(job.salary_min / 1e6).toFixed(0)} - ${(job.salary_max / 1e6).toFixed(0)} tr ${cur}`;
    if (job.salary_max) return `Tới ${(job.salary_max / 1e6).toFixed(0)} tr ${cur}`;
    return `Từ ${(job.salary_min / 1e6).toFixed(0)} tr ${cur}`;
  };

  return (
    <div className="detail-layout">
      {/* Delete confirm modal */}
      {confirmDelete && (
        <div className="modal-backdrop" onClick={() => setConfirmDelete(false)}>
          <div className="modal-box" onClick={e => e.stopPropagation()}>
            <div className="modal-icon"><Trash2 size={28} /></div>
            <h3 className="modal-title">Xóa tin tuyển dụng?</h3>
            <p className="modal-desc">Hành động này không thể hoàn tác. Tin <strong>{selectedJob?.title}</strong> sẽ bị xóa vĩnh viễn.</p>
            <div className="modal-actions">
              <button className="btn-outline" onClick={() => setConfirmDelete(false)}>Hủy</button>
              <button className="btn-danger" onClick={deleteJob}><Trash2 size={14} /> Xóa</button>
            </div>
          </div>
        </div>
      )}

      {/* Job Detail Card */}
      <div className="job-detail-card">
        {selectedJob ? (
          <>
            <div className="jd-card-header">
              <div className="jd-company-logo"><Building2 size={26} /></div>
              <div className="jd-card-info">
                <h1 className="jd-card-title">{selectedJob.title || "Vị trí chưa đặt tên"}</h1>
                {selectedJob.company_name && <div className="jd-company-name">{selectedJob.company_name}</div>}
                <div className="jd-card-meta">
                  {selectedJob.department && <span className="jd-meta-item"><Building2 size={12} />{selectedJob.department}</span>}
                  {selectedJob.location && <span className="jd-meta-item"><MapPin size={12} />{selectedJob.location}</span>}
                  {selectedJob.job_type && <span className="jd-meta-item"><Clock size={12} />{selectedJob.job_type}</span>}
                  {selectedJob.seniority && <span className="jd-meta-item"><Star size={12} />{selectedJob.seniority}</span>}
                </div>
                {fmtSalary(selectedJob) && (
                  <div className="jd-salary"><DollarSign size={14} />{fmtSalary(selectedJob)}</div>
                )}
              </div>
              <div className="jd-header-right">
                <span className="jd-badge-featured"><Star size={13} /> Nổi bật</span>
                {isHr && (
                  <div className="jd-hr-actions">
                    <button className="btn-edit-jd" onClick={openEdit} title="Chỉnh sửa">
                      <Pencil size={14} /> Sửa
                    </button>
                    <button className="btn-delete-jd" onClick={() => setConfirmDelete(true)} title="Xóa">
                      <Trash2 size={14} />
                    </button>
                  </div>
                )}
              </div>
            </div>

            {selectedJob.required_skills?.length > 0 && (
              <div className="jd-skills-row">
                <span className="jd-skills-label">Kỹ năng yêu cầu:</span>
                <div className="jd-skills-tags">{selectedJob.required_skills.slice(0, 12).map(s => <span key={s} className="skill-tag">{s}</span>)}</div>
              </div>
            )}

            {(selectedJob.headcount || selectedJob.deadline || selectedJob.working_time) && (
              <div className="jd-extra-info">
                {selectedJob.headcount && <span><UserRound size={13} /> {selectedJob.headcount} người</span>}
                {selectedJob.deadline && <span><Clock size={13} /> Hạn: {selectedJob.deadline}</span>}
                {selectedJob.working_time && <span><Clock size={13} /> {selectedJob.working_time}</span>}
              </div>
            )}

            {(selectedJob.description || selectedJob.requirements || selectedJob.benefits) ? (
              <div className="jd-sections">
                {selectedJob.description && (
                  <div className="jd-desc-wrap">
                    <div className="jd-desc-title"><FileText size={14} /> Mô tả công việc</div>
                    <pre className="jd-description">{selectedJob.description}</pre>
                  </div>
                )}
                {selectedJob.requirements && (
                  <div className="jd-desc-wrap">
                    <div className="jd-desc-title"><ClipboardList size={14} /> Yêu cầu ứng viên</div>
                    <pre className="jd-description">{selectedJob.requirements}</pre>
                  </div>
                )}
                {selectedJob.benefits && (
                  <div className="jd-desc-wrap">
                    <div className="jd-desc-title"><Star size={14} /> Quyền lợi</div>
                    <pre className="jd-description">{selectedJob.benefits}</pre>
                  </div>
                )}
              </div>
            ) : (
              <div className="jd-desc-wrap">
                <div className="jd-desc-title"><FileText size={14} /> Mô tả công việc</div>
                <pre className="jd-description">{selectedJob.raw_text || selectedJob.embedding_text || "Không có mô tả."}</pre>
              </div>
            )}
          </>
        ) : (
          <div className="jd-empty-state">
            <div className="jd-empty-icon"><ClipboardList size={44} /></div>
            <h3>Chọn việc làm để xem chi tiết</h3>
            <p>Chọn một vị trí từ danh sách bên trái để xem mô tả và thao tác tiếp theo.</p>
          </div>
        )}
      </div>

      {/* Actions Card */}
      <div className="actions-card">
        <div className="actions-card-title">
          {isHr ? <><ShieldCheck size={15} /> Bảng điều khiển HR</> : <><Send size={15} /> Ứng tuyển</>}
        </div>
        
        {!isHr && (
          <div className="action-block candidate-apply-block">
            <div className="action-block-label action-label-strong">Ứng tuyển vị trí này</div>
            <form onSubmit={applyJob}>
              <label className="file-upload-btn">
                <Upload size={15} />
                <span className="file-upload-name">{applyFile ? applyFile.name : "Nộp CV (PDF)"}</span>
                <input type="file" accept="application/pdf" onChange={e => setApplyFile(e.target.files?.[0] || null)} />
              </label>
              <button className="btn-primary mt-8" type="submit" style={{width: "100%", marginTop: "8px"}}><Send size={14} /> Nộp CV & Ứng tuyển</button>
            </form>
          </div>
        )}

        {!isHr && (
          <div className="action-block">
            <div className="action-block-label">Kiểm tra độ phù hợp trước khi nộp</div>
            <form onSubmit={evaluateCv}>
              <label className="file-upload-btn">
                <Upload size={15} />
                <span className="file-upload-name">{cvFile ? cvFile.name : "Tải lên CV để AI đánh giá"}</span>
                <input type="file" accept="application/pdf" onChange={e => setCvFile(e.target.files?.[0] || null)} />
              </label>
              <button className="btn-outline mt-8" type="submit" style={{width: "100%", marginTop: "8px"}}><Sparkles size={14} /> Kiểm tra CV</button>
            </form>
          </div>
        )}
        {isHr && (
          <>
            <div className="action-block">
              <div className="action-block-label">Pipeline ứng viên</div>
              <div className="hr-pipeline-summary">
                <div><strong>{applications.length}</strong><span>Ứng viên</span></div>
                <div><strong>{applications.filter(app => app.match_score !== null && app.match_score !== undefined).length}</strong><span>Đã chấm</span></div>
              </div>
              <button className="btn-outline" onClick={matchCandidates} style={{width: "100%"}}><ClipboardList size={14} /> Chấm điểm & xếp hạng</button>
            </div>
          </>
        )}
      </div>

      {isHr && selectedJob && (
        <div className="applications-card">
           <div className="applications-title">
             <div>
               <span><UserRound size={16} /> Ứng viên</span>
               <p>{applications.length ? "Theo dõi CV đã nộp, điểm phù hợp và phân tích AI." : "Chưa có CV nào được nộp cho vị trí này."}</p>
             </div>
             <button className="btn-outline applications-rank-btn" onClick={matchCandidates} disabled={!applications.length}>
               <ClipboardList size={13} /> Xếp hạng
             </button>
           </div>
           {applications.length === 0 ? (
             <div className="applications-empty">Khi ứng viên nộp CV, danh sách sẽ xuất hiện ở đây để HR chấm điểm và xem phân tích.</div>
           ) : (
             <div className="applications-list">
               {applications.map(app => (
                 <div key={app.application_id} className="application-row">
                   <div className="application-person">
                     <div className="application-avatar">{(app.full_name || app.email || "?")[0].toUpperCase()}</div>
                     <div>
                       <div className="application-name">{app.full_name || app.email}</div>
                       <div className="application-meta">{app.email}</div>
                     </div>
                   </div>
                   <div className="application-actions">
                     {app.match_score !== null && app.match_score !== undefined && (
                       <div className="match-score-badge">
                         {(app.match_score * 100).toFixed(0)}% Match
                       </div>
                     )}
                     <a href={`${API_BASE_URL}/uploads/${app.cv_id}.pdf`} target="_blank" rel="noreferrer" className="btn-outline application-btn">
                        <FileText size={12} /> Xem CV
                     </a>
                     <button className="btn-outline application-btn" onClick={() => analyzeCandidate(app.cv_id)}>
                        <Sparkles size={12} /> Phân tích AI
                     </button>
                     <button className="btn-outline application-btn application-delete-btn" onClick={() => { if(window.confirm("Bạn có chắc chắn muốn xóa ứng viên này không?")) deleteApplication(app.application_id); }}>
                        <Trash2 size={12} /> Xóa
                     </button>
                   </div>
                 </div>
               ))}
             </div>
           )}
        </div>
      )}
    </div>
  );
}

// ── Agent Results ─────────────────────────────────────────────────────────────
function AgentResults({ analysis, matches }) {
  if (!analysis) return null;
  return (
    <div className="results-card">
      <div className="results-title"><CheckCircle2 size={15} /> Kết quả phân tích</div>
      <div className="results-grid">
        <ResultBlock title="Tổng quan" items={[analysis.fit_summary]} color="blue" />
        <ResultBlock title="Điểm mạnh" items={analysis.strengths} color="green" />
        <ResultBlock title="Điểm yếu" items={analysis.weaknesses} color="orange" />
        <ResultBlock title="Kỹ năng thiếu" items={analysis.missing_skills} color="red" />
        <ResultBlock title="Đề xuất cải thiện" items={analysis.improvement_actions} color="purple" />
      </div>
    </div>
  );
}

function ResultBlock({ title, items, color }) {
  const f = (items || []).filter(Boolean);
  return (
    <div className={`result-block rb-${color}`}>
      <div className="rb-title">{title}</div>
      {f.length ? <ul className="rb-list">{f.map((item, i) => <li key={i}>{item}</li>)}</ul> : <span className="rb-empty">Không có dữ liệu</span>}
    </div>
  );
}

// ── POST JOB PAGE ─────────────────────────────────────────────────────────────
const SKILL_SUGGESTIONS = [
  "Python", "JavaScript", "TypeScript", "Java", "Go", "C#", "C++", "React", "Vue", "Angular",
  "Node.js", "FastAPI", "Django", "Flask", "Spring Boot", ".NET", "PostgreSQL", "MySQL",
  "MongoDB", "Redis", "Docker", "Kubernetes", "AWS", "GCP", "Azure", "Git", "Linux",
  "Machine Learning", "Deep Learning", "NLP", "LLM", "RAG", "Elasticsearch", "Kafka",
  "Next.js", "NestJS", "GraphQL", "REST API", "Microservices", "CI/CD", "Figma",
];

const JOB_TYPES = ["full-time", "part-time", "contract", "internship"];
const SENIORITY_LEVELS = ["intern", "fresher", "junior", "mid", "senior", "lead", "manager"];
const CURRENCIES = ["VND", "USD"];
const LOCATIONS_VN = ["Hà Nội", "Hồ Chí Minh", "Đà Nẵng", "Hải Phòng", "Cần Thơ", "Remote", "Hybrid"];

const EMPTY_JOB_FORM = {
  title: "", company_name: "", department: "", location: "",
  job_type: "full-time", seniority: "junior",
  required_skills: [], preferred_skills: [],
  salary_min: "", salary_max: "", salary_currency: "VND", salary_negotiable: false,
  description: "", requirements: "", benefits: "",
  working_time: "", deadline: "", headcount: "",
  status: "published",
};

function salaryToMillion(value) {
  if (!value) return "";
  const numberValue = Number(value);
  if (!Number.isFinite(numberValue)) return "";
  return String(Math.round(numberValue / 1_000_000));
}

function normalizeJobToForm(job) {
  if (!job) return EMPTY_JOB_FORM;

  return {
    ...EMPTY_JOB_FORM,
    title: job.title || "",
    company_name: job.company_name || "",
    department: job.department || "",
    location: job.location || "",
    job_type: job.job_type || "full-time",
    seniority: job.seniority || "junior",
    required_skills: Array.isArray(job.required_skills) ? job.required_skills : [],
    preferred_skills: Array.isArray(job.preferred_skills) ? job.preferred_skills : [],
    salary_min: salaryToMillion(job.salary_min),
    salary_max: salaryToMillion(job.salary_max),
    salary_currency: job.salary_currency || "VND",
    salary_negotiable: Boolean(job.salary_negotiable),
    description: job.description || job.raw_text || job.embedding_text || "",
    requirements: job.requirements || "",
    benefits: job.benefits || "",
    working_time: job.working_time || "",
    deadline: job.deadline || "",
    headcount: job.headcount ? String(job.headcount) : "",
    status: job.status || "published",
  };
}

function PostJobPage({ auth, toast, reloadJobs, setPage, editMode = false, initialJob = null, onEditDone }) {
  const [busy, setBusy] = useState(false);
  const [success, setSuccess] = useState(null);
  const [skillInput, setSkillInput] = useState("");
  const [prefSkillInput, setPrefSkillInput] = useState("");
  const [skillSuggestions, setSkillSuggestions] = useState([]);
  const [prefSkillSuggestions, setPrefSkillSuggestions] = useState([]);

  const [form, setForm] = useState(() => normalizeJobToForm(initialJob));

  useEffect(() => {
    setForm(normalizeJobToForm(initialJob));
    setSuccess(null);
    setSkillInput("");
    setPrefSkillInput("");
    setSkillSuggestions([]);
    setPrefSkillSuggestions([]);
  }, [initialJob?.jd_id, editMode]);

  const set = (key, val) => setForm(f => ({ ...f, [key]: val }));

  // Skill input logic
  function handleSkillKeyDown(e, field, input, setInput, setSugg) {
    if ((e.key === "Enter" || e.key === ",") && input.trim()) {
      e.preventDefault();
      addSkill(field, input.trim());
      setInput(""); setSugg([]);
    }
    if (e.key === "Backspace" && !input && form[field].length > 0) {
      set(field, form[field].slice(0, -1));
    }
  }

  function addSkill(field, skill) {
    if (!skill || form[field].includes(skill)) return;
    set(field, [...form[field], skill]);
  }

  function removeSkill(field, skill) { set(field, form[field].filter(s => s !== skill)); }

  function onSkillInput(val, field, setInput, setSugg) {
    setInput(val);
    if (val.length < 1) { setSugg([]); return; }
    const q = val.toLowerCase();
    setSugg(SKILL_SUGGESTIONS.filter(s => s.toLowerCase().includes(q) && !form[field].includes(s)).slice(0, 6));
  }

  async function submit(e) {
    e.preventDefault();
    if (!form.title.trim()) { toast("Vui lòng nhập tên vị trí.", "error"); return; }
    if (!form.location) { toast("Vui lòng chọn địa điểm.", "error"); return; }
    if (!form.description.trim()) { toast("Vui lòng nhập mô tả công việc.", "error"); return; }

    setBusy(true);
    try {
      const payload = {
        ...form,
        salary_min: form.salary_min ? parseInt(form.salary_min) * 1_000_000 : null,
        salary_max: form.salary_max ? parseInt(form.salary_max) * 1_000_000 : null,
        headcount: form.headcount ? parseInt(form.headcount) : null,
      };
      const endpoint = editMode ? `/jd/${initialJob.jd_id}` : "/jd/create";
      const method = editMode ? "PUT" : "POST";
      const data = await apiFetch(endpoint, { method, token: auth.access_token, body: payload });
      if (editMode) {
        onEditDone?.(data.data);
      } else {
        setSuccess(data.data);
      }
      await reloadJobs();
      toast("Đăng tin tuyển dụng thành công!", "success");
    } catch (err) { toast(err.message, "error"); } finally { setBusy(false); }
  }

  if (success) {
    return (
      <div className="post-job-wrap">
        <div className="post-job-success">
          <div className="success-icon"><CheckCheck size={48} /></div>
          <h2>Đăng tin thành công!</h2>
          <p>Tin tuyển dụng <strong>{success.title}</strong> đã được đăng.</p>
          <div className="success-meta">
            <span>ID: {success.jd_id}</span>
            <span>{success.embedding_count} embeddings</span>
          </div>
          <div className="success-actions">
            <button className="btn-primary" onClick={() => { setSuccess(null); setForm(EMPTY_JOB_FORM); }}>
              <Plus size={15} /> Đăng tin mới
            </button>
            <button className="btn-outline" onClick={() => setPage("home")}>
              <Eye size={15} /> Xem danh sách việc làm
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="post-job-wrap">
      {/* Page header */}
      <div className="post-job-header">
        <button className="btn-back" onClick={() => setPage("home")}><ChevronLeft size={16} /> Quay lại</button>
        <div>
          <h1 className="post-job-title">Đăng tin tuyển dụng</h1>
          <p className="post-job-sub">Điền đầy đủ thông tin để tiếp cận ứng viên phù hợp nhất</p>
        </div>
      </div>

      <form className="post-job-form" onSubmit={submit}>
        <div className="post-job-grid">

          {/* ── LEFT COLUMN ── */}
          <div className="post-job-main">

            {/* Basic Info */}
            <div className="form-card">
              <div className="form-card-title"><BriefcaseBusiness size={16} /> Thông tin cơ bản</div>
              <div className="form-body">
                <div className="form-row">
                  <div className="form-group required">
                    <label>Tên vị trí tuyển dụng</label>
                    <input className="tc-input" value={form.title} onChange={e => set("title", e.target.value)} placeholder="VD: Senior Frontend Developer" required />
                  </div>
                  <div className="form-group">
                    <label>Tên công ty</label>
                    <input className="tc-input" value={form.company_name} onChange={e => set("company_name", e.target.value)} placeholder="VD: Công ty ABC" />
                  </div>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label>Phòng ban</label>
                    <input className="tc-input" value={form.department} onChange={e => set("department", e.target.value)} placeholder="VD: Engineering" />
                  </div>
                  <div className="form-group required">
                    <label>Địa điểm làm việc</label>
                    <select className="tc-input" value={form.location} onChange={e => set("location", e.target.value)}>
                      <option value="">-- Chọn địa điểm --</option>
                      {LOCATIONS_VN.map(l => <option key={l} value={l}>{l}</option>)}
                    </select>
                  </div>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label>Hình thức làm việc</label>
                    <select className="tc-input" value={form.job_type} onChange={e => set("job_type", e.target.value)}>
                      {JOB_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
                    </select>
                  </div>
                  <div className="form-group">
                    <label>Cấp độ kinh nghiệm</label>
                    <select className="tc-input" value={form.seniority} onChange={e => set("seniority", e.target.value)}>
                      <option value="">-- Chọn cấp độ --</option>
                      {SENIORITY_LEVELS.map(s => <option key={s} value={s}>{s.charAt(0).toUpperCase() + s.slice(1)}</option>)}
                    </select>
                  </div>
                </div>
                <div className="form-row">
                  <div className="form-group">
                    <label>Số lượng tuyển</label>
                    <input className="tc-input" type="number" min="1" value={form.headcount} onChange={e => set("headcount", e.target.value)} placeholder="VD: 2" />
                  </div>
                  <div className="form-group">
                    <label>Hạn nộp hồ sơ</label>
                    <input className="tc-input" type="date" value={form.deadline} onChange={e => set("deadline", e.target.value)} />
                  </div>
                </div>
                <div className="form-group">
                  <label>Giờ làm việc</label>
                  <input className="tc-input" value={form.working_time} onChange={e => set("working_time", e.target.value)} placeholder="VD: Thứ 2 - Thứ 6, 8h - 17h" />
                </div>
              </div>
            </div>

            {/* Salary */}
            <div className="form-card">
              <div className="form-card-title"><DollarSign size={16} /> Mức lương</div>
              <div className="form-body">
                <label className="toggle-row">
                  <input type="checkbox" checked={form.salary_negotiable} onChange={e => set("salary_negotiable", e.target.checked)} />
                  <span className="toggle-label">Lương thỏa thuận</span>
                </label>
                {!form.salary_negotiable && (
                  <div className="salary-row">
                    <div className="form-group">
                      <label>Từ (triệu VND)</label>
                      <input className="tc-input" type="number" min="0" value={form.salary_min} onChange={e => set("salary_min", e.target.value)} placeholder="VD: 15" />
                    </div>
                    <span className="salary-sep">–</span>
                    <div className="form-group">
                      <label>Đến (triệu VND)</label>
                      <input className="tc-input" type="number" min="0" value={form.salary_max} onChange={e => set("salary_max", e.target.value)} placeholder="VD: 25" />
                    </div>
                    <div className="form-group form-group-sm">
                      <label>Đơn vị</label>
                      <select className="tc-input" value={form.salary_currency} onChange={e => set("salary_currency", e.target.value)}>
                        {CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
                      </select>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Description */}
            <div className="form-card">
              <div className="form-card-title"><FileText size={16} /> Mô tả công việc</div>
              <div className="form-body">
                <div className="form-group required">
                  <label>Mô tả vị trí và nhiệm vụ chính</label>
                  <textarea className="tc-textarea" rows={7} value={form.description} onChange={e => set("description", e.target.value)} placeholder="Mô tả chi tiết về vị trí, nhiệm vụ hàng ngày, dự án sẽ tham gia..." required />
                </div>
                <div className="form-group">
                  <label>Yêu cầu ứng viên</label>
                  <textarea className="tc-textarea" rows={6} value={form.requirements} onChange={e => set("requirements", e.target.value)} placeholder="Yêu cầu về học vấn, kinh nghiệm, kỹ năng mềm..." />
                </div>
                <div className="form-group">
                  <label>Quyền lợi được hưởng</label>
                  <textarea className="tc-textarea" rows={5} value={form.benefits} onChange={e => set("benefits", e.target.value)} placeholder="Bảo hiểm, thưởng, du lịch, đào tạo..." />
                </div>
              </div>
            </div>
          </div>

          {/* ── RIGHT COLUMN ── */}
          <div className="post-job-sidebar">

            {/* Skills */}
            <div className="form-card">
              <div className="form-card-title"><Star size={15} /> Kỹ năng yêu cầu</div>
              <div className="form-body">
                <div className="form-group">
                  <label>Kỹ năng bắt buộc</label>
                  <div className="skill-input-wrap">
                    <div className="skill-tags-input" onClick={e => e.currentTarget.querySelector("input")?.focus()}>
                      {form.required_skills.map(s => (
                        <span key={s} className="skill-tag-item">
                          {s}<button type="button" onClick={() => removeSkill("required_skills", s)}><X size={11} /></button>
                        </span>
                      ))}
                      <input
                        value={skillInput}
                        onChange={e => onSkillInput(e.target.value, "required_skills", setSkillInput, setSkillSuggestions)}
                        onKeyDown={e => handleSkillKeyDown(e, "required_skills", skillInput, setSkillInput, setSkillSuggestions)}
                        placeholder={form.required_skills.length ? "" : "Nhập kỹ năng + Enter..."}
                        className="skill-inline-input"
                      />
                    </div>
                    {skillSuggestions.length > 0 && (
                      <div className="skill-dropdown">
                        {skillSuggestions.map(s => (
                          <button key={s} type="button" className="skill-sugg-item" onClick={() => { addSkill("required_skills", s); setSkillInput(""); setSkillSuggestions([]); }}>{s}</button>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="skill-quick-add">
                    {SKILL_SUGGESTIONS.slice(0, 10).filter(s => !form.required_skills.includes(s)).map(s => (
                      <button key={s} type="button" className="skill-quick-btn" onClick={() => addSkill("required_skills", s)}>+ {s}</button>
                    ))}
                  </div>
                </div>

                <div className="form-group">
                  <label>Kỹ năng ưu tiên</label>
                  <div className="skill-input-wrap">
                    <div className="skill-tags-input" onClick={e => e.currentTarget.querySelector("input")?.focus()}>
                      {form.preferred_skills.map(s => (
                        <span key={s} className="skill-tag-item pref">
                          {s}<button type="button" onClick={() => removeSkill("preferred_skills", s)}><X size={11} /></button>
                        </span>
                      ))}
                      <input
                        value={prefSkillInput}
                        onChange={e => onSkillInput(e.target.value, "preferred_skills", setPrefSkillInput, setPrefSkillSuggestions)}
                        onKeyDown={e => handleSkillKeyDown(e, "preferred_skills", prefSkillInput, setPrefSkillInput, setPrefSkillSuggestions)}
                        placeholder={form.preferred_skills.length ? "" : "Nhập kỹ năng + Enter..."}
                        className="skill-inline-input"
                      />
                    </div>
                    {prefSkillSuggestions.length > 0 && (
                      <div className="skill-dropdown">
                        {prefSkillSuggestions.map(s => (
                          <button key={s} type="button" className="skill-sugg-item" onClick={() => { addSkill("preferred_skills", s); setPrefSkillInput(""); setPrefSkillSuggestions([]); }}>{s}</button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Status */}
            <div className="form-card">
              <div className="form-card-title">Trạng thái đăng tin</div>
              <div className="form-body">
                <div className="status-options">
                  {[["published", "Đăng ngay"], ["draft", "Lưu nháp"]].map(([val, label]) => (
                    <label key={val} className={`status-opt ${form.status === val ? "active" : ""}`}>
                      <input type="radio" name="status" value={val} checked={form.status === val} onChange={() => set("status", val)} />
                      {label}
                    </label>
                  ))}
                </div>
              </div>
            </div>

            {/* Preview & Submit */}
            <div className="form-card form-card-submit">
              <div className="form-body">
                {form.title && (
                  <div className="job-preview-mini">
                    <div className="jpm-title">{form.title}</div>
                    <div className="jpm-meta">
                      {form.location && <span><MapPin size={11} />{form.location}</span>}
                      {form.job_type && <span><Clock size={11} />{form.job_type}</span>}
                    </div>
                    {form.required_skills.length > 0 && (
                      <div className="jpm-skills">{form.required_skills.slice(0, 4).map(s => <span key={s} className="skill-mini">{s}</span>)}</div>
                    )}
                  </div>
                )}
                <button className="btn-primary btn-submit-job" type="submit" disabled={busy}>
                  {busy ? <><div className="btn-spinner" /> Đang đăng...</> : <><BriefcaseBusiness size={15} /> {form.status === "published" ? "Đăng tin ngay" : "Lưu nháp"}</>}
                </button>
              </div>
            </div>
          </div>
        </div>
      </form>
    </div>
  );
}

// ── Chat Bubble ───────────────────────────────────────────────────────────────
function ChatBubble({ auth, selectedJob, lastCvId, conversation, setConversation, messages, setMessages, ensureConversation, toast, open, setOpen }) {
  const [input, setInput] = useState("");
  const [typing, setTyping] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    if (open) setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
  }, [messages, open]);

  async function resetChat() {
    if (conversation?.conversation_id) {
      await apiFetch(`/chat/conversations/${conversation.conversation_id}`, { method: "DELETE", token: auth?.access_token }).catch(() => null);
    }
    setConversation(null);
    setMessages([]);
  }

  async function send(e) {
    e.preventDefault();
    if (!input.trim()) return;
    const text = input; setInput("");
    try {
      const cur = await ensureConversation({ jdId: selectedJob?.jd_id, cvId: lastCvId });
      setMessages(p => [...p, { role: "user", content: text }]);
      setTyping(true);
      const data = await apiFetch(`/chat/conversations/${cur.conversation_id}/messages`, {
        method: "POST",
        token: auth?.access_token,
        body: {
          message: text,
          jd_id: selectedJob?.jd_id || cur.active_jd_id,
          cv_id: lastCvId || cur.active_cv_id || null,
        },
      });
      setMessages(p => [...p, { role: "assistant", content: data.reply, intent: data.intent }]);
    } catch (err) {
      if (err.message?.includes("not found") || err.message?.includes("404")) {
        setConversation(null);
        toast("Phiên chat hết hạn. Vui lòng gửi lại tin nhắn.", "info");
      } else {
        toast(err.message, "error");
      }
    } finally { setTyping(false); }
  }

  return (
    <>
      {open && (
        <div className="chatbot-window">
          <div className="chatbot-header">
            <div className="chatbot-header-info">
              <div className="chatbot-avatar-hd"><Bot size={17} /></div>
              <div>
                <div className="chatbot-hd-name">JobMatch AI</div>
                <div className="chatbot-hd-status"><span className="online-dot" />Trực tuyến</div>
              </div>
            </div>
            <div className="chatbot-header-actions">
              <button className="cb-icon-btn" onClick={resetChat} title="Cuộc trò chuyện mới"><RefreshCw size={13} /></button>
              <button className="cb-icon-btn" onClick={() => setOpen(false)}><X size={15} /></button>
            </div>
          </div>
          {selectedJob && (
            <div className="chatbot-context"><BriefcaseBusiness size={11} /> Đang xem: <strong>{selectedJob.title}</strong></div>
          )}
          {lastCvId && (
            <div className="chatbot-context" style={{ background: "var(--green-light)", color: "var(--green)", borderBottom: "1px solid rgba(0,177,79,0.15)" }}>
              <CheckCircle2 size={11} /> CV đã tải lên · sẵn sàng phân tích
            </div>
          )}
          <div className="chatbot-messages">
            {messages.length === 0 && (
              <div className="chatbot-welcome">
                <div className="cw-icon"><Bot size={30} /></div>
                <div className="cw-text">Xin chào! Tôi có thể giúp bạn tìm hiểu về công việc, đánh giá CV, hoặc trả lời các câu hỏi tuyển dụng.</div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`cb-msg ${m.role}`}>
                {m.role === "assistant" && <div className="cb-bot-avatar"><Bot size={13} /></div>}
                <div className="cb-bubble">
                  <div className="cb-markdown">
                    <ReactMarkdown>{m.content}</ReactMarkdown>
                  </div>
                  {m.intent && <div className="cb-intent">{m.intent}</div>}
                </div>
              </div>
            ))}
            {typing && (
              <div className="cb-msg assistant">
                <div className="cb-bot-avatar"><Bot size={13} /></div>
                <div className="cb-bubble cb-typing"><span /><span /><span /></div>
              </div>
            )}
            <div ref={endRef} />
          </div>
          <form className="chatbot-input" onSubmit={send}>
            <input value={input} onChange={e => setInput(e.target.value)} placeholder="Nhập câu hỏi..." className="cb-text-input" />
            <button type="submit" className="cb-send-btn" disabled={!input.trim()}><Send size={15} /></button>
          </form>
        </div>
      )}
      <button className="chatbot-bubble-btn" onClick={() => setOpen(o => !o)}>
        {open ? <X size={22} /> : <MessageCircle size={22} />}
        {!open && messages.length > 0 && <span className="bubble-badge">{messages.filter(m => m.role === "assistant").length}</span>}
      </button>
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
