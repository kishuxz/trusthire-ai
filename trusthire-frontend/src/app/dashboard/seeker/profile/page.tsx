"use client";

import { useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";

type ProfileForm = {
  headline: string;
  bio: string;
  location: string;
  skills: string[];
  job_type: "full-time" | "contract" | "both";
  remote_preference: "yes" | "no" | "flexible";
  salary_min: string;
  salary_max: string;
  years_of_experience: string;
  education_level: "high_school" | "bachelors" | "masters" | "phd" | "bootcamp" | "self_taught";
  education_field: string;
  work_authorization:
    | "us_citizen"
    | "green_card"
    | "h1b"
    | "opt"
    | "need_sponsorship"
    | "eu_citizen"
    | "other";
  certifications: string[];
  languages_spoken: string[];
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  publications: string[];
};

const initialForm: ProfileForm = {
  headline: "",
  bio: "",
  location: "",
  skills: [],
  job_type: "both",
  remote_preference: "flexible",
  salary_min: "",
  salary_max: "",
  years_of_experience: "",
  education_level: "bachelors",
  education_field: "",
  work_authorization: "other",
  certifications: [],
  languages_spoken: [],
  linkedin_url: "",
  github_url: "",
  portfolio_url: "",
  publications: [],
};

function sanitizeResumeText(input: string) {
  return input
    .replace(/\u0000/g, " ")
    .replace(/[^\x09\x0A\x0D\x20-\x7E]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

async function extractResumeText(file: File) {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch("/api/resume/parse", {
    method: "POST",
    body: formData,
  });

  const payload = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(payload?.error || "Could not parse resume.");

  const text = typeof payload?.text === "string" ? payload.text : "";
  const cleaned = sanitizeResumeText(text);
  if (!cleaned) throw new Error("No readable text found in resume.");
  return cleaned;
}

function parseResumeText(text: string) {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  const full = lines.join("\n");
  const lower = full.toLowerCase();

  const email = (full.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i) || [])[0] || "";
  const github = (full.match(/https?:\/\/(www\.)?github\.com\/[^\s)]+/i) || [])[0] || "";
  const linkedin = (full.match(/https?:\/\/(www\.)?linkedin\.com\/[^\s)]+/i) || [])[0] || "";
  const portfolio =
    (full.match(/https?:\/\/(?!www\.linkedin\.com|linkedin\.com|www\.github\.com|github\.com)[^\s)]+/i) || [])[0] ||
    "";

  const knownSkills = [
    "python","java","javascript","typescript","react","node.js","node","docker","kubernetes","aws","gcp","azure",
    "sql","postgres","mysql","mongodb","redis","fastapi","django","flask","next.js","tailwind","graphql","pandas",
    "numpy","scikit-learn","pytorch","tensorflow","spark",
  ];
  const skillHits = knownSkills.filter((s) => lower.includes(s)).map((s) => (s === "node" ? "Node.js" : s.replace(/\b\w/g, (c) => c.toUpperCase())));

  const yrsMatch = lower.match(/(\d+)\+?\s+years?/);
  const years = yrsMatch?.[1] || "";

  const publications: string[] = [];
  for (const l of lines) {
    if (/arxiv|doi|publication|paper|journal|conference/i.test(l) && l.length > 20) publications.push(l);
  }

  const educationLevel = lower.includes("phd")
    ? "phd"
    : lower.includes("master")
      ? "masters"
      : lower.includes("bachelor")
        ? "bachelors"
        : "bachelors";

  const locationLine = lines.find((l) => /,\s*[A-Z]{2}\b|usa|united states|remote/i.test(l)) || "";
  const summaryLine = lines.find((l) => l.length > 40 && l.length < 220) || "";

  return {
    linkedin_url: linkedin,
    github_url: github,
    portfolio_url: portfolio,
    skills: Array.from(new Set(skillHits)).slice(0, 25),
    years_of_experience: years,
    education_level: educationLevel as ProfileForm["education_level"],
    location: locationLine,
    bio: summaryLine,
    publications: Array.from(new Set(publications)).slice(0, 8),
    email_detected: email,
  };
}

