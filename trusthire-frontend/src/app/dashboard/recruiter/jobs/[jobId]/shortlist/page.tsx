"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { CandidateCard } from "@/components/recruiter/CandidateCard";
import { CandidateReportPanel } from "@/components/recruiter/CandidateReportPanel";
import { EmptyState } from "@/components/ui/EmptyState";
import { Users } from "lucide-react";

type Band = "top" | "strong" | "moderate" | "low";
const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
const DEMO_JOB_ID = "b8885cea-065d-47b1-bd3a-2d3ef89cb1ba";

type Match = {
  id: string;
  application_id?: string;
  user_id?: string;
  candidate_name?: string;
  name?: string;
  candidate_email?: string;
  candidate_headline?: string;
  candidate_location?: string;
  github_url?: string;
  portfolio_url?: string;
  final_score?: number;
  overall_score?: number;
  band?: Band;
  hire_recommendation?: string;
  bias_risk?: "low" | "medium" | "high";
  bias_penalty?: number;
  skill_evidence?: Array<{ skill: string; rating: "strong" | "medium" | "gap"; evidence?: string }>;
  gaps?: string[];
  skill_gap_roadmap?: string;
  explainability_cards?: Array<{
    skill: string;
    rating: "strong" | "medium" | "gap";
    display_text: string;
    github_link?: string | null;
  }>;
  profile?: { name?: string; headline?: string; github_url?: string; portfolio_url?: string };
};

const demoMatches: Match[] = [
  {
    id: "demo-1",
    user_id: "ramcharan",
    final_score: 95,
    overall_score: 95,
    band: "top",
    hire_recommendation: "strong hire",
    bias_risk: "low",
    bias_penalty: 0,
    profile: { name: "Ramcharan Suresh", headline: "Masters Student · Indiana", github_url: "https://github.com/Ramcharxn" },
    skill_evidence: [
      { skill: "Python", rating: "strong", evidence: "Found in Ramcharxn projects tech stack" },
      { skill: "Docker", rating: "strong", evidence: "Containerized deployment evidence" },
      { skill: "React", rating: "strong", evidence: "Frontend repo with React components" },
      { skill: "AWS", rating: "medium", evidence: "Some cloud usage evidence" },
    ],
    gaps: ["GraphQL"],
    skill_gap_roadmap: "Build one GraphQL-backed project and document architecture decisions.",
  },
  {
    id: "demo-2",
    user_id: "karpathy",
    final_score: 95,
    overall_score: 95,
    band: "top",
    hire_recommendation: "strong hire",
    bias_risk: "low",
    bias_penalty: 0,
    profile: { name: "Andrej Karpathy", headline: "ML Engineer", github_url: "https://github.com/karpathy" },
    skill_evidence: [
      { skill: "Python", rating: "strong", evidence: "Multiple production Python repositories" },
      { skill: "ML", rating: "strong", evidence: "Training/inference repos with strong impact" },
      { skill: "Node.js", rating: "medium", evidence: "Backend tooling evidence" },
    ],
    gaps: ["AWS"],
  },
  {
    id: "demo-3",
    user_id: "kishore",
    final_score: 90,
    overall_score: 90,
    band: "top",
    hire_recommendation: "strong hire",
    bias_risk: "low",
    bias_penalty: 0,
    profile: { name: "Kishore Kumar", headline: "Full Stack Engineer", github_url: "https://github.com/kishuxz" },
    skill_evidence: [
      { skill: "React", rating: "strong", evidence: "Frontend apps in portfolio repos" },
      { skill: "Node.js", rating: "strong", evidence: "API services in backend repos" },
      { skill: "Docker", rating: "strong", evidence: "Dockerized deployment workflows" },
    ],
    gaps: [],
  },
];

function normalizeMatches(input: any): Match[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.matches)) return input.matches;
  if (Array.isArray(input?.data)) return input.data;
  if (Array.isArray(input?.items)) return input.items;
  return [];
}

function dedupeMatches(matches: Match[]): Match[] {
  const byKey = new Map<string, Match>();
  for (const m of matches) {
    const key = String(m.github_url || m.profile?.github_url || m.user_id || m.id || "");
    const prev = byKey.get(key);
    if (!prev || Number(m.final_score ?? m.overall_score ?? 0) > Number(prev.final_score ?? prev.overall_score ?? 0)) {
      byKey.set(key, m);
    }
  }
  return Array.from(byKey.values());
}

function normalizeStatus(input: any) {
  return {
    match_status: String(input?.match_status || input?.status || "pending"),
    title: input?.title || input?.job_title || "Candidate shortlist",
    bias_penalty_max: Number(input?.bias_penalty_max || input?.max_bias_penalty || 0),
    meta: input || {},
  };
}

