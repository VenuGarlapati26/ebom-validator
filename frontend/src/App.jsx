import { useState, useEffect } from "react";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8001";

const SEVERITY_COLORS = {
  ERROR: { bg: "#fee2e2", text: "#dc2626", border: "#fca5a5", badge: "#dc2626" },
  WARNING: { bg: "#fef3c7", text: "#d97706", border: "#fcd34d", badge: "#d97706" },
  INFO: { bg: "#dbeafe", text: "#2563eb", border: "#93c5fd", badge: "#2563eb" },
};

function StatCard({ label, value, color }) {
  return (
    <div style={{
      background: "#fff", borderRadius: 12, padding: "20px 24px",
      border: "1px solid #e5e7eb", boxShadow: "0 1px 3px rgba(0,0,0,0.07)"
    }}>
      <div style={{ fontSize: 13, color: "#6b7280", fontWeight: 500, marginBottom: 6 }}>{label}</div>
      <div style={{ fontSize: 32, fontWeight: 700, color: color || "#111827" }}>{value}</div>
    </div>
  );
}

function IssueRow({ issue }) {
  const colors = SEVERITY_COLORS[issue.severity] || SEVERITY_COLORS.INFO;
  return (
    <div style={{
      background: colors.bg, border: `1px solid ${colors.border}`,
      borderRadius: 10, padding: "14px 18px", marginBottom: 10
    }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 6 }}>
        <span style={{
          background: colors.badge, color: "#fff", fontSize: 11,
          fontWeight: 700, padding: "2px 8px", borderRadius: 4
        }}>{issue.severity}</span>
        <span style={{ fontSize: 12, color: "#6b7280", fontWeight: 500 }}>{issue.issue_type}</span>
        <span style={{ fontSize: 12, color: "#374151", fontWeight: 600, marginLeft: "auto" }}>
          {issue.item_id}
        </span>
      </div>
      <div style={{ fontSize: 14, color: "#111827", fontWeight: 600, marginBottom: 4 }}>
        {issue.item_name}
      </div>
      <div style={{ fontSize: 13, color: "#374151", marginBottom: 4 }}>{issue.description}</div>
      <div style={{ fontSize: 12, color: colors.text, fontStyle: "italic" }}>
        💡 {issue.recommendation}
      </div>
    </div>
  );
}

