export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type APIError = {
  message: string;
  code?: string;
  status: number;
};

export async function apiFetch<T>(
  endpoint: string,
  options: RequestInit = {},
): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
  });
  if (!res.ok) {
    const payload = (await res.json().catch(() => ({}))) as Partial<APIError>;
    throw {
      message: payload.message ?? "Request failed",
      code: payload.code,
      status: res.status,
    } as APIError;
  }
  return (await res.json()) as T;
}

export type UserRole = "seeker" | "recruiter";
export type ApplicationStatus = "shortlisted" | "interview" | "offer" | "rejected";

export type SignupRequest = {
  email: string;
  password: string;
  role: UserRole;
  name: string;
};

export type LoginRequest = {
  email: string;
  password: string;
};

export type LoginResponse = {
  user_id: string;
  token: string;
  role: UserRole;
  expires_at: string;
};

export type ProfileChunk = {
  id: string;
  project_name: string;
  description: string;
  tech_stack: string[];
  skills_demonstrated: string[];
  impact_metrics: string | null;
  source: string;
  created_at: string;
};

export type ProfileResponse = {
  id: string;
  user_id: string;
  github_url: string | null;
  portfolio_url: string | null;
  headline: string | null;
  bio: string | null;
  skills: string[];
  open_to_work: boolean;
  last_synced_at: string | null;
  sync_status: string;
  stats: {
    total_skills: number;
    repos_synced: number;
    active_matches: number;
    profile_views: number;
  };
};

export type SyncTriggerResponse = {
  job_id: string;
  status: "queued";
};

export type SyncStatusResponse = {
  status: string;
  stage: string;
  message: string;
  progress_percent: number;
};

export type CreateJobRequest = {
  title: string;
  description: string;
  required_skills: string[];
  preferred_skills: string[];
  location: string;
  remote: boolean;
  employment_type: string;
  seniority: string;
  salary_min: number;
  salary_max: number;
};

export type JobResponse = {
  id: string;
  title: string;
  description: string;
  required_skills: string[];
  status: string;
  match_status: string;
  created_at: string;
  company: {
    id: string;
    name: string;
    verified: boolean;
  } | null;
};

export type BiasCheckResponse = {
  bias_flags: Array<{ type: string; phrase: string; severity: string }>;
  risk_level: "low" | "medium" | "high";
};

export type SkillEvidence = {
  skill: string;
  rating: "strong" | "medium" | "gap";
  evidence_text: string;
  github_link?: string;
};

export type MatchListItem = {
  id: string;
  job_id: string;
  user_id: string;
  final_score: number;
  band: "top" | "strong" | "moderate" | "low";
  strong_skills: string[];
  gaps: string[];
  bias_risk: "low" | "medium" | "high";
  created_at: string;
  job?: JobResponse;
  profile?: ProfileResponse;
};

export type MatchReport = {
  match_id: string;
  overall_score: number;
  final_score: number;
  band: "top" | "strong" | "moderate" | "low";
  skill_evidence: SkillEvidence[];
  gaps: string[];
  bias_report: Record<string, unknown>;
  explainability_cards: Array<Record<string, unknown>>;
  skill_gap_roadmap: string;
  suggested_interview_questions: string[];
  hire_recommendation: string;
};

export type UpdateApplicationRequest = {
  status: ApplicationStatus;
  notes?: string;
};

export type RecruiterStats = {
  active_jobs: number;
  total_candidates: number;
  interviews_scheduled: number;
  avg_match_score: number;
};

export type CandidateCard = {
  user_id: string;
  name: string;
  title: string;
  avatar_initials: string;
  final_score: number;
  band: "top" | "strong" | "moderate" | "low";
  strong_skills: string[];
  medium_skills: string[];
  gaps: string[];
  bias_risk: "low" | "medium" | "high";
  github_url?: string;
  portfolio_url?: string;
};
