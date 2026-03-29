const BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("th_token");
}

export async function apiFetch<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) || {}),
  };

  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BASE}${endpoint}`, { ...options, headers });

  if (res.status === 401) {
    if (typeof window !== "undefined") {
      localStorage.removeItem("th_token");
      localStorage.removeItem("th_user");
      window.location.href = "/login";
    }
    throw new Error("Unauthorized");
  }

  if (!res.ok) {
    const error = await res.text().catch(() => "Request failed");
    throw new Error(error || `API error ${res.status}`);
  }

  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    return {} as T;
  }

  return res.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    apiFetch<any>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  signup: (email: string, password: string, role: string, name: string) =>
    apiFetch<any>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, password, role, name }),
    }),

  logout: () =>
    apiFetch("/api/auth/logout", {
      method: "POST",
    }),

  getProfile: () => apiFetch<any>("/api/profile"),
  getProfileStatus: () => apiFetch<any>("/api/profile/status"),
  getProfileStats: () => apiFetch<any>("/api/profile/stats"),
  updateProfile: (data: any) =>
    apiFetch<any>("/api/profile/update", {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  connectProfile: (github_url?: string, portfolio_url?: string) =>
    apiFetch<any>("/api/profile/connect", {
      method: "POST",
      body: JSON.stringify({ github_url, portfolio_url }),
    }),
  setOpenToWork: (open_to_work: boolean) =>
    apiFetch("/api/profile/open-to-work", {
      method: "PATCH",
      body: JSON.stringify({ open_to_work }),
    }),

  triggerSync: () =>
    apiFetch<any>("/api/sync/trigger", {
      method: "POST",
    }),
  getSyncStatus: (jobId: string) => apiFetch<any>(`/api/sync/status/${jobId}`),

  createJob: (data: any) =>
    apiFetch<any>("/api/jobs/create", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  listJobs: () => apiFetch<any>("/api/jobs"),
  getJobStatus: (jobId: string) => apiFetch<any>(`/api/jobs/${jobId}/status`),
  getJobMatches: (jobId: string) => apiFetch<any>(`/api/jobs/${jobId}/matches`),
  biasCheck: (jd_text: string) =>
    apiFetch<any>("/api/jobs/bias-check", {
      method: "POST",
      body: JSON.stringify({ jd_text }),
    }),

  getMatches: () => apiFetch<any>("/api/matches"),
  getRecentMatches: () => apiFetch<any>("/api/matches/recent"),
  getMatchReport: (matchId: string) => apiFetch<any>(`/api/matches/${matchId}/report`),
  getRecruiterStats: () => apiFetch<any>("/api/recruiter/stats"),
  createCompany: (data: { name: string; website?: string; industry?: string; size?: string }) =>
    apiFetch<any>("/api/company/create", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateApplicationStatus: (id: string, status: string, notes?: string) =>
    apiFetch(`/api/applications/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, notes }),
    }),
};
