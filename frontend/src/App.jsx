import { useState, useCallback } from "react";

const API_BASE = "http://localhost:8000";

// ── Color tokens ──────────────────────────────────────────────
const COLORS = {
  approved: "#10b981",
  rejected: "#ef4444",
  review: "#f59e0b",
  low: "#10b981",
  medium: "#f59e0b",
  high: "#ef4444",
};

// ── Reusable Components ────────────────────────────────────────

function Card({ children, className = "" }) {
  return (
    <div className={`bg-white rounded-2xl shadow-sm border border-gray-100 p-6 ${className}`}>
      {children}
    </div>
  );
}

function Badge({ label, color }) {
  const bg = {
    green: "bg-emerald-100 text-emerald-800",
    red: "bg-red-100 text-red-800",
    yellow: "bg-amber-100 text-amber-800",
    gray: "bg-gray-100 text-gray-600",
  }[color] || "bg-gray-100 text-gray-600";
  return <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${bg}`}>{label}</span>;
}

function ScoreBar({ label, value, max = 20 }) {
  const pct = Math.min(100, (value / max) * 100);
  const color = pct >= 70 ? "#10b981" : pct >= 40 ? "#f59e0b" : "#ef4444";
  return (
    <div className="mb-3">
      <div className="flex justify-between text-sm mb-1">
        <span className="font-medium text-gray-700">{label}</span>
        <span className="text-gray-500">{value?.toFixed(1)} / {max}</span>
      </div>
      <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

function Spinner() {
  return (
    <div className="flex flex-col items-center gap-4 py-16">
      <div className="w-12 h-12 border-4 border-blue-200 border-t-blue-600 rounded-full animate-spin" />
      <p className="text-gray-500 text-sm">Running AI analysis pipeline…</p>
      <div className="text-xs text-gray-400 space-y-1 text-center">
        <p>📄 Parsing documents...</p>
        <p>🔍 Cross-validating GST vs bank data...</p>
        <p>🌐 Researching company & promoters...</p>
        <p>🧮 Scoring Five Cs of Credit...</p>
        <p>📝 Generating CAM report...</p>
      </div>
    </div>
  );
}

// ── Upload Form ───────────────────────────────────────────────

function UploadForm({ onResult, onLoading }) {
  const [form, setForm] = useState({
    company_name: "",
    loan_amount_cr: "",
    site_visit_notes: "",
    capacity_util: "",
    run_research: true,
  });
  const [files, setFiles] = useState([]);
  const [dragging, setDrag] = useState(false);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    setDrag(false);
    const dropped = Array.from(e.dataTransfer.files);
    setFiles(prev => [...prev, ...dropped]);
  }, []);

  const handleSubmit = async () => {
    if (!form.company_name || !form.loan_amount_cr) {
      alert("Please fill company name and loan amount");
      return;
    }
    if (files.length === 0) {
      alert("Please upload at least one document");
      return;
    }

    onLoading(true);
    const fd = new FormData();
    fd.append("company_name", form.company_name);
    fd.append("loan_amount_cr", form.loan_amount_cr);
    fd.append("run_research", form.run_research);
    if (form.site_visit_notes) fd.append("site_visit_notes", form.site_visit_notes);
    if (form.capacity_util) fd.append("capacity_util", form.capacity_util);
    files.forEach(f => fd.append("files", f));

    try {
      const res = await fetch(`${API_BASE}/api/analyze`, { method: "POST", body: fd });
      const data = await res.json();
      onResult(data);
    } catch (err) {
      alert("Analysis failed: " + err.message);
    } finally {
      onLoading(false);
    }
  };

  const runDemo = async () => {
    onLoading(true);
    try {
      const res = await fetch(
        `${API_BASE}/api/demo?company_name=ABC+Steel+Pvt+Ltd&loan_amount_cr=25`,
        { method: "POST" }
      );
      const data = await res.json();
      onResult(data);
    } catch (err) {
      alert("Demo failed: " + err.message);
    } finally {
      onLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Demo button */}
      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 flex items-center justify-between">
        <div>
          <p className="font-semibold text-blue-800 text-sm">🚀 Try Demo Mode</p>
          <p className="text-xs text-blue-600">Run with synthetic data for ABC Steel Pvt Ltd</p>
        </div>
        <button
          onClick={runDemo}
          className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-blue-700 transition"
        >
          Run Demo
        </button>
      </div>

      {/* Company details */}
      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Company Name *</label>
          <input
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="e.g., ABC Textiles Pvt Ltd"
            value={form.company_name}
            onChange={e => setForm(p => ({ ...p, company_name: e.target.value }))}
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Loan Amount (₹ Crore) *</label>
          <input
            type="number"
            className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="e.g., 25"
            value={form.loan_amount_cr}
            onChange={e => setForm(p => ({ ...p, loan_amount_cr: e.target.value }))}
          />
        </div>
      </div>

      {/* File upload */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">Upload Documents</label>
        <div
          className={`border-2 border-dashed rounded-xl p-8 text-center transition ${dragging ? "border-blue-400 bg-blue-50" : "border-gray-200 hover:border-gray-300"
            }`}
          onDragOver={e => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={handleDrop}
        >
          <p className="text-3xl mb-2">📎</p>
          <p className="text-sm text-gray-600 font-medium">Drag & drop or click to select</p>
          <p className="text-xs text-gray-400 mt-1">PDF, Excel, CSV — Annual Reports, Bank Statements, GST Returns, ITR</p>
          <input
            type="file"
            multiple
            accept=".pdf,.xlsx,.xls,.csv"
            className="hidden"
            id="file-input"
            onChange={e => setFiles(prev => [...prev, ...Array.from(e.target.files)])}
          />
          <label
            htmlFor="file-input"
            className="mt-3 inline-block cursor-pointer bg-white border border-gray-200 px-4 py-2 rounded-lg text-sm text-gray-600 hover:bg-gray-50"
          >
            Browse Files
          </label>
        </div>
        {files.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-2">
            {files.map((f, i) => (
              <span key={i} className="text-xs bg-gray-100 text-gray-700 px-2 py-1 rounded-full flex items-center gap-1">
                📄 {f.name}
                <button onClick={() => setFiles(prev => prev.filter((_, j) => j !== i))} className="text-gray-400 hover:text-red-500">×</button>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Primary insights */}
      <div className="border border-gray-100 rounded-xl p-4 bg-gray-50">
        <p className="text-sm font-semibold text-gray-700 mb-3">🏭 Credit Officer Primary Insights</p>
        <div className="grid grid-cols-2 gap-4">
          <div className="col-span-2">
            <label className="block text-xs font-medium text-gray-600 mb-1">Site Visit Notes</label>
            <textarea
              rows={2}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
              placeholder='e.g., "Factory operating at 40% capacity. New machinery installed."'
              value={form.site_visit_notes}
              onChange={e => setForm(p => ({ ...p, site_visit_notes: e.target.value }))}
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 mb-1">Capacity Utilization (%)</label>
            <input
              type="number"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
              placeholder="e.g., 65"
              value={form.capacity_util}
              onChange={e => setForm(p => ({ ...p, capacity_util: e.target.value }))}
            />
          </div>
          <div className="flex items-center gap-2 pt-4">
            <input
              type="checkbox"
              id="research-check"
              checked={form.run_research}
              onChange={e => setForm(p => ({ ...p, run_research: e.target.checked }))}
              className="rounded"
            />
            <label htmlFor="research-check" className="text-xs text-gray-600">Run Web Research Agent</label>
          </div>
        </div>
      </div>

      <button
        onClick={handleSubmit}
        className="w-full bg-gradient-to-r from-blue-600 to-indigo-600 text-white py-3 rounded-xl font-semibold text-sm hover:from-blue-700 hover:to-indigo-700 transition shadow-md"
      >
        🚀 Run Credit Analysis
      </button>
    </div>
  );
}

// ── Results Dashboard ─────────────────────────────────────────

function ResultsDashboard({ data }) {
  const { cam, cam_id, pdf_url, docx_url } = data;
  if (!cam) return <p className="text-gray-500">No CAM data returned.</p>;

  const { score_breakdown, recommendation, financial_metrics, five_cs, research_findings, validation_result } = cam;
  const decision = recommendation.decision;
  const riskCol = COLORS[score_breakdown.risk_level] || "#6b7280";
  const decCol = COLORS[decision] || "#6b7280";

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-800">{cam.company_name}</h2>
          <p className="text-sm text-gray-400">{cam_id} · Generated {cam.generated_at?.slice(0, 10)}</p>
        </div>
        <div className="flex gap-2">
          {pdf_url && <a href={`${API_BASE}${pdf_url}`} download className="bg-red-50 text-red-600 border border-red-200 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-red-100">⬇ PDF</a>}
          {docx_url && <a href={`${API_BASE}${docx_url}`} download className="bg-blue-50 text-blue-600 border border-blue-200 px-3 py-1.5 rounded-lg text-xs font-medium hover:bg-blue-100">⬇ Word</a>}
        </div>
      </div>

      {/* Decision banner */}
      <div
        className="rounded-2xl p-5 text-white"
        style={{ backgroundColor: decCol }}
      >
        <div className="flex items-center justify-between">
          <div>
            <p className="text-xs uppercase tracking-widest opacity-80 font-medium">Decision</p>
            <p className="text-3xl font-black mt-0.5">
              {{ approved: "✅ APPROVED", rejected: "❌ REJECTED", review: "🔍 REFER TO COMMITTEE" }[decision] || decision.toUpperCase()}
            </p>
            {recommendation.recommended_amount_cr && (
              <p className="mt-1 text-lg font-semibold">
                ₹{recommendation.recommended_amount_cr} Cr @ {recommendation.interest_rate}% p.a.
              </p>
            )}
          </div>
          <div className="text-right">
            <p className="text-xs opacity-80 uppercase">Credit Score</p>
            <p className="text-5xl font-black">{score_breakdown.total_score?.toFixed(0)}</p>
            <p className="text-xs opacity-70">out of 100</p>
          </div>
        </div>
      </div>

      {/* Score breakdown */}
      <Card>
        <h3 className="font-semibold text-gray-800 mb-4">Five Cs Score Breakdown</h3>
        <ScoreBar label="Character" value={score_breakdown.character_score} />
        <ScoreBar label="Capacity" value={score_breakdown.capacity_score} />
        <ScoreBar label="Capital" value={score_breakdown.capital_score} />
        <ScoreBar label="Collateral" value={score_breakdown.collateral_score} />
        <ScoreBar label="Conditions" value={score_breakdown.conditions_score} />
      </Card>

      {/* Flags */}
      <div className="grid grid-cols-2 gap-4">
        {score_breakdown.red_flags?.length > 0 && (
          <Card className="border-red-100">
            <h3 className="font-semibold text-red-700 mb-3 text-sm">⚠️ Risk Flags</h3>
            <ul className="space-y-1">
              {score_breakdown.red_flags.map((f, i) => (
                <li key={i} className="text-xs text-gray-700 flex gap-2">
                  <span className="text-red-400 mt-0.5">•</span>{f}
                </li>
              ))}
            </ul>
          </Card>
        )}
        {score_breakdown.green_flags?.length > 0 && (
          <Card className="border-emerald-100">
            <h3 className="font-semibold text-emerald-700 mb-3 text-sm">✅ Positive Factors</h3>
            <ul className="space-y-1">
              {score_breakdown.green_flags.map((f, i) => (
                <li key={i} className="text-xs text-gray-700 flex gap-2">
                  <span className="text-emerald-400 mt-0.5">•</span>{f}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>

      {/* Financial summary */}
      <Card>
        <h3 className="font-semibold text-gray-800 mb-4">Financial Snapshot</h3>
        <div className="grid grid-cols-3 gap-4">
          {[
            { label: "Revenue", val: financial_metrics.revenue, unit: "Cr" },
            { label: "Net Profit", val: financial_metrics.net_profit, unit: "Cr" },
            { label: "Total Debt", val: financial_metrics.total_debt, unit: "Cr" },
            { label: "Equity", val: financial_metrics.equity, unit: "Cr" },
            { label: "DSCR", val: validation_result.computed_ratios?.dscr, unit: "x" },
            { label: "D/E Ratio", val: validation_result.computed_ratios?.debt_equity_ratio, unit: "x" },
          ].map(({ label, val, unit }) => (
            <div key={label} className="bg-gray-50 rounded-xl p-3 text-center">
              <p className="text-xs text-gray-500 mb-1">{label}</p>
              <p className="text-lg font-bold text-gray-800">
                {val != null ? `${typeof val === "number" ? val.toFixed(1) : val}${unit !== "x" ? "" : "x"}` : "N/A"}
                {val != null && unit === "Cr" ? <span className="text-xs font-normal text-gray-400"> Cr</span> : null}
              </p>
            </div>
          ))}
        </div>

        {/* Validation alerts */}
        {validation_result.gst_bank_mismatch && (
          <div className="mt-4 bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-xs text-amber-800">
            ⚠️ <strong>GST-Bank Mismatch Detected:</strong> GST declared sales are {validation_result.mismatch_percentage?.toFixed(1)}% higher than bank deposits. Possible revenue inflation.
          </div>
        )}
      </Card>

      {/* Five Cs narrative */}
      <Card>
        <h3 className="font-semibold text-gray-800 mb-4">Five Cs Assessment</h3>
        <div className="space-y-4">
          {[
            { c: "Character", text: five_cs?.character },
            { c: "Capacity", text: five_cs?.capacity },
            { c: "Capital", text: five_cs?.capital },
            { c: "Collateral", text: five_cs?.collateral },
            { c: "Conditions", text: five_cs?.conditions },
          ].map(({ c, text }) => (
            <div key={c} className="border-b border-gray-50 pb-3 last:border-0 last:pb-0">
              <p className="text-xs font-bold text-gray-500 uppercase tracking-wider mb-1">{c}</p>
              <p className="text-sm text-gray-700 leading-relaxed">{text || "N/A"}</p>
            </div>
          ))}
        </div>
      </Card>

      {/* Research findings */}
      {research_findings && (
        <Card>
          <h3 className="font-semibold text-gray-800 mb-4">🌐 Research Intelligence</h3>
          <div className="bg-gray-50 rounded-xl p-4 text-xs font-mono text-gray-700 whitespace-pre-wrap leading-relaxed">
            {research_findings.research_summary || "No research data available."}
          </div>
          {research_findings.promoter_news?.length > 0 && (
            <div className="mt-4">
              <p className="text-xs font-semibold text-gray-600 mb-2">News Articles Found:</p>
              <div className="space-y-2">
                {research_findings.promoter_news.slice(0, 4).map((n, i) => (
                  <div key={i} className="flex items-start gap-2 text-xs">
                    <Badge
                      label={n.sentiment}
                      color={n.sentiment === "negative" ? "red" : n.sentiment === "positive" ? "green" : "gray"}
                    />
                    <span className="text-gray-700">{n.title} <span className="text-gray-400">— {n.source}</span></span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      {/* Recommendation reasoning */}
      <Card>
        <h3 className="font-semibold text-gray-800 mb-4">Decision Reasoning (Explainable AI)</h3>
        <div className="space-y-2">
          {recommendation.reasoning?.map((r, i) => (
            <p key={i} className="text-sm text-gray-700 flex gap-2">
              <span className="text-gray-300">→</span>{r}
            </p>
          ))}
        </div>
        {recommendation.conditions?.length > 0 && (
          <div className="mt-4 bg-blue-50 rounded-xl p-4">
            <p className="text-xs font-bold text-blue-700 uppercase mb-2">Conditions / Covenants</p>
            {recommendation.conditions.map((c, i) => (
              <p key={i} className="text-xs text-blue-800 mb-1">• {c}</p>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

// ── Main App ──────────────────────────────────────────────────

export default function App() {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [view, setView] = useState("form");   // "form" | "result"

  const handleResult = (data) => {
    setResult(data);
    setView("result");
  };

  return (
    <div className="min-h-screen bg-gray-50 font-sans">
      {/* Top nav */}
      <nav className="bg-white border-b border-gray-100 px-6 py-4 flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-white font-bold text-sm">C</div>
          <div>
            <p className="font-bold text-gray-800 text-sm leading-tight">Credit Decisioning Engine</p>
            <p className="text-xs text-gray-400">AI-powered CAM Generator for Indian Corporate Lending</p>
          </div>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setView("form")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${view === "form" ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-600"}`}
          >
            New Analysis
          </button>
          {result && (
            <button
              onClick={() => setView("result")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${view === "result" ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-600"}`}
            >
              View Result
            </button>
          )}
        </div>
      </nav>

      {/* Main content */}
      <main className="max-w-3xl mx-auto px-4 py-8">
        {loading ? (
          <Card><Spinner /></Card>
        ) : view === "form" ? (
          <Card>
            <h1 className="text-lg font-bold text-gray-800 mb-1">Credit Analysis</h1>
            <p className="text-xs text-gray-400 mb-6">
              Upload financial documents and get a complete AI-generated Credit Appraisal Memo
            </p>
            <UploadForm onResult={handleResult} onLoading={setLoading} />
          </Card>
        ) : (
          <ResultsDashboard data={result} />
        )}
      </main>
    </div>
  );
}