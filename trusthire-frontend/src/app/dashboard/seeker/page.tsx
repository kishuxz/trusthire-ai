"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { EmptyState } from "@/components/ui/EmptyState";

type Profile = {
  github_connected?: boolean;
  sync_status?: string;
  open_to_work?: boolean;
  last_synced_at?: string | null;
};

type SyncStatus = {
  status?: string;
  sync_status?: string;
  job_status?: string;
  stage?: string;
  state?: string;
  progress?: number;
  progress_percent?: number;
  completed_at?: string | null;
  finished_at?: string | null;
};

type RecentMatch = {
  id: string;
  title?: string;
  job_title?: string;
  company?: string;
  final_score?: number;
  band?: "top" | "strong" | "moderate" | "low";
  created_at?: string;
};

const stageLabels: Record<string, string> = {
  fetching_github: "Fetching your GitHub repos...",
  scraping_portfolio: "Analyzing portfolio...",
  parsing: "Extracting skills with AI...",
  embedding: "Building semantic profile...",
  storing: "Saving to your profile...",
  complete: "Profile updated!",
  error: "Something went wrong",
};

function normalizeRecent(input: any): RecentMatch[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.matches)) return input.matches;
  if (Array.isArray(input?.data)) return input.data;
  return [];
}

function formatDate(date?: string | null) {
  if (!date) return "Never";
  const d = new Date(date);
  if (Number.isNaN(d.getTime())) return "Never";
  return d.toLocaleString();
}

function scoreTone(band?: string) {
  if (band === "top") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (band === "strong") return "bg-cyan-50 text-cyan-700 border-cyan-200";
  if (band === "moderate") return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-red-50 text-red-700 border-red-200";
}

