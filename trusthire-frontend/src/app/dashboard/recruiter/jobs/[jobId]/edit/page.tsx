"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { toast } from "sonner";
import { api, apiFetch } from "@/lib/api";

function normalizeJobs(input: any): any[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.jobs)) return input.jobs;
  if (Array.isArray(input?.data)) return input.data;
  if (Array.isArray(input?.items)) return input.items;
  return [];
}

function TagInput({
  label,
  tags,
  setTags,
  placeholder,
}: {
  label: string;
  tags: string[];
  setTags: (v: string[]) => void;
  placeholder: string;
}) {
  const [draft, setDraft] = useState("");
  return (
    <div>
      <label className="text-sm font-medium text-gray-700">{label}</label>
      <div className="mt-2 rounded-xl border border-gray-200 bg-white p-2 focus-within:border-teal-500 focus-within:shadow-[0_0_0_3px_rgba(6,182,212,0.12)]">
        <div className="mb-2 flex flex-wrap gap-1.5">
          {tags.map((tag) => (
            <span key={tag} className="inline-flex items-center gap-1 rounded-md border border-teal-200 bg-teal-100 px-2.5 py-1 text-xs font-semibold text-teal-700">
              {tag}
              <button type="button" onClick={() => setTags(tags.filter((t) => t !== tag))} className="rounded p-0.5 hover:bg-black/5">
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
        <div className="flex gap-2">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                const v = draft.trim();
                if (!v) return;
                if (!tags.some((t) => t.toLowerCase() === v.toLowerCase())) setTags([...tags, v]);
                setDraft("");
              }
            }}
            placeholder={placeholder}
            className="h-9 w-full border-0 px-2 text-sm outline-none ring-0 focus:ring-0"
          />
          <button
            type="button"
            onClick={() => {
              const v = draft.trim();
              if (!v) return;
              if (!tags.some((t) => t.toLowerCase() === v.toLowerCase())) setTags([...tags, v]);
              setDraft("");
            }}
            className="btn-ghost inline-flex h-9 items-center gap-1 rounded-md border border-teal-200 px-3 text-xs font-semibold text-teal-700"
          >
            <Plus className="h-4 w-4" />
            Add +
          </button>
        </div>
      </div>
    </div>
  );
}

export default function RecruiterEditJobPage() {
  const params = useParams<{ jobId: string }>();
  const jobId = params?.jobId;
  const router = useRouter();

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [requiredSkills, setRequiredSkills] = useState<string[]>([]);
  const [preferredSkills, setPreferredSkills] = useState<string[]>([]);
  const [location, setLocation] = useState("");
  const [employmentType, setEmploymentType] = useState("");
  const [seniority, setSeniority] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [salaryMax, setSalaryMax] = useState("");

  useEffect(() => {
    async function loadJob() {
      if (!jobId) return;
      setLoading(true);
      try {
        const jobsRes = await api.listJobs();
        const jobs = normalizeJobs(jobsRes);
        const job = jobs.find((j) => j.id === jobId);
        if (!job) {
          toast.error("Job not found");
          router.push("/dashboard/recruiter");
          return;
        }
        setTitle(job.title || "");
        setDescription(job.description || "");
        setRequiredSkills(Array.isArray(job.required_skills) ? job.required_skills : []);
        setPreferredSkills(Array.isArray(job.preferred_skills) ? job.preferred_skills : []);
        setLocation(job.location || "");
        setEmploymentType(job.employment_type || "");
        setSeniority(job.seniority || "");
        setSalaryMin(job.salary_min != null ? String(job.salary_min) : "");
        setSalaryMax(job.salary_max != null ? String(job.salary_max) : "");
      } catch (err) {
        toast.error("Failed to load job");
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadJob();
  }, [jobId, router]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!jobId) return;
    setSaving(true);
    const payload = {
      title,
      description,
      required_skills: requiredSkills,
      preferred_skills: preferredSkills,
      location,
      remote: location.toLowerCase().includes("remote"),
      employment_type: employmentType || null,
      seniority: seniority || null,
      salary_min: salaryMin ? Number(salaryMin) : null,
      salary_max: salaryMax ? Number(salaryMax) : null,
    };
    try {
      try {
        await apiFetch(`/api/jobs/${jobId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      } catch {
        await api.createJob(payload);
      }
      toast.success("Job updated — re-matching candidates...");
      router.push(`/dashboard/recruiter/jobs/${jobId}/shortlist`);
    } catch (err) {
      toast.error("Failed to update job");
      console.error(err);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <section className="mx-auto w-full max-w-[760px] px-4 py-6 md:px-8 md:py-8">
        <div className="skeleton h-8 w-56" />
        <div className="mt-4 skeleton h-48 w-full" />
      </section>
    );
  }

  return (
    <section className="page-content mx-auto w-full max-w-[760px] px-4 py-6 md:px-8 md:py-8">
      <Link href={`/dashboard/recruiter/jobs/${jobId}/shortlist`} className="text-sm text-gray-500 transition-colors hover:text-gray-700">
        ← Back to shortlist
      </Link>
      <h1 className="mt-3 text-[32px] font-bold tracking-[-0.02em] text-gray-900">Edit job</h1>
      <p className="mt-1 text-[15px] text-gray-500">Update this role and re-run candidate matching.</p>

      <form onSubmit={onSubmit} className="mt-6">
        <article className="card mb-4 rounded-2xl p-7">
          <div className="mb-4 border-b border-gray-50 pb-3">
            <h2 className="text-[15px] font-semibold text-gray-900">Role details</h2>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <label className="block md:col-span-2">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Job title</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} className={inputClass} required />
            </label>
            <label className="block md:col-span-2">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Description</span>
              <textarea value={description} onChange={(e) => setDescription(e.target.value)} className={textareaClass} required />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Location</span>
              <input value={location} onChange={(e) => setLocation(e.target.value)} className={inputClass} />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Employment type</span>
              <input value={employmentType} onChange={(e) => setEmploymentType(e.target.value)} className={inputClass} />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Seniority</span>
              <input value={seniority} onChange={(e) => setSeniority(e.target.value)} className={inputClass} />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Salary min</span>
              <input type="number" value={salaryMin} onChange={(e) => setSalaryMin(e.target.value)} className={inputClass} />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium text-gray-700">Salary max</span>
              <input type="number" value={salaryMax} onChange={(e) => setSalaryMax(e.target.value)} className={inputClass} />
            </label>
          </div>
        </article>

        <article className="card mb-4 rounded-2xl p-7">
          <div className="mb-4 border-b border-gray-50 pb-3">
            <h2 className="text-[15px] font-semibold text-gray-900">Skills</h2>
          </div>
          <div className="space-y-4">
            <TagInput
              label="Required skills"
              tags={requiredSkills}
              setTags={setRequiredSkills}
              placeholder="Type a required skill..."
            />
            <TagInput
              label="Preferred skills"
              tags={preferredSkills}
              setTags={setPreferredSkills}
              placeholder="Type a preferred skill..."
            />
          </div>
        </article>

        <button
          type="submit"
          disabled={saving}
          className="inline-flex h-14 w-full items-center justify-center rounded-[14px] bg-[linear-gradient(135deg,#0891b2,#06b6d4)] text-base font-bold tracking-[-0.01em] text-white transition-all duration-150 hover:-translate-y-[1px] hover:shadow-[0_8px_24px_rgba(6,182,212,0.35)] active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {saving ? "Saving..." : "Save changes"}
        </button>
      </form>
    </section>
  );
}

const inputClass =
  "h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100";

const textareaClass =
  "min-h-[180px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100";
