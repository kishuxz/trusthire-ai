"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { CandidateCard } from "@/components/recruiter/CandidateCard";
import { CandidateReportPanel } from "@/components/recruiter/CandidateReportPanel";
import { EmptyState } from "@/components/ui/EmptyState";
import { Users } from "lucide-react";

type Job = { id: string; title?: string; status?: string; match_status?: string; created_at?: string };
type Band = "top" | "strong" | "moderate" | "low";
const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
const DEMO_JOB_ID = "b8885cea-065d-47b1-bd3a-2d3ef89cb1ba";

type Match = {
  id: string;
  application_id?: string;
  job_id?: string;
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

function normalizeJobs(input: any): Job[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.jobs)) return input.jobs;
  if (Array.isArray(input?.data)) return input.data;
  if (Array.isArray(input?.items)) return input.items;
  return [];
}

function normalizeMatches(input: any): Match[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.matches)) return input.matches;
  if (Array.isArray(input?.data)) return input.data;
  if (Array.isArray(input?.items)) return input.items;
  return [];
}

export default function RecruiterCandidatesPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<Band | "all">("all");
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);
  const [isPanelOpen, setIsPanelOpen] = useState(false);

  useEffect(() => {
    let mounted = true;
    async function loadJobs() {
      setLoading(true);
      try {
        const res = await api.listJobs();
        const parsed = normalizeJobs(res);
        const filtered = DEMO_MODE ? parsed : parsed.filter((j) => j.id !== DEMO_JOB_ID);
        filtered.sort((a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime());
        if (!mounted) return;
        setJobs(filtered);
        if (filtered[0]?.id) setSelectedJobId(filtered[0].id);
      } catch (err) {
        toast.error("Failed to load jobs");
        console.error(err);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    loadJobs();
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedJobId) return;
    let mounted = true;
    async function loadMatches() {
      setLoading(true);
      try {
        const res = await api.getJobMatches(selectedJobId);
        if (!mounted) return;
        setMatches(normalizeMatches(res));
      } catch (err) {
        toast.error("Failed to load candidates");
        console.error(err);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    loadMatches();
    return () => {
      mounted = false;
    };
  }, [selectedJobId]);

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
      low: matches.filter((m) => m.band === "low").length,
    }),
    [matches]
  );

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

  return (
    <section className="page-content w-full px-4 py-6 md:px-8 md:py-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-[-0.02em] text-gray-900">Candidates</h1>
          <p className="mt-1 text-sm text-gray-500">Review, compare, and move candidates through your pipeline.</p>
        </div>
        <Link
          href={selectedJobId ? `/dashboard/recruiter/jobs/${selectedJobId}/shortlist` : "/dashboard/recruiter"}
          className="inline-flex h-10 items-center rounded-md border border-gray-200 px-4 text-sm font-semibold text-gray-700 transition-all hover:bg-gray-50 active:scale-[0.97]"
        >
          Open shortlist →
        </Link>
      </div>

      <div className="card mb-4 rounded-2xl p-4">
        <label className="mb-1.5 block text-sm font-medium text-gray-700">Job</label>
        <select
          value={selectedJobId}
          onChange={(e) => setSelectedJobId(e.target.value)}
          className="h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100 md:max-w-md"
        >
          <option value="">Select job</option>
          {jobs.map((job) => (
            <option key={job.id} value={job.id}>
              {(job.title || "Untitled Job") + ` • ${(job.match_status || job.status || "pending").toUpperCase()}`}
            </option>
          ))}
        </select>
      </div>

      <div className="mb-4 overflow-x-auto">
        <div className="band-tabs inline-flex min-w-max">
          {[
            { key: "all", label: `All (${counts.all})` },
            { key: "top", label: `Top (${counts.top})` },
            { key: "strong", label: `Strong (${counts.strong})` },
            { key: "moderate", label: `Moderate (${counts.moderate})` },
            { key: "low", label: `Low (${counts.low})` },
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
        <div className="card rounded-2xl p-8 text-center">
          <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border-4 border-teal-100 border-t-teal-600" />
          <p className="text-lg font-semibold text-gray-900">Finding your best candidates...</p>
          <div className="mx-auto mt-4 max-w-md space-y-2 text-left text-sm text-gray-500">
            <p>✓ Searched profile vectors</p>
            <p>✓ Applied eligibility filters</p>
            <p>◌ Scoring with AI...</p>
            <p>○ Generating evidence cards</p>
          </div>
          <div className="mx-auto mt-4 h-1.5 max-w-md overflow-hidden rounded-full bg-gray-100">
            <div className="h-full w-3/4 animate-pulse rounded-full bg-gradient-to-r from-teal-500 to-cyan-400" />
          </div>
          <div className="mt-6 grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="skeleton h-28 w-full" />
            <div className="skeleton h-28 w-full" />
            <div className="skeleton h-28 w-full" />
          </div>
        </div>
      ) : !selectedJobId ? (
        <div className="card rounded-2xl">
          <EmptyState icon={Users} title="Pick a job first" description="Select a job to view and manage candidates." />
        </div>
      ) : filtered.length === 0 ? (
        <div className="card rounded-2xl">
          <EmptyState icon={Users} title="No candidates found" description="No candidates are available for the selected job and filter." />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {filtered.map((match) => (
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