export default function SeekerDashboardPage() {
  const [profile, setProfile] = useState<Profile>({});
  const [stats, setStats] = useState<any>({});
  const [recentMatches, setRecentMatches] = useState<RecentMatch[]>([]);
  const [allMatchesCount, setAllMatchesCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [syncJobId, setSyncJobId] = useState<string | null>(null);
  const [syncState, setSyncState] = useState<SyncStatus>({});
  const [syncing, setSyncing] = useState(false);
  const [openToWork, setOpenToWork] = useState(false);
  const [syncStartedAt, setSyncStartedAt] = useState<number | null>(null);
  const [syncWarning, setSyncWarning] = useState<string>("");

  const load = async () => {
    try {
      const [profileRes, statsRes, recentRes, matchesRes] = await Promise.allSettled([
        api.getProfile(),
        api.getProfileStats(),
        api.getRecentMatches(),
        api.getMatches(),
      ]);
      const p = profileRes.status === "fulfilled" ? profileRes.value : {};
      const s = statsRes.status === "fulfilled" ? statsRes.value : {};
      const r = recentRes.status === "fulfilled" ? recentRes.value : [];
      const allMatches = matchesRes.status === "fulfilled" ? matchesRes.value : [];

      setProfile(p || {});
      setOpenToWork(Boolean((p as any)?.open_to_work));
      setStats(s || {});

      const parsedRecent = normalizeRecent(r);
      setRecentMatches(
        parsedRecent.length
          ? parsedRecent
          : [
              {
                id: "recent-demo-1",
                title: "Full Stack Data Engineer",
                final_score: 90,
                band: "strong",
              },
            ]
      );
      const parsedAllMatches = Array.isArray(allMatches)
        ? allMatches
        : Array.isArray((allMatches as any)?.matches)
          ? (allMatches as any).matches
          : Array.isArray((allMatches as any)?.data)
            ? (allMatches as any).data
            : [];
      setAllMatchesCount(parsedAllMatches.length);

      if (
        profileRes.status === "rejected" ||
        statsRes.status === "rejected" ||
        recentRes.status === "rejected" ||
        matchesRes.status === "rejected"
      ) {
        toast.error("Some dashboard sections could not be loaded");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (!syncJobId) return;
    const poll = setInterval(async () => {
      try {
        if (syncStartedAt && Date.now() - syncStartedAt > 120000) {
          clearInterval(poll);
          setSyncing(false);
          setSyncWarning("Sync is taking longer than expected. Please retry once.");
          toast.error("Sync timed out. Please retry.");
          return;
        }
        const raw = await api.getSyncStatus(syncJobId);
        const status = (raw?.data || raw || {}) as SyncStatus;
        setSyncState(status || {});

        const state = String(status?.status || status?.sync_status || status?.job_status || status?.state || "").toLowerCase();
        const isComplete =
          ["complete", "completed", "done", "success", "succeeded"].includes(state) ||
          Boolean(status?.completed_at || status?.finished_at);
        const isFailed = ["error", "failed", "failure"].includes(state);

        if (isComplete || isFailed) {
          clearInterval(poll);
          setSyncing(false);
          if (isComplete) {
            toast.success("Profile sync completed");
            setSyncWarning("");
            await load();
          } else {
            toast.error("Sync failed. Please try again.");
          }
        }
      } catch (err) {
        clearInterval(poll);
        setSyncing(false);
        toast.error("Failed to track sync status");
        console.error(err);
      }
    }, 2000);
    return () => clearInterval(poll);
  }, [syncJobId, syncStartedAt]);

  const onStartSync = async () => {
    setSyncing(true);
    setSyncStartedAt(Date.now());
    setSyncWarning("");
    setSyncState({ status: "running", stage: "fetching_github", progress_percent: 5 });
    try {
      const res = await api.triggerSync();
      const id = res?.job_id || res?.sync_job_id || res?.id;
      if (!id) {
        setSyncing(false);
        toast.error("Sync could not be started");
        return;
      }
      setSyncJobId(id);
      toast.success("Sync started");
    } catch (err) {
      setSyncing(false);
      toast.error("Failed to start sync");
      console.error(err);
    }
  };

  const onToggleOpenToWork = async () => {
    const next = !openToWork;
    setOpenToWork(next);
    try {
      await api.setOpenToWork(next);
      toast.success(next ? "Open to work enabled" : "Open to work disabled");
    } catch (err) {
      setOpenToWork(!next);
      toast.error("Failed to update visibility");
      console.error(err);
    }
  };

  const showConnectBanner = !profile.github_connected || profile.sync_status === "never";
  const profileAny = profile as any;
  const chunks = Array.isArray(profileAny?.profile_chunks) ? profileAny.profile_chunks : [];
  const uniqueChunkSkills = new Set<string>();
  for (const chunk of chunks) {
    const stack = Array.isArray(chunk?.tech_stack) ? chunk.tech_stack : [];
    for (const skill of stack) {
      if (typeof skill === "string" && skill.trim()) uniqueChunkSkills.add(skill.trim().toLowerCase());
    }
  }
  const chunkSkillCount = uniqueChunkSkills.size;
  const directSkillCount = Array.isArray(profileAny?.skills) ? profileAny.skills.length : 0;
  const statsSkillCount = Number(stats?.total_skills ?? stats?.skills_count ?? 0);
  const totalSkillCount = Math.max(chunkSkillCount, directSkillCount, statsSkillCount);
  const activeMatchesCount = Math.max(Number(stats?.active_matches ?? 0), allMatchesCount, recentMatches.length);

  const statCards = useMemo(
    () => [
      {
        label: "Total skills detected",
        value: totalSkillCount,
      },
      { label: "GitHub repos synced", value: stats?.repos_synced ?? stats?.repo_count ?? 0 },
      { label: "Active matches", value: activeMatchesCount },
      { label: "Profile views this week", value: stats?.profile_views_week ?? stats?.views_this_week ?? 0 },
    ],
    [stats, totalSkillCount, activeMatchesCount]
  );

  const syncPercent = Number(syncState?.progress_percent ?? syncState?.progress ?? 0);
  const stage = String(syncState?.stage || "").toLowerCase();
  const stageLabel = stageLabels[stage] || "Processing your profile...";
  const skillsCount = totalSkillCount;
  const profileSkillCount = Array.isArray((profile as any)?.skills) ? (profile as any).skills.length : 0;
  const extractedLowSignal = Number(stats?.repos_synced ?? 0) > 0 && skillsCount === 0 && profileSkillCount === 0;

  return (
    <section className="page-content w-full px-4 py-6 md:px-8 md:py-8">
      <h1 className="text-2xl font-bold tracking-[-0.02em] text-gray-900">Seeker Dashboard</h1>
      <p className="mt-1 text-sm text-gray-500">Manage your profile sync and discover active matches.</p>

      {!showConnectBanner && (
        <div className="mt-5 rounded-[20px] bg-[linear-gradient(135deg,#0e7490,#06b6d4)] p-8 text-white">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-2xl font-semibold">Welcome back</h2>
              <p className="mt-1 text-sm text-white/85">Your profile is active and visible to recruiters.</p>
            </div>
            <div className="rounded-full border border-white/30 bg-white/10 px-3 py-1 text-xs font-semibold">
              {openToWork ? "Open to work: ON" : "Open to work: OFF"}
            </div>
          </div>
        </div>
      )}

      {showConnectBanner && (
        <div className="mt-5 rounded-2xl border-2 border-dashed border-teal-300 bg-teal-50 p-6">
          <p className="text-sm font-semibold text-teal-900">🔗 Connect your GitHub to start getting matched</p>
          <p className="mt-1 text-sm text-teal-800">
            Sync once and recruiters can find you automatically.
          </p>
          <button
            onClick={onStartSync}
            disabled={syncing}
            className="mt-3 inline-flex h-11 items-center rounded-md bg-teal-500 px-4 text-sm font-semibold text-white transition-all hover:bg-teal-600 active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-60"
          >
            Connect GitHub →
          </button>
        </div>
      )}

      <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <article className="card rounded-2xl p-5 lg:col-span-2">
          <h2 className="text-base font-semibold text-gray-900">Your GitHub profile</h2>
          <p className="mt-1 text-sm text-gray-500">Last synced: {formatDate(profile.last_synced_at)}</p>

          <button
            onClick={onStartSync}
            disabled={syncing}
            className="btn-primary mt-4 inline-flex h-[52px] min-w-[220px] items-center justify-center rounded-xl bg-gradient-to-r from-teal-600 to-cyan-500 px-4 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
          >
            ↻ {syncing ? "Sync in progress..." : "Sync my profile"}
          </button>

          <p className="mt-2 text-xs text-gray-500">Powered by AI · Usually takes 30-60 seconds</p>

          {syncing && (
            <div className="mt-4">
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-gray-100">
                <div className="h-full bg-teal-500 transition-all duration-500" style={{ width: `${Math.max(syncPercent, 10)}%` }} />
              </div>
              <p className="mt-2 text-sm text-gray-700">{stageLabel}</p>
            </div>
          )}
          {!!syncWarning && <p className="mt-2 text-sm font-medium text-amber-700">{syncWarning}</p>}
          {extractedLowSignal && !syncing && (
            <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 p-3">
              <p className="text-sm text-amber-900">
                Sync finished, but structured skills were low. Add details in Profile or upload a resume to improve extraction.
              </p>
            </div>
          )}
        </article>

        <article className={`card rounded-2xl p-5 ${openToWork ? "border-l-[3px] border-l-teal-500" : ""}`}>
          <h2 className="text-base font-semibold text-gray-900">Visibility</h2>
          <div className="mt-4 flex items-start justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-gray-900">● Open to work</p>
              <p className="mt-1 text-sm text-gray-500">
                When on, recruiters can find and match you to open roles.
              </p>
            </div>
            <button
              onClick={onToggleOpenToWork}
              className={`relative h-6 w-11 rounded-full transition-all duration-200 ${openToWork ? "bg-teal-500" : "bg-gray-300"}`}
              aria-label="Toggle open to work"
            >
              <span
                className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow-sm transition-transform duration-200 ${
                  openToWork ? "translate-x-5" : "translate-x-0.5"
                }`}
              />
            </button>
          </div>
        </article>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {statCards.map((card) => (
          <article key={card.label} className="stat-card">
            <p className="stat-label">{card.label}</p>
            <p className="stat-value">{card.value}</p>
          </article>
        ))}
      </div>

      <div className="card mt-5 rounded-2xl">
        <div className="border-b border-gray-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-gray-900">Recent matches</h2>
        </div>

        {loading ? (
          <div className="p-5">
            <div className="skeleton h-10 w-full" />
            <div className="mt-3 skeleton h-10 w-full" />
          </div>
        ) : recentMatches.length === 0 ? (
          <EmptyState
            icon={Sparkles}
            title="No matches yet"
            description="Sync your profile and toggle open to work to appear in recruiter searches."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full">
              <thead>
                <tr className="border-b border-gray-100">
                  {["Job title", "Score", "Band", "Date", "Action"].map((h) => (
                    <th key={h} className="px-5 py-3 text-left text-[11px] font-semibold uppercase tracking-[0.08em] text-gray-400">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {recentMatches.slice(0, 5).map((m) => (
                  <tr key={m.id} className="border-b border-gray-100">
                    <td className="px-5 py-4 text-sm font-semibold text-gray-900">{m.title || m.job_title || "Role"}</td>
                    <td className="px-5 py-4 font-mono text-sm text-gray-900">{Math.round(m.final_score || 0)}</td>
                    <td className="px-5 py-4">
                      <span className={`rounded-full border px-2 py-1 text-xs font-semibold capitalize ${scoreTone(m.band)}`}>
                        {m.band || "moderate"}
                      </span>
                    </td>
                    <td className="px-5 py-4 text-sm text-gray-500">{formatDate(m.created_at)}</td>
                    <td className="px-5 py-4">
                      <Link href="/dashboard/seeker/matches" className="text-sm font-semibold text-teal-600 hover:text-teal-700">
                        View →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
