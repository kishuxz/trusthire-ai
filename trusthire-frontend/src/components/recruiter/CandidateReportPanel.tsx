"use client";

import { useEffect, useState } from "react";
import { openBackendPDF } from "@/lib/pdf";

type CandidateReportPanelProps = {
  isOpen: boolean;
  matchId: string | null;
  onClose: () => void;
  onInterview?: (matchId: string) => void;
  onReject?: (matchId: string) => void;
};

export function CandidateReportPanel({
  isOpen,
  matchId,
  onClose,
  onInterview,
  onReject,
}: CandidateReportPanelProps) {
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState<any>(null);

  useEffect(() => {
    if (!matchId || !isOpen) return;
    const token = localStorage.getItem("th_token");
    const base = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
    console.log("Fetching report for matchId:", matchId);
    setLoading(true);
    fetch(`${base}/api/matches/${matchId}/report`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => r.json())
      .then((data) => {
        const normalized = data?.report || data?.data || data;
        console.log("Report data:", normalized);
        setReport(normalized);
        setLoading(false);
      })
      .catch((e) => {
        console.error("Report error:", e);
        setLoading(false);
      });
  }, [matchId, isOpen]);

  const recruiterBriefPath =
    report?.recruiter_brief_url || (matchId ? `/api/matches/${matchId}/recruiter-brief/pdf` : null);
  const candidateBriefPath =
    report?.candidate_brief_url || (matchId ? `/api/matches/${matchId}/candidate-brief/pdf` : null);

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 50,
        display: isOpen ? "block" : "none",
      }}
    >
      <div
        style={{ position: "absolute", inset: 0, background: "rgba(0,0,0,0.2)" }}
        onClick={onClose}
      />
      <div
        style={{
          position: "absolute",
          right: 0,
          top: 0,
          bottom: 0,
          width: "520px",
          maxWidth: "100vw",
          background: "white",
          overflowY: "auto",
          transform: isOpen ? "translateX(0)" : "translateX(100%)",
          transition: "transform 300ms ease",
          borderLeft: "1px solid #e8f4f7",
        }}
      >
        {loading && <div style={{ padding: "40px", textAlign: "center" }}>Loading...</div>}

        {report && !loading && (
          <div>
            <div
              style={{
                position: "sticky",
                top: 0,
                background: "white",
                borderBottom: "1px solid #e8f4f7",
                padding: "20px 24px",
                zIndex: 10,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <div>
                  <div style={{ fontSize: "18px", fontWeight: 700 }}>{report.candidate_name || report.name || "Candidate"}</div>
                  <div style={{ fontSize: "13px", color: "#64748b", fontStyle: "italic", marginTop: 4 }}>
                    {report.hire_recommendation}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <div
                    style={{
                      fontFamily: "DM Mono,monospace",
                      fontSize: "22px",
                      fontWeight: 500,
                      color:
                        report.band === "top"
                          ? "#059669"
                          : report.band === "strong"
                            ? "#0891b2"
                            : report.band === "moderate"
                              ? "#d97706"
                              : "#dc2626",
                    }}
                  >
                    {report.final_score}
                  </div>
                  <button
                    onClick={onClose}
                    style={{
                      width: 32,
                      height: 32,
                      borderRadius: "50%",
                      border: "1px solid #e2e8f0",
                      background: "white",
                      cursor: "pointer",
                      fontSize: 16,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    ×
                  </button>
                </div>
              </div>
              <div style={{ marginTop: 12, height: 4, background: "#f1f5f9", borderRadius: 99 }}>
                <div
                  style={{
                    height: "100%",
                    borderRadius: 99,
                    background: "linear-gradient(90deg,#0891b2,#06b6d4)",
                    width: `${Math.max(0, Math.min(100, Number(report.final_score || 0)))}%`,
                    transition: "width 0.5s ease",
                  }}
                />
              </div>
            </div>

            <div style={{ padding: "24px" }}>
              <div style={{ display: "flex", gap: 8, marginBottom: 24 }}>
                {[`Overall: ${report.overall_score ?? 0}`, `Bias: -${report.bias_penalty ?? 0}pts`, `Final: ${report.final_score ?? 0}`].map(
                  (t) => (
                    <div
                      key={t}
                      style={{
                        background: "#f8fafc",
                        borderRadius: 8,
                        padding: "8px 12px",
                        fontSize: 12,
                        fontWeight: 600,
                        color: "#64748b",
                        flex: 1,
                        textAlign: "center",
                      }}
                    >
                      {t}
                    </div>
                  )
                )}
              </div>

              <div
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                  color: "#94a3b8",
                  marginBottom: 12,
                }}
              >
                Skill Evidence
              </div>
              {(report.skill_evidence || []).map((s: any, i: number) => (
                <div
                  key={i}
                  style={{
                    borderLeft: `3px solid ${s.rating === "strong" ? "#0891b2" : s.rating === "medium" ? "#d97706" : "#dc2626"}`,
                    paddingLeft: 12,
                    marginBottom: 12,
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontSize: 13, fontWeight: 600 }}>{s.skill}</span>
                    <span
                      style={{
                        fontSize: 10,
                        fontWeight: 700,
                        padding: "2px 7px",
                        borderRadius: 4,
                        background: s.rating === "strong" ? "#ecfdf5" : s.rating === "medium" ? "#fffbeb" : "#fef2f2",
                        color: s.rating === "strong" ? "#047857" : s.rating === "medium" ? "#92400e" : "#b91c1c",
                      }}
                    >
                      {String(s.rating || "").toUpperCase()}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "#64748b", fontStyle: "italic", marginTop: 2 }}>{s.evidence}</div>
                </div>
              ))}

              {report.gaps?.length > 0 && (
                <div style={{ marginBottom: 24 }}>
                  <div
                    style={{
                      fontSize: 11,
                      fontWeight: 700,
                      letterSpacing: "0.08em",
                      textTransform: "uppercase",
                      color: "#dc2626",
                      marginBottom: 8,
                    }}
                  >
                    Skill Gaps
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                    {report.gaps.map((g: string) => (
                      <span
                        key={g}
                        style={{
                          background: "#fef2f2",
                          color: "#b91c1c",
                          border: "1px solid #fecaca",
                          borderRadius: 6,
                          padding: "3px 9px",
                          fontSize: 12,
                          fontWeight: 600,
                        }}
                      >
                        {g} ✗
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {report.skill_gap_roadmap && (
                <div
                  style={{
                    borderLeft: "3px solid #d97706",
                    paddingLeft: 14,
                    marginBottom: 24,
                    background: "#fffbeb",
                    borderRadius: "0 8px 8px 0",
                    padding: "12px 14px",
                  }}
                >
                  <div style={{ fontSize: 11, fontWeight: 700, color: "#92400e", marginBottom: 6 }}>IMPROVEMENT ROADMAP</div>
                  <div style={{ fontSize: 13, color: "#78350f", lineHeight: 1.6 }}>{report.skill_gap_roadmap}</div>
                </div>
              )}

              {report.suggested_interview_questions?.length > 0 && (
                <div style={{ marginBottom: 24 }}>
                  <div
                    style={{
                      fontSize: 11,
                      fontWeight: 700,
                      letterSpacing: "0.08em",
                      textTransform: "uppercase",
                      color: "#94a3b8",
                      marginBottom: 8,
                    }}
                  >
                    Things to Ask
                  </div>
                  {report.suggested_interview_questions.map((q: string, i: number) => (
                    <div
                      key={i}
                      style={{
                        background: "#f8fafc",
                        borderRadius: 8,
                        padding: "10px 14px",
                        fontSize: 13,
                        color: "#374151",
                        marginBottom: 8,
                        lineHeight: 1.5,
                      }}
                    >
                      • {q}
                    </div>
                  ))}
                </div>
              )}

              <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 80 }}>
                <button
                  onClick={() => recruiterBriefPath && openBackendPDF(recruiterBriefPath)}
                  style={{
                    width: "100%",
                    padding: "12px",
                    borderRadius: 10,
                    border: "1px solid #0891b2",
                    background: "white",
                    color: "#0891b2",
                    fontWeight: 700,
                    fontSize: 13,
                    cursor: "pointer",
                  }}
                >
                  📄 View Recruiter Brief PDF
                </button>
                <button
                  onClick={() => candidateBriefPath && openBackendPDF(candidateBriefPath)}
                  style={{
                    width: "100%",
                    padding: "12px",
                    borderRadius: 10,
                    border: "1px solid #e2e8f0",
                    background: "white",
                    color: "#64748b",
                    fontWeight: 600,
                    fontSize: 13,
                    cursor: "pointer",
                  }}
                >
                  📋 Candidate Interview Prep Guide
                </button>
              </div>
            </div>

            <div
              style={{
                position: "sticky",
                bottom: 0,
                background: "white",
                borderTop: "1px solid #e8f4f7",
                padding: "16px 24px",
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <button
                onClick={() => matchId && onInterview?.(matchId)}
                style={{
                  width: "100%",
                  padding: "14px",
                  borderRadius: 10,
                  border: "none",
                  background: "#0891b2",
                  color: "white",
                  fontWeight: 700,
                  fontSize: 14,
                  cursor: "pointer",
                }}
              >
                Move to Interview →
              </button>
              <button
                onClick={() => matchId && onReject?.(matchId)}
                style={{
                  width: "100%",
                  padding: "10px",
                  borderRadius: 10,
                  border: "1px solid #e2e8f0",
                  background: "white",
                  color: "#94a3b8",
                  fontWeight: 600,
                  fontSize: 13,
                  cursor: "pointer",
                }}
              >
                Reject
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
