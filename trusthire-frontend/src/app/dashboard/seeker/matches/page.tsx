"use client";

import { useEffect, useMemo, useState } from "react";
import { ExternalLink, Sparkles, X } from "lucide-react";
import { openBackendPDF } from "@/lib/pdf";
import { EmptyState } from "@/components/ui/EmptyState";

type Band = "top" | "strong" | "moderate" | "low";

type Match = {
  id: string;
  job_id?: string;
  user_id?: string;
  title?: string;
  job_title?: string;
  role?: string;
  company_name?: string;
  company?: string;
  employment_type?: string;
  work_type?: string;
  location?: string;
  remote?: boolean;
  job?: {
    title?: string;
    company?: { name?: string };
    location?: string;
    remote?: boolean;
    employment_type?: string;
  };
  job_title_from_report?: string;
  company_name_from_report?: string;
  work_type_from_report?: string;
  final_score?: number;
  band?: Band;
  created_at?: string;
  skill_evidence?: Array<{ skill: string; rating: "strong" | "medium" | "gap" }>;
  skill_gap_roadmap?: string;
  explainability_cards?: Array<{
    skill: string;
    rating: "strong" | "medium" | "gap";
    display_text: string;
    github_link?: string | null;
  }>;
};

function scoreTone(band?: string) {
  if (band === "top") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (band === "strong") return "bg-cyan-50 text-cyan-700 border-cyan-200";
  if (band === "moderate") return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-red-50 text-red-700 border-red-200";
}

function pillTone(rating: "strong" | "medium" | "gap") {
  if (rating === "strong") return "strong";
  if (rating === "medium") return "medium";
  return "gap";
}

function getRoleTitle(match: Match): string {
  return (
    match.job_title_from_report ||
    match.title ||
    match.job_title ||
    match.role ||
    match.job?.title ||
    (match.job_id ? `Job #${String(match.job_id).slice(0, 8)}` : "Job")
  );
}

function getCompanyLabel(match: Match): string {
  return match.company_name_from_report || match.company || match.company_name || match.job?.company?.name || "Company not listed";
}

function getWorkTypeLabel(match: Match): string {
  if (match.work_type_from_report) return match.work_type_from_report;
  if (match.remote === true || match.job?.remote === true) return "Remote";
  if (match.remote === false || match.job?.remote === false) return "On-site";
  return (
    match.work_type ||
    match.employment_type ||
    match.job?.employment_type ||
    match.location ||
    match.job?.location ||
    "Work type not specified"
  );
}

