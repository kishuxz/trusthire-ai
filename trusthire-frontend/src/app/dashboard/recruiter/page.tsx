"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Briefcase, Plus } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { EmptyState } from "@/components/ui/EmptyState";

type Job = {
  id: string;
  title: string;
  status?: string;
  match_status?: string;
  candidates_count?: number;
  candidates_found?: number;
  created_at?: string;
};

const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
const DEMO_JOB_ID = "b8885cea-065d-47b1-bd3a-2d3ef89cb1ba";

function normalizeJobs(input: any): Job[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.jobs)) return input.jobs;
  if (Array.isArray(input?.data)) return input.data;
  if (Array.isArray(input?.items)) return input.items;
  return [];
}

function formatDate(date?: string) {
  if (!date) return "—";
  const d = new Date(date);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString();
}

function statusTone(status?: string) {
  const v = (status || "").toLowerCase();
  if (v.includes("active") || v.includes("complete")) return "bg-teal-50 text-teal-700 border-teal-200";
  if (v.includes("pending") || v.includes("processing")) return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-gray-100 text-gray-600 border-gray-200";
}

export default function RecruiterDashboardPage() {
  const router = useRouter();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    async function load() {
      setLoading(true);
      try {
        const [jobsRes, statsRes] = await Promise.all([api.listJobs(), api.getRecruiterStats()]);
        if (!mounted) return;
        const parsedJobs = normalizeJobs(jobsRes);
        const filteredJobs = DEMO_MODE ? parsedJobs : parsedJobs.filter((j) => j.id !== DEMO_JOB_ID);
        filteredJobs.sort((a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime());
        setJobs(
          filteredJobs.length
            ? filteredJobs
            : DEMO_MODE
              ? [
                  {
                    id: DEMO_JOB_ID,
                    title: "Full Stack Data Engineer",
                    status: "active",
                    candidates_count: 20,
                  },
                ]
              : []
        );
        setStats(statsRes || {});
      } catch (err) {
        toast.error("Failed to load recruiter dashboard");
        console.error(err);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    load();
    return () => {
      mounted = false;
    };
  }, []);

  const totalCandidates = useMemo(() => {
    if (typeof stats?.total_candidates === "number") return stats.total_candidates;
    return jobs.reduce((sum, j) => sum + (j.candidates_count || 0), 0);
  }, [jobs, stats]);

  const cards = [
    { label: "Active Jobs", value: stats?.active_jobs ?? jobs.length },
    { label: "Total Candidates", value: totalCandidates },
    { label: "Avg Match Score", value: stats?.avg_match_score ?? "—" },
    { label: "Interviews", value: stats?.interviews ?? 0 },
  ];

  return (
    <section className="page-content w-full px-4 py-6 md:px-8 md:py-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-[-0.02em] text-gray-900">Recruiter Dashboard</h1>
          <p className="mt-1 text-sm text-gray-500">Track jobs and review candidate shortlists.</p>
        </div>
        <Link
          href="/dashboard/recruiter/jobs/new"
          className="inline-flex h-11 items-center gap-2 rounded-md bg-teal-500 px-4 text-sm font-semibold text-white transition-all duration-150 hover:bg-teal-600 hover:shadow-teal active:scale-[0.97]"
        >
          <Plus className="h-4 w-4" />
          Post new job
        </Link>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {cards.map((card) => (
          <article key={card.label} className="stat-card">
            <p className="stat-label">{card.label}</p>
            <p className="stat-value">{card.value}</p>
          </article>
        ))}
      </div>

      <div className="card mt-6 rounded-2xl">
        <div className="border-b border-gray-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-gray-900">Open jobs</h2>
        </div>

        {loading ? (
          <div className="p-5">
            <div className="skeleton h-10 w-full" />
            <div className="mt-3 skeleton h-10 w-full" />
            <div className="mt-3 skeleton h-10 w-full" />
          </div>
        ) : jobs.length === 0 ? (
          <EmptyState
            icon={Briefcase}
            title="No jobs posted yet"
            description="Post your first job to start finding candidates."
            actionLabel="Post a new job"
            onAction={() => router.push("/dashboard/recruiter/jobs/new")}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead>
                <tr className="border-b border-gray-100">
                  {["Job", "Status", "Candidates", "Posted", "Action"].map((h) => (
                    <th key={h} className="px-5 py-3 text-left text-[11px] font-semibold uppercase tracking-[0.08em] text-gray-400">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => {
                  const status = job.status || job.match_status || "active";
                  return (
                    <tr key={job.id} className="border-b border-gray-100 transition-colors hover:bg-teal-50/50">
                      <td className="px-5 py-4">
                        <p className="font-semibold text-teal-700">{job.title || "Untitled Job"}</p>
                      </td>
                      <td className="px-5 py-4">
                        <span className={`rounded-full border px-2 py-1 text-xs font-semibold capitalize ${statusTone(status)}`}>
                          {status}
                        </span>
                      </td>
                      <td className="px-5 py-4 font-mono text-sm text-gray-900">{job.candidates_found ?? job.candidates_count ?? "—"}</td>
                      <td className="px-5 py-4 text-sm text-gray-500">{formatDate(job.created_at)}</td>
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-3">
                          <Link
                            href={`/dashboard/recruiter/jobs/${job.id}/shortlist`}
                            className="text-sm font-semibold text-teal-600 transition-colors hover:text-teal-700"
                          >
                            View shortlist →
                          </Link>
                          <Link
                            href={`/dashboard/recruiter/jobs/${job.id}/edit`}
                            className="text-sm font-semibold text-gray-600 transition-colors hover:text-gray-800"
                          >
                            Edit
                          </Link>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