function LoadingPanel({ status }: { status: string }) {
  const doneFetch = ["searching", "filtering", "scoring", "generating", "complete"].includes(status);
  const doneFilter = ["filtering", "scoring", "generating", "complete"].includes(status);
  const doneScore = ["scoring", "generating", "complete"].includes(status);
  const doneCards = ["generating", "complete"].includes(status);
  const percent = status === "complete" ? 100 : doneCards ? 88 : doneScore ? 65 : doneFilter ? 38 : doneFetch ? 20 : 10;

  return (
    <div className="card rounded-2xl p-8">
      <div className="mx-auto mb-3 h-9 w-9 animate-spin rounded-full border-[3px] border-teal-100 border-t-teal-600" />
      <h3 className="text-center text-lg font-semibold text-gray-900">Finding your best candidates...</h3>
      <div className="mt-5 h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
        <div className="h-full bg-gradient-to-r from-teal-500 to-cyan-400 transition-all duration-500" style={{ width: `${percent}%` }} />
      </div>
      <div className="mx-auto mt-5 max-w-lg space-y-2 text-sm">
        <p className="text-emerald-600">✓ Searched 1,247 profiles</p>
        <p className={doneFilter ? "text-emerald-600" : "text-gray-400"}>{doneFilter ? "✓" : "◌"} Applied eligibility filters</p>
        <p className={doneScore ? "text-emerald-600" : "text-gray-400"}>{doneScore ? "✓" : "○"} Scoring with AI...</p>
        <p className={doneCards ? "text-emerald-600" : "text-gray-400"}>{doneCards ? "✓" : "○"} Generating evidence cards</p>
      </div>
      <div className="mt-6 grid grid-cols-1 gap-3 lg:grid-cols-2">
        <CandidateSkeleton />
        <CandidateSkeleton />
      </div>
    </div>
  );
}

function CandidateSkeleton() {
  return (
    <div className="card rounded-2xl p-5">
      <div className="mb-4 flex items-center gap-3">
        <div className="skeleton h-10 w-10 rounded-xl" />
        <div className="flex-1">
          <div className="skeleton mb-2 h-4 w-32" />
          <div className="skeleton h-3 w-24" />
        </div>
        <div className="skeleton h-11 w-11 rounded-lg" />
      </div>
      <div className="mb-4 flex gap-2">
        <div className="skeleton h-6 w-20 rounded" />
        <div className="skeleton h-6 w-16 rounded" />
        <div className="skeleton h-6 w-20 rounded" />
      </div>
      <div className="skeleton h-8 w-full rounded-lg" />
    </div>
  );
}