export default function SeekerMatchesPage() {
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<Band | "all">("all");
  const [selectedReport, setSelectedReport] = useState<any | null>(null);
  const [reportLoadingId, setReportLoadingId] = useState<string | null>(null);

  useEffect(() => {
    const token = localStorage.getItem('th_token')
    if (!token) return
    setLoading(true)
    fetch('http://127.0.0.1:8000/api/matches', {
      headers: { 'Authorization': `Bearer ${token}` }
    })
    .then(async (r) => r.json())
    .then(async (data) => {
      if (Array.isArray(data)) {
        const sorted = [...data].sort(
          (a, b) => new Date(b?.created_at || 0).getTime() - new Date(a?.created_at || 0).getTime()
        );
        const enriched = await Promise.all(
          sorted.map(async (m: Match) => {
            try {
              const rr = await fetch(`http://127.0.0.1:8000/api/matches/${m.id}/report`, {
                headers: { Authorization: `Bearer ${token}` },
              });
              if (!rr.ok) return m;
              const report = await rr.json();
              return {
                ...m,
                job_title_from_report: report?.job_title || report?.title || "",
                company_name_from_report: report?.company_name || report?.company || "",
                work_type_from_report:
                  report?.work_type ||
                  report?.employment_type ||
                  (report?.remote === true ? "Remote" : ""),
              };
            } catch {
              return m;
            }
          })
        );
        setMatches(enriched);
      }
      setLoading(false)
    })
    .catch(() => setLoading(false))
  }, []);

  const filtered = useMemo(() => {
    if (tab === "all") return matches;
    return matches.filter((m) => m.band === tab);
  }, [tab, matches]);

  const counts = useMemo(
    () => ({
      all: matches.length,
      top: matches.filter((m) => m.band === "top").length,
      strong: matches.filter((m) => m.band === "strong").length,
      moderate: matches.filter((m) => m.band === "moderate").length,
    }),
    [matches]
  );

  return (
    <section className="page-content w-full px-4 py-6 md:px-8 md:py-8">
      <h1 className="text-2xl font-bold tracking-[-0.02em] text-gray-900">My Matches</h1>
      <p className="mt-1 text-sm text-gray-500">See where your real project evidence fits best.</p>

      <div className="mt-5 overflow-x-auto">
        <div className="band-tabs inline-flex">
          {[
            { key: "all", label: `All (${counts.all})` },
            { key: "top", label: `Top 10% (${counts.top})` },
            { key: "strong", label: `Strong (${counts.strong})` },
            { key: "moderate", label: `Moderate (${counts.moderate})` },
          ].map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key as Band | "all")}
              className={`band-tab ${tab === t.key ? "active" : ""}`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="mt-5 grid grid-cols-1 gap-4">
          <div className="skeleton h-44 w-full rounded-xl" />
          <div className="skeleton h-44 w-full rounded-xl" />
        </div>
      ) : filtered.length === 0 ? (
        <div className="card mt-5 rounded-2xl">
          <EmptyState
            icon={Sparkles}
            title="No matches yet"
            description="Sync your GitHub and toggle open to work to appear in searches."
          />
        </div>
      ) : (
        <div className="mt-5 grid grid-cols-1 gap-4">
          {filtered.map((m) => (
            <article key={m.id} className={`candidate-card band-${m.band || "moderate"} card rounded-2xl p-5`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-lg font-semibold text-gray-900">{getRoleTitle(m)}</p>
                  <p className="text-sm text-gray-500">{getCompanyLabel(m)} · {getWorkTypeLabel(m)}</p>
                </div>
                <div className="text-right">
                  <p className="font-mono text-xl font-bold text-gray-900">{Math.round(m.final_score || 0)}</p>
                  <span className={`rounded-full border px-2 py-1 text-xs font-semibold uppercase ${scoreTone(m.band)}`}>
                    {m.band || "moderate"}
                  </span>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap gap-1.5">
                {(m.skill_evidence || []).slice(0, 6).map((s, i) => {
                  const mark = s.rating === "strong" ? "✓" : s.rating === "medium" ? "~" : "✗";
                  return (
                    <span key={`${m.id}-${i}`} className={`skill-pill ${pillTone(s.rating)}`}>
                      {s.skill} {mark}
                    </span>
                  );
                })}
              </div>

              {!!m.skill_gap_roadmap && (
                <div className="mt-4 rounded-md border border-amber-200 border-l-[3px] border-l-amber-500 bg-amber-50 p-3">
                  <p className="text-sm text-amber-900">📍 To improve: {m.skill_gap_roadmap}</p>
                </div>
              )}

              <div className="mt-4 flex flex-wrap justify-end gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    await openBackendPDF(`/api/matches/${m.id}/candidate-brief/pdf`);
                  }}
                  className="btn-ghost inline-flex h-9 items-center rounded-md border border-teal-200 px-3 text-xs font-semibold text-teal-700"
                >
                  📄 Download Interview Prep Guide
                </button>
                <button
                  onClick={async () => {
                    const token = localStorage.getItem('th_token')
                    const res = await fetch(`http://127.0.0.1:8000/api/matches/${m.id}/report`, {
                      headers: { 'Authorization': `Bearer ${token}` }
                    })
                    const data = await res.json()
                    console.log('Match report:', data)
                    if (data.candidate_brief_url) {
                      const { openBackendPDF } = await import('@/lib/pdf')
                      openBackendPDF(data.candidate_brief_url)
                    }
                  }}
                  className="btn-ghost inline-flex h-9 items-center rounded-md px-4 text-sm font-semibold"
                >
                  {reportLoadingId === m.id ? "Loading..." : "View full report →"}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <SeekerReportPanel open={!!selectedReport} report={selectedReport} onClose={() => setSelectedReport(null)} />
    </section>
  );
}

function SeekerReportPanel({
  open,
  report,
  onClose,
}: {
  open: boolean;
  report: any;
  onClose: () => void;
}) {
  if (!open || !report) return null;

  return (
    <>
      <button type="button" className="fixed inset-0 z-[70] bg-black/20" onClick={onClose} aria-label="Close report panel" />
      <aside className="fixed right-0 top-0 z-[80] h-screen w-full animate-slide-in-right border-l border-[var(--border-default)] bg-white shadow-lg md:w-[520px]">
        <div className="flex h-full flex-col overflow-y-auto">
          <div className="border-b border-gray-100 p-5">
            <div className="mb-3 flex items-start justify-between">
              <div>
                <p className="text-xl font-bold tracking-[-0.02em] text-gray-900">{report.name}</p>
                <p className="mt-1 text-sm text-gray-500">{report.role}</p>
              </div>
              <button
                onClick={onClose}
                className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-gray-200 text-gray-500 transition-colors hover:bg-gray-50"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-sm">
              <p className="text-gray-500">Overall score</p>
              <p className="font-semibold text-gray-900">{Math.round(report.overall_score || 0)} / 100</p>
              <p className="text-gray-500">Final score</p>
              <p className="font-semibold text-gray-900">{Math.round(report.final_score || 0)} / 100</p>
              <p className="text-gray-500">Recommendation</p>
              <p className="font-semibold capitalize text-gray-900">{report.hire_recommendation || "—"}</p>
            </div>
          </div>

          <div className="space-y-4 p-5">
            <section>
              <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-gray-400">Skill evidence</h3>
              <div className="space-y-2">
                {(report.skill_evidence || []).map((item: any, i: number) => (
                  <article key={`${item.skill}-${i}`} className="rounded-md border border-gray-200 bg-white p-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-gray-900">{item.skill}</p>
                      <span className="rounded border border-gray-200 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-gray-700">
                        {item.rating}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-gray-500">{item.evidence || "Evidence available in full profile context."}</p>
                  </article>
                ))}
              </div>
            </section>

            {!!report.skill_gap_roadmap && (
              <section className="rounded-md border border-amber-200 border-l-[3px] border-l-amber-500 bg-amber-50 p-3">
                <p className="text-sm text-amber-900">📍 {report.skill_gap_roadmap}</p>
              </section>
            )}

            {!!report.explainability_cards?.length && (
              <section>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-gray-400">Explainability</h3>
                <div className="space-y-2">
                  {report.explainability_cards.map((card: any, i: number) => (
                    <article key={`${card.skill}-${i}`} className="rounded-md border border-gray-200 p-3">
                      <p className="text-sm font-semibold text-gray-900">{card.skill}</p>
                      <p className="mt-1 text-xs text-gray-500">{card.display_text}</p>
                      {card.github_link && (
                        <a
                          href={card.github_link}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-teal-600 hover:text-teal-700"
                        >
                          GitHub evidence
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </article>
                  ))}
                </div>
              </section>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