export default function App() {
  const [itemId, setItemId] = useState("ASM-001");
  const [revision, setRevision] = useState("A");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [stats, setStats] = useState(null);
  const [activeTab, setActiveTab] = useState("validator");
  const [error, setError] = useState("");

  useEffect(() => {
    fetchHistory();
    fetchStats();
  }, []);

  async function fetchHistory() {
    try {
      const res = await fetch(`${API_BASE}/api/history`);
      const data = await res.json();
      setHistory(data.history || []);
    } catch {}
  }

  async function fetchStats() {
    try {
      const res = await fetch(`${API_BASE}/api/stats`);
      const data = await res.json();
      setStats(data);
    } catch {}
  }

  async function pollResult(jobId) {
    const maxAttempts = 20;
    for (let i = 0; i < maxAttempts; i++) {
      await new Promise(r => setTimeout(r, 800));
      try {
        const res = await fetch(`${API_BASE}/api/validate/${jobId}`);
        const data = await res.json();
        if (data.status === "COMPLETED" || data.status === "FAILED") {
          setResult(data);
          setLoading(false);
          fetchHistory();
          fetchStats();
          return;
        }
      } catch {}
    }
    setError("Validation timed out. Please try again.");
    setLoading(false);
  }

  async function handleValidate() {
    if (!itemId.trim()) { setError("Please enter an Item ID"); return; }
    setError("");
    setResult(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/validate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item_id: itemId,
          revision,
          check_orphans: true,
          check_release_states: true,
          check_missing_designs: true
        })
      });
      const data = await res.json();
      await pollResult(data.job_id);
    } catch (e) {
      setError("Could not connect to API. Make sure the backend is running.");
      setLoading(false);
    }
  }

  const tabs = ["validator", "history", "stats"];

  return (
    <div style={{ minHeight: "100vh", background: "#f9fafb", fontFamily: "'Segoe UI', sans-serif" }}>

      {/* Header */}
      <div style={{
        background: "#1e3a5f", color: "#fff", padding: "0 32px",
        display: "flex", alignItems: "center", justifyContent: "space-between",
        height: 64, boxShadow: "0 2px 8px rgba(0,0,0,0.15)"
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{
            width: 36, height: 36, background: "#3b82f6", borderRadius: 8,
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: 18, fontWeight: 700
          }}>✓</div>
          <div>
            <div style={{ fontSize: 18, fontWeight: 700 }}>EBOM Validator</div>
            <div style={{ fontSize: 11, color: "#93c5fd" }}>Teamcenter BOM Integrity Checker</div>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {tabs.map(tab => (
            <button key={tab} onClick={() => setActiveTab(tab)} style={{
              background: activeTab === tab ? "#3b82f6" : "transparent",
              color: "#fff", border: "none", padding: "8px 16px",
              borderRadius: 6, cursor: "pointer", fontSize: 13, fontWeight: 500,
              textTransform: "capitalize"
            }}>{tab}</button>
          ))}
        </div>
      </div>

      <div style={{ maxWidth: 900, margin: "0 auto", padding: "32px 24px" }}>

        {/* VALIDATOR TAB */}
        {activeTab === "validator" && (
          <>
            <div style={{ marginBottom: 24 }}>
              <h2 style={{ fontSize: 22, fontWeight: 700, color: "#111827", margin: "0 0 4px" }}>
                Validate EBOM Structure
              </h2>
              <p style={{ fontSize: 14, color: "#6b7280", margin: 0 }}>
                Enter a Teamcenter Item ID to check BOM integrity, release states, and design completeness.
              </p>
            </div>

            {/* Input Card */}
            <div style={{
              background: "#fff", borderRadius: 12, padding: 24,
              border: "1px solid #e5e7eb", boxShadow: "0 1px 3px rgba(0,0,0,0.07)",
              marginBottom: 24
            }}>
              <div style={{ display: "flex", gap: 12, alignItems: "flex-end" }}>
                <div style={{ flex: 1 }}>
                  <label style={{ fontSize: 13, fontWeight: 600, color: "#374151", display: "block", marginBottom: 6 }}>
                    Item ID *
                  </label>
                  <input
                    value={itemId}
                    onChange={e => setItemId(e.target.value)}
                    placeholder="e.g. ASM-001"
                    style={{
                      width: "100%", padding: "10px 14px", borderRadius: 8,
                      border: "1px solid #d1d5db", fontSize: 14, outline: "none",
                      boxSizing: "border-box"
                    }}
                  />
                </div>
                <div style={{ width: 100 }}>
                  <label style={{ fontSize: 13, fontWeight: 600, color: "#374151", display: "block", marginBottom: 6 }}>
                    Revision
                  </label>
                  <input
                    value={revision}
                    onChange={e => setRevision(e.target.value)}
                    placeholder="A"
                    style={{
                      width: "100%", padding: "10px 14px", borderRadius: 8,
                      border: "1px solid #d1d5db", fontSize: 14, outline: "none",
                      boxSizing: "border-box"
                    }}
                  />
                </div>
                <button
                  onClick={handleValidate}
                  disabled={loading}
                  style={{
                    background: loading ? "#9ca3af" : "#1e3a5f",
                    color: "#fff", border: "none", padding: "10px 24px",
                    borderRadius: 8, fontSize: 14, fontWeight: 600,
                    cursor: loading ? "not-allowed" : "pointer", whiteSpace: "nowrap"
                  }}
                >
                  {loading ? "⏳ Validating..." : "▶ Run Validation"}
                </button>
              </div>
              {error && (
                <div style={{ marginTop: 12, color: "#dc2626", fontSize: 13, background: "#fee2e2", padding: "8px 12px", borderRadius: 6 }}>
                  ⚠️ {error}
                </div>
              )}
            </div>

            {/* Results */}
            {result && result.status === "COMPLETED" && (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginBottom: 24 }}>
                  <StatCard label="Total Parts" value={result.total_parts} color="#111827" />
                  <StatCard label="Issues Found" value={result.issues_found} color={result.issues_found > 0 ? "#dc2626" : "#16a34a"} />
                  <StatCard label="Errors" value={result.errors} color="#dc2626" />
                  <StatCard label="Warnings" value={result.warnings} color="#d97706" />
                </div>

                <div style={{
                  background: "#fff", borderRadius: 12, padding: 24,
                  border: "1px solid #e5e7eb", boxShadow: "0 1px 3px rgba(0,0,0,0.07)"
                }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
                    <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: "#111827" }}>
                      Validation Issues — {result.item_id}
                    </h3>
                    <span style={{ fontSize: 12, color: "#6b7280" }}>
                      Completed in {result.duration_seconds}s
                    </span>
                  </div>

                  {result.issues.length === 0 ? (
                    <div style={{
                      textAlign: "center", padding: 40, color: "#16a34a",
                      background: "#f0fdf4", borderRadius: 10, border: "1px solid #bbf7d0"
                    }}>
                      <div style={{ fontSize: 32, marginBottom: 8 }}>✅</div>
                      <div style={{ fontSize: 16, fontWeight: 600 }}>No issues found</div>
                      <div style={{ fontSize: 13, color: "#6b7280" }}>BOM structure is valid</div>
                    </div>
                  ) : (
                    result.issues.map((issue, i) => <IssueRow key={i} issue={issue} />)
                  )}
                </div>
              </>
            )}
          </>
        )}

        {/* HISTORY TAB */}
        {activeTab === "history" && (
          <>
            <h2 style={{ fontSize: 22, fontWeight: 700, color: "#111827", marginBottom: 20 }}>
              Validation History
            </h2>
            <div style={{
              background: "#fff", borderRadius: 12,
              border: "1px solid #e5e7eb", overflow: "hidden"
            }}>
              <table style={{ width: "100%", borderCollapse: "collapse" }}>
                <thead>
                  <tr style={{ background: "#f9fafb" }}>
                    {["Item ID", "Timestamp", "Parts", "Issues", "Status"].map(h => (
                      <th key={h} style={{
                        padding: "12px 16px", textAlign: "left",
                        fontSize: 12, fontWeight: 600, color: "#6b7280",
                        borderBottom: "1px solid #e5e7eb"
                      }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {history.length === 0 ? (
                    <tr><td colSpan={5} style={{ padding: 40, textAlign: "center", color: "#6b7280" }}>
                      No validations run yet
                    </td></tr>
                  ) : history.map((h, i) => (
                    <tr key={i} style={{ borderBottom: "1px solid #f3f4f6" }}>
                      <td style={{ padding: "12px 16px", fontSize: 14, fontWeight: 600 }}>{h.item_id}</td>
                      <td style={{ padding: "12px 16px", fontSize: 13, color: "#6b7280" }}>
                        {new Date(h.timestamp).toLocaleString()}
                      </td>
                      <td style={{ padding: "12px 16px", fontSize: 14 }}>{h.total_parts}</td>
                      <td style={{ padding: "12px 16px", fontSize: 14, color: h.issues_found > 0 ? "#dc2626" : "#16a34a", fontWeight: 600 }}>
                        {h.issues_found}
                      </td>
                      <td style={{ padding: "12px 16px" }}>
                        <span style={{
                          background: "#dcfce7", color: "#16a34a",
                          fontSize: 11, fontWeight: 600, padding: "2px 8px", borderRadius: 4
                        }}>{h.status}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {/* STATS TAB */}
        {activeTab === "stats" && stats && (
          <>
            <h2 style={{ fontSize: 22, fontWeight: 700, color: "#111827", marginBottom: 20 }}>
              Validation Statistics
            </h2>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 20 }}>
              <StatCard label="Total Validations Run" value={stats.total_validations} />
              <StatCard label="Completed Successfully" value={stats.validations_completed} color="#16a34a" />
              <StatCard label="Total Issues Found" value={stats.total_issues_found} color="#dc2626" />
              <StatCard label="Avg Issues Per Run" value={stats.avg_issues_per_validation} color="#d97706" />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