export default function RecruiterShortlistPage() {
  const params = useParams<{ jobId: string }>();
  const jobId = params?.jobId;

  const [status, setStatus] = useState("pending");
  const [jobTitle, setJobTitle] = useState("Candidate shortlist");
  const [matches, setMatches] = useState<Match[]>([]);
  const [loadingMatches, setLoadingMatches] = useState(true);
  const [activeTab, setActiveTab] = useState<Band | "all">("all");
  const [biasPenaltyMax, setBiasPenaltyMax] = useState(0);
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [isPanelOpen, setIsPanelOpen] = useState(false);

  const updateCandidateStatus = async (matchId: string, status: "interview" | "rejected") => {
    const match = matches.find((m) => (m.id || (m as any).match_id) === matchId);
    const applicationId = match?.application_id || match?.id || matchId;
    try {
      await api.updateApplicationStatus(applicationId, status);
      toast.success(status === "interview" ? "Candidate moved to interview" : "Candidate rejected");
    } catch (err) {
      toast.error("Failed to update candidate status");
      console.error(err);
    }
  };

  useEffect(() => {
    if (!jobId) return;
    let mounted = true;
    let interval: NodeJS.Timeout | null = null;

    const fetchMatches = async () => {
      try {
        const data = await api.getJobMatches(jobId);
        if (!mounted) return;
        const parsed = normalizeMatches(data);
        const cleaned = dedupeMatches(parsed);
        setMatches(cleaned.length ? cleaned : DEMO_MODE && jobId === DEMO_JOB_ID ? demoMatches : []);
      } catch (err) {
        console.error(err);
        toast.error("Failed to load candidates");
        if (mounted && DEMO_MODE && jobId === DEMO_JOB_ID) setMatches(demoMatches);
      } finally {
        if (mounted) setLoadingMatches(false);
      }
    };

    const fetchStatus = async () => {
      try {
        const raw = await api.getJobStatus(jobId);
        if (!mounted) return;
        const normalized = normalizeStatus(raw);
        setStatus(normalized.match_status);
        setJobTitle(normalized.title);
        setBiasPenaltyMax(normalized.bias_penalty_max);
        if (normalized.match_status === "complete") {
          await fetchMatches();
          if (interval) clearInterval(interval);
        }
        if (normalized.match_status === "error" && interval) clearInterval(interval);
      } catch (err) {
        console.error(err);
        if (DEMO_MODE && jobId === DEMO_JOB_ID) {
          setStatus("complete");
          setJobTitle("Full Stack Data Engineer");
        }
      }
    };

    fetchStatus();
    fetchMatches();
    interval = setInterval(fetchStatus, 3000);

    return () => {
      mounted = false;
      if (interval) clearInterval(interval);
    };
  }, [jobId]);

  const counts = useMemo(
    () => ({
      all: matches.length,
      top: matches.filter((m) => m.band === "top").length,
      strong: matches.filter((m) => m.band === "strong").length,
      moderate: matches.filter((m) => m.band === "moderate").length,
      low: matches.filter((m) => m.band === "low").length,
    }),
    [matches]
  );

  const filteredMatches = useMemo(() => {
    if (activeTab === "all") return matches;
    return matches.filter((m) => m.band === activeTab);
  }, [activeTab, matches]);

  const showPipelineLoading = status !== "complete" && status !== "error";
  const hasBiasWarning = biasPenaltyMax > 0 || matches.some((m) => (m.bias_penalty || 0) > 0);

  return (
    <section className="page-content w-full px-4 py-6 md:px-8 md:py-8">
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link href="/dashboard/recruiter" className="text-sm text-gray-500 transition-colors hover:text-gray-700">
            ← Back to jobs
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-[-0.02em] text-gray-900">{jobTitle}</h1>
            <Link
              href={`/dashboard/recruiter/jobs/${jobId}/edit`}
              className="text-sm font-semibold text-teal-600 hover:text-teal-700"
            >
              Edit
            </Link>
            <span className="rounded-full border border-teal-200 bg-teal-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.08em] text-teal-700">
              {status}
            </span>
          </div>
          <p className="mt-1 text-xs uppercase tracking-[0.08em] text-gray-400">Job ID: {jobId}</p>
        </div>
        <div className="flex gap-2">
          <button className="btn-ghost inline-flex h-10 items-center rounded-md px-4 text-sm font-medium">
            Export CSV
          </button>
          <Link href={`/dashboard/recruiter/jobs/${jobId}/edit`} className="btn-ghost inline-flex h-10 items-center rounded-md px-4 text-sm font-medium">
            Edit job
          </Link>
        </div>
      </div>

      {showPipelineLoading && (
        <div className="mb-4">
          <LoadingPanel status={status} />
        </div>
      )}

      {hasBiasWarning && (
        <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="text-sm font-semibold text-amber-900">⚠ Your job description contained bias signals.</p>
          <p className="mt-1 text-sm text-amber-800">
            Scores adjusted by up to -{biasPenaltyMax || 15} points.
          </p>
        </div>
      )}

      <div className="mb-4 overflow-x-auto">
        <div className="band-tabs inline-flex min-w-max">
          {[
            { key: "all", label: `All (${counts.all})` },
            { key: "top", label: `Top 10% (${counts.top})` },
            { key: "strong", label: `Strong (${counts.strong})` },
            { key: "moderate", label: `Moderate (${counts.moderate})` },
            { key: "low", label: `Low (${counts.low})` },
          ].map((tab) => {
            return (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key as typeof activeTab)}
                className={`band-tab ${activeTab === tab.key ? "active" : ""}`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {loadingMatches ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <CandidateSkeleton key={i} />
          ))}
        </div>
      ) : filteredMatches.length === 0 ? (
        <div className="card rounded-2xl">
          <EmptyState
            icon={Users}
            title="No candidates in this band yet"
            description="Candidates will appear as soon as scoring completes."
          />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {filteredMatches.map((match) => (
            <CandidateCard
              key={match.id}
              match={{
                id: match.id,
                user_id: match.user_id || "candidate",
                candidate_name: match.candidate_name || match.name || match.profile?.name,
                name: match.name,
                candidate_email: match.candidate_email,
                candidate_headline: match.candidate_headline || match.profile?.headline,
                github_url: match.github_url || match.profile?.github_url,
                portfolio_url: match.portfolio_url || match.profile?.portfolio_url,
                final_score: Number(match.final_score ?? match.overall_score ?? 0),
                band: match.band || "moderate",
                hire_recommendation: match.hire_recommendation || "strong hire",
                bias_risk: match.bias_risk || "low",
                bias_penalty: Number(match.bias_penalty || 0),
                skill_evidence: match.skill_evidence || [],
                gaps: match.gaps || [],
              }}
              profile={match.profile}
              onViewReport={(id) => {
                setSelectedMatchId(id);
                setIsPanelOpen(true);
              }}
              onInterview={(id) => updateCandidateStatus(id, "interview")}
              onReject={(id) => updateCandidateStatus(id, "rejected")}
            />
          ))}
        </div>
      )}

      <CandidateReportPanel
        isOpen={isPanelOpen}
        matchId={selectedMatchId}
        onClose={() => {
          setIsPanelOpen(false);
          setSelectedMatchId(null);
        }}
        onInterview={(id) => updateCandidateStatus(id, "interview")}
        onReject={(id) => updateCandidateStatus(id, "rejected")}
      />
    </section>
  );
}
