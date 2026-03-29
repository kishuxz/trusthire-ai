"use client";

import { ExternalLink, Github, Globe } from "lucide-react";

type Band = "top" | "strong" | "moderate" | "low";
type BiasRisk = "low" | "medium" | "high";

export interface CandidateCardProps {
  match: any;
  profile?: {
    name?: string;
    headline?: string;
    github_url?: string;
    portfolio_url?: string;
  };
  onViewReport: (matchId: string) => void;
  onInterview: (matchId: string) => void;
  onReject: (matchId: string) => void;
}

const bandConfig: Record<Band, { bg: string; text: string; label: string }> = {
  top: { bg: "#ecfdf5", text: "#059669", label: "Top 10%" },
  strong: { bg: "#ecfeff", text: "#0891b2", label: "Strong" },
  moderate: { bg: "#fffbeb", text: "#d97706", label: "Moderate" },
  low: { bg: "#fef2f2", text: "#dc2626", label: "Low" },
};

function getInitials(name: string) {
  return name
    .split(" ")
    .map((n) => n[0] || "")
    .join("")
    .toUpperCase()
    .slice(0, 2);
}

function pillTone(rating: "strong" | "medium" | "gap") {
  if (rating === "strong") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (rating === "medium") return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-red-50 text-red-700 border-red-200";
}

function biasTone(risk: BiasRisk) {
  if (risk === "high") return { dot: "bg-red-500", text: "text-red-700", label: "High bias" };
  if (risk === "medium") return { dot: "bg-amber-500", text: "text-amber-700", label: "Medium bias" };
  return { dot: "bg-emerald-500", text: "text-emerald-700", label: "Low bias" };
}

export function CandidateCard({ match, profile, onViewReport, onInterview, onReject }: CandidateCardProps) {
  const band: Band = ["top", "strong", "moderate", "low"].includes(String(match.band))
    ? (match.band as Band)
    : "moderate";
  const conf = bandConfig[band];
  const name = match.candidate_name || match.name || profile?.name || "Candidate";
  const headline = match.candidate_headline || match.candidate_email || profile?.headline || "GitHub profile available";
  const githubUrl = match.github_url || profile?.github_url;
  const portfolioUrl = match.portfolio_url || profile?.portfolio_url;
  const matchId = match.id || match.match_id;
  const skills: Array<{ skill?: string; rating?: "strong" | "medium" | "gap" }> = (match.skill_evidence || []).slice(0, 6);
  const extraCount = Math.max((match.skill_evidence || []).length - 6, 0);
  const bias = biasTone(match.bias_risk || "low");

  return (
    <article className={`candidate-card band-${band} card rounded-2xl p-5`}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="avatar avatar-teal inline-flex h-11 w-11 items-center justify-center text-sm">
            {getInitials(name)}
          </div>
          <div>
            <p className="text-[15px] font-semibold text-gray-900">{name}</p>
            <p className="text-xs text-gray-400">{headline}</p>
            {githubUrl && (
              <a
                href={githubUrl}
                target="_blank"
                rel="noreferrer"
                className="mt-1 inline-flex items-center gap-1 text-xs text-teal-600 hover:text-teal-700"
              >
                {githubUrl}
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </div>

        <div className="text-right">
          <div className="score-badge inline-flex h-11 w-11 items-center justify-center rounded-lg font-mono text-xl font-bold" style={{ backgroundColor: conf.bg, color: conf.text }}>
            {Math.round(match.final_score || 0)}
          </div>
          <p className="mt-1 text-[10px] font-bold uppercase tracking-wide" style={{ color: conf.text }}>
            {conf.label}
          </p>
        </div>
      </div>

      <div className="mb-4 border-t border-gray-100 pt-3">
        <p className="section-label !mb-2 !text-[10px]">Evidence</p>
        <div className="flex flex-wrap gap-1.5">
          {skills.map((s: { skill?: string; rating?: "strong" | "medium" | "gap" }, i: number) => {
            const mark = s.rating === "strong" ? "✓" : s.rating === "medium" ? "~" : "✗";
            return (
              <span
                key={`${match.id}-${s.skill}-${i}`}
                className={`skill-pill transition-transform hover:scale-105 ${s.rating}`}
              >
                {s.skill} {mark}
              </span>
            );
          })}
          {extraCount > 0 && <span className="rounded px-2 py-1 text-xs font-semibold text-gray-500">+ {extraCount} more</span>}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className={`inline-flex items-center gap-1.5 text-xs ${bias.text}`}>
          <span className={`h-2 w-2 rounded-full ${bias.dot}`} />
          {bias.label}
        </p>

        <div className="flex items-center gap-2">
          {githubUrl && (
            <a
              href={githubUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-gray-200 text-gray-500 transition-all hover:bg-gray-50 hover:text-gray-700"
              aria-label="GitHub profile"
            >
              <Github className="h-3.5 w-3.5" />
            </a>
          )}
          {portfolioUrl && (
            <a
              href={portfolioUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-gray-200 text-gray-500 transition-all hover:bg-gray-50 hover:text-gray-700"
              aria-label="Portfolio"
            >
              <Globe className="h-3.5 w-3.5" />
            </a>
          )}
          <button
            onClick={() => matchId && onViewReport(matchId)}
            className="inline-flex h-8 items-center rounded-md border border-gray-200 px-2.5 text-xs font-medium text-gray-600 transition-all hover:bg-gray-50 active:scale-[0.97]"
          >
            View report
          </button>
          <button
            onClick={() => matchId && onInterview(matchId)}
            className="inline-flex h-8 items-center rounded-md bg-teal-500 px-2.5 text-xs font-semibold text-white transition-all hover:bg-teal-600 active:scale-[0.97]"
          >
            Move to interview →
          </button>
          <button
            onClick={() => matchId && onReject(matchId)}
            className="inline-flex h-8 items-center rounded-md border border-red-200 px-2.5 text-xs font-medium text-red-600 transition-all hover:bg-red-50 active:scale-[0.97]"
          >
            Reject
          </button>
        </div>
      </div>
    </article>
  );
}