function TagEditor({
  label,
  tags,
  setTags,
  placeholder,
}: {
  label: string;
  tags: string[];
  setTags: (next: string[]) => void;
  placeholder: string;
}) {
  const [draft, setDraft] = useState("");
  return (
    <div>
      <label className="mb-1.5 block text-sm font-medium text-gray-700">{label}</label>
      <div className="flex gap-2">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              const next = draft.trim();
              if (!next) return;
              if (!tags.some((t) => t.toLowerCase() === next.toLowerCase())) setTags([...tags, next]);
              setDraft("");
            }
          }}
          placeholder={placeholder}
          className={inputClass}
        />
        <button
          type="button"
          onClick={() => {
            const next = draft.trim();
            if (!next) return;
            if (!tags.some((t) => t.toLowerCase() === next.toLowerCase())) setTags([...tags, next]);
            setDraft("");
          }}
          className="inline-flex h-11 items-center gap-1 rounded-md border border-gray-200 px-3 text-sm font-semibold text-gray-700 transition-all hover:bg-gray-50 active:scale-[0.97]"
        >
          <Plus className="h-4 w-4" />
          Add
        </button>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {tags.map((tag) => (
          <span key={tag} className="inline-flex items-center gap-1 rounded-md border border-teal-200 bg-teal-50 px-2 py-1 text-xs font-semibold text-teal-700">
            {tag}
            <button type="button" onClick={() => setTags(tags.filter((t) => t !== tag))} className="rounded p-0.5 hover:bg-black/5">
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
      </div>
    </div>
  );
}

export default function SeekerProfilePage() {
  const [form, setForm] = useState<ProfileForm>(initialForm);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ is_complete?: boolean; missing_fields?: string[] }>({});
  const [resumeFileName, setResumeFileName] = useState("");
  const [parsingResume, setParsingResume] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        const [profileRes, statusRes] = await Promise.all([api.getProfile(), api.getProfileStatus()]);
        const profileData = (profileRes?.profile || profileRes?.data || profileRes || {}) as any;
        setStatus(statusRes || {});
        setForm({
          headline: profileData?.headline || "",
          bio: profileData?.bio || "",
          location: profileData?.location || "",
          skills: Array.isArray(profileData?.skills) ? profileData.skills : [],
          job_type: profileData?.job_type || "both",
          remote_preference: profileData?.remote_preference || "flexible",
          salary_min: profileData?.salary_min != null ? String(profileData.salary_min) : "",
          salary_max: profileData?.salary_max != null ? String(profileData.salary_max) : "",
          years_of_experience:
            profileData?.years_of_experience != null
              ? String(profileData.years_of_experience)
              : profileData?.years_experience != null
                ? String(profileData.years_experience)
                : "",
          education_level: profileData?.education_level || "bachelors",
          education_field: profileData?.education_field || "",
          work_authorization: profileData?.work_authorization || "other",
          certifications: (profileData?.certifications || []).filter((c: string) => !String(c).startsWith("PUB:")),
          languages_spoken: Array.isArray(profileData?.languages_spoken) ? profileData.languages_spoken : [],
          linkedin_url: profileData?.linkedin_url || "",
          github_url: profileData?.github_url || "",
          portfolio_url: profileData?.portfolio_url || "",
          publications: (profileData?.certifications || [])
            .filter((c: string) => String(c).startsWith("PUB:"))
            .map((c: string) => String(c).replace(/^PUB:\s*/, "")),
        });
      } catch (err) {
        toast.error("Failed to load profile");
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const onSave = async () => {
    setSaving(true);
    try {
      await api.updateProfile({
        headline: form.headline || null,
        bio: form.bio || null,
        location: form.location || null,
        skills: form.skills,
        job_type: form.job_type,
        remote_preference: form.remote_preference,
        salary_min: form.salary_min ? Number(form.salary_min) : null,
        salary_max: form.salary_max ? Number(form.salary_max) : null,
        years_of_experience: form.years_of_experience ? Number(form.years_of_experience) : null,
        education_level: form.education_level,
        education_field: form.education_field || null,
        work_authorization: form.work_authorization,
        certifications: [...form.certifications, ...form.publications.map((p) => `PUB:${p}`)],
        languages_spoken: form.languages_spoken,
        linkedin_url: form.linkedin_url || null,
      });

      await api.connectProfile(form.github_url || undefined, form.portfolio_url || undefined);
      const statusRes = await api.getProfileStatus();
      setStatus(statusRes || {});
      toast.success("Profile updated");
    } catch (err) {
      toast.error("Failed to update profile");
      console.error(err);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-6 md:px-8 md:py-8">
        <div className="skeleton h-8 w-64" />
        <div className="mt-4 skeleton h-48 w-full rounded-xl" />
        <div className="mt-4 skeleton h-48 w-full rounded-xl" />
      </main>
    );
  }

  return (
    <main className="page-content mx-auto w-full max-w-6xl px-4 py-6 md:px-8 md:py-8">
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-[-0.02em] text-gray-900">My Profile</h1>
          <p className="mt-1 text-sm text-gray-500">Keep this updated so recruiters can match you accurately.</p>
        </div>
        <span
          className={`rounded-full border px-3 py-1 text-xs font-semibold ${
            status.is_complete ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-amber-200 bg-amber-50 text-amber-700"
          }`}
        >
          {status.is_complete ? "Profile complete" : "Profile incomplete"}
        </span>
      </div>

      {!!status.missing_fields?.length && (
        <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="text-sm font-semibold text-amber-900">Complete these fields to improve matching:</p>
          <p className="mt-1 text-sm text-amber-800">{status.missing_fields.join(", ")}</p>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[400px_1fr]">
        <aside className="card h-fit rounded-2xl p-6 xl:sticky xl:top-6">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="avatar avatar-teal inline-flex h-14 w-14 items-center justify-center text-base">
                {(form.headline || "TH")
                  .split(/\s+/)
                  .map((t) => t[0] || "")
                  .slice(0, 2)
                  .join("")
                  .toUpperCase()}
              </div>
              <div>
                <p className="text-base font-semibold text-gray-900">{form.headline || "Set your headline"}</p>
                <p className="text-sm text-gray-500">{form.location || "Location not set"}</p>
              </div>
            </div>
          </div>
          <div className="mt-4 space-y-2 text-sm">
            <p className="rounded-md border border-teal-200 bg-teal-50 px-3 py-2 text-teal-700">
              GitHub: {form.github_url ? "Connected" : "Not connected"}
            </p>
            {form.portfolio_url && (
              <p className="rounded-md border border-indigo-200 bg-indigo-50 px-3 py-2 text-indigo-700">Portfolio connected</p>
            )}
            <p className="rounded-md border border-gray-200 bg-gray-50 px-3 py-2 text-gray-700">
              Open profile quality: {status.is_complete ? "Complete" : "Needs details"}
            </p>
          </div>
        </aside>

        <div>
      <section className="card mb-4 rounded-2xl p-5">
        <h2 className="mb-2 text-base font-semibold text-gray-900">Resume parsing (ATS auto-fill)</h2>
        <p className="mb-3 text-sm text-gray-500">
          Upload your resume to auto-fill profile details. Review values before saving.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex h-11 cursor-pointer items-center rounded-md border border-gray-200 px-4 text-sm font-semibold text-gray-700 hover:bg-gray-50">
            Upload resume
            <input
              type="file"
              accept=".txt,.md,.rtf,.pdf,.docx"
              className="hidden"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                setParsingResume(true);
                setResumeFileName(file.name);
                try {
                  const text = await extractResumeText(file);
                  const parsed = parseResumeText(text);
                  setForm((f) => ({
                    ...f,
                    linkedin_url: parsed.linkedin_url || f.linkedin_url,
                    github_url: parsed.github_url || f.github_url,
                    portfolio_url: parsed.portfolio_url || f.portfolio_url,
                    skills: parsed.skills.length ? parsed.skills : f.skills,
                    years_of_experience: parsed.years_of_experience || f.years_of_experience,
                    education_level: parsed.education_level || f.education_level,
                    location: parsed.location || f.location,
                    bio: parsed.bio || f.bio,
                    publications: parsed.publications.length ? parsed.publications : f.publications,
                  }));
                  toast.success("Resume parsed. Review fields and click Save profile.");
                } catch (err) {
                  toast.error(err instanceof Error ? err.message : "Could not parse this file. Try PDF/TXT.");
                  console.error(err);
                } finally {
                  setParsingResume(false);
                }
              }}
            />
          </label>
          <p className="text-sm text-gray-500">{parsingResume ? "Parsing resume..." : resumeFileName || "No file selected"}</p>
        </div>
      </section>

      <section className="card mb-4 rounded-2xl p-5">
        <h2 className="mb-4 text-base font-semibold text-gray-900">Professional summary</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Headline">
            <input value={form.headline} onChange={(e) => setForm((f) => ({ ...f, headline: e.target.value }))} className={inputClass} />
          </Field>
          <Field label="Location">
            <input value={form.location} onChange={(e) => setForm((f) => ({ ...f, location: e.target.value }))} className={inputClass} />
          </Field>
          <div className="md:col-span-2">
            <Field label="Bio">
              <textarea
                value={form.bio}
                onChange={(e) => setForm((f) => ({ ...f, bio: e.target.value }))}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
              />
            </Field>
          </div>
        </div>
      </section>

      <section className="card mb-4 rounded-2xl p-5">
        <h2 className="mb-4 text-base font-semibold text-gray-900">Links & identity</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="GitHub URL">
            <input value={form.github_url} onChange={(e) => setForm((f) => ({ ...f, github_url: e.target.value }))} className={inputClass} />
          </Field>
          <Field label="Portfolio URL">
            <input value={form.portfolio_url} onChange={(e) => setForm((f) => ({ ...f, portfolio_url: e.target.value }))} className={inputClass} />
          </Field>
          <Field label="LinkedIn URL">
            <input value={form.linkedin_url} onChange={(e) => setForm((f) => ({ ...f, linkedin_url: e.target.value }))} className={inputClass} />
          </Field>
        </div>
      </section>

      <section className="card mb-4 rounded-2xl p-5">
        <h2 className="mb-4 text-base font-semibold text-gray-900">Job preferences</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Job type">
            <select value={form.job_type} onChange={(e) => setForm((f) => ({ ...f, job_type: e.target.value as ProfileForm["job_type"] }))} className={inputClass}>
              <option value="full-time">Full-time</option>
              <option value="contract">Contract</option>
              <option value="both">Both</option>
            </select>
          </Field>
          <Field label="Remote preference">
            <select
              value={form.remote_preference}
              onChange={(e) => setForm((f) => ({ ...f, remote_preference: e.target.value as ProfileForm["remote_preference"] }))}
              className={inputClass}
            >
              <option value="yes">Yes</option>
              <option value="no">No</option>
              <option value="flexible">Flexible</option>
            </select>
          </Field>
          <Field label="Salary min (USD)">
            <input type="number" value={form.salary_min} onChange={(e) => setForm((f) => ({ ...f, salary_min: e.target.value }))} className={inputClass} />
          </Field>
          <Field label="Salary max (USD)">
            <input type="number" value={form.salary_max} onChange={(e) => setForm((f) => ({ ...f, salary_max: e.target.value }))} className={inputClass} />
          </Field>
          <Field label="Years of experience">
            <input
              type="number"
              value={form.years_of_experience}
              onChange={(e) => setForm((f) => ({ ...f, years_of_experience: e.target.value }))}
              className={inputClass}
            />
          </Field>
          <Field label="Work authorization">
            <select
              value={form.work_authorization}
              onChange={(e) => setForm((f) => ({ ...f, work_authorization: e.target.value as ProfileForm["work_authorization"] }))}
              className={inputClass}
            >
              <option value="us_citizen">US Citizen</option>
              <option value="green_card">Green Card</option>
              <option value="h1b">H1B</option>
              <option value="opt">OPT</option>
              <option value="need_sponsorship">Need Sponsorship</option>
              <option value="eu_citizen">EU Citizen</option>
              <option value="other">Other</option>
            </select>
          </Field>
        </div>
      </section>

      <section className="card mb-4 rounded-2xl p-5">
        <h2 className="mb-4 text-base font-semibold text-gray-900">Education & skills</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Education level">
            <select
              value={form.education_level}
              onChange={(e) => setForm((f) => ({ ...f, education_level: e.target.value as ProfileForm["education_level"] }))}
              className={inputClass}
            >
              <option value="high_school">High school</option>
              <option value="bachelors">Bachelor&apos;s</option>
              <option value="masters">Master&apos;s</option>
              <option value="phd">PhD</option>
              <option value="bootcamp">Bootcamp</option>
              <option value="self_taught">Self taught</option>
            </select>
          </Field>
          <Field label="Field of study">
            <input value={form.education_field} onChange={(e) => setForm((f) => ({ ...f, education_field: e.target.value }))} className={inputClass} />
          </Field>
        </div>

        <div className="mt-4 space-y-4">
          <TagEditor label="Skills" tags={form.skills} setTags={(next) => setForm((f) => ({ ...f, skills: next }))} placeholder="e.g. Python, React, Docker" />
          <TagEditor
            label="Paper publications"
            tags={form.publications}
            setTags={(next) => setForm((f) => ({ ...f, publications: next }))}
            placeholder="e.g. ArXiv: Efficient Retrieval for RAG"
          />
          <TagEditor
            label="Certifications"
            tags={form.certifications}
            setTags={(next) => setForm((f) => ({ ...f, certifications: next }))}
            placeholder="e.g. AWS Certified Developer"
          />
          <TagEditor
            label="Languages spoken"
            tags={form.languages_spoken}
            setTags={(next) => setForm((f) => ({ ...f, languages_spoken: next }))}
            placeholder="e.g. English, Spanish"
          />
        </div>
      </section>
        </div>
      </div>

      <div className="sticky bottom-4 z-20 flex justify-end">
        <button
          onClick={onSave}
          disabled={saving}
          className="inline-flex h-11 items-center rounded-md bg-teal-500 px-5 text-sm font-semibold text-white transition-all hover:bg-teal-600 hover:shadow-teal active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {saving ? "Saving..." : "Save profile"}
        </button>
      </div>
    </main>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-gray-700">{label}</span>
      {children}
    </label>
  );
}

const inputClass =
  "h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100";
