"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ChevronDown, ChevronUp, Plus, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";

type BiasResult = {
  count: number;
  phrases: string[];
};

type MatchEvidence = {
  band?: "top" | "strong" | "moderate" | "low";
  skill_evidence?: Array<{ skill?: string; rating?: "strong" | "medium" | "gap" }>;
};

function normalizeMatches(input: any): MatchEvidence[] {
  if (Array.isArray(input)) return input;
  if (Array.isArray(input?.matches)) return input.matches;
  if (Array.isArray(input?.data)) return input.data;
  if (Array.isArray(input?.items)) return input.items;
  return [];
}

const usStates = [
  "Alabama","Alaska","Arizona","Arkansas","California","Colorado","Connecticut","Delaware","Florida","Georgia","Hawaii","Idaho",
  "Illinois","Indiana","Iowa","Kansas","Kentucky","Louisiana","Maine","Maryland","Massachusetts","Michigan","Minnesota","Mississippi",
  "Missouri","Montana","Nebraska","Nevada","New Hampshire","New Jersey","New Mexico","New York","North Carolina","North Dakota","Ohio",
  "Oklahoma","Oregon","Pennsylvania","Rhode Island","South Carolina","South Dakota","Tennessee","Texas","Utah","Vermont","Virginia",
  "Washington","West Virginia","Wisconsin","Wyoming",
];

function parseBiasResult(input: any): BiasResult {
  const phrases: string[] = [];
  const flags = input?.bias_flags || input?.flags || input?.signals || [];
  if (Array.isArray(flags)) {
    for (const flag of flags) {
      if (typeof flag === "string") phrases.push(flag);
      if (flag?.phrase) phrases.push(String(flag.phrase));
      if (flag?.text) phrases.push(String(flag.text));
    }
  }
  return { count: Number(input?.count ?? phrases.length ?? 0), phrases: Array.from(new Set(phrases)).filter(Boolean) };
}

function TagInput({
  label,
  helper,
  tone,
  tags,
  setTags,
  placeholder,
}: {
  label: string;
  helper: string;
  tone: "teal" | "amber";
  tags: string[];
  setTags: (tags: string[]) => void;
  placeholder: string;
}) {
  const [draft, setDraft] = useState("");
  const isTeal = tone === "teal";

  const addTag = () => {
    const next = draft.trim();
    if (!next) return;
    if (tags.some((t) => t.toLowerCase() === next.toLowerCase())) {
      setDraft("");
      return;
    }
    setTags([...tags, next]);
    setDraft("");
  };

  return (
    <div>
      <label className="text-sm font-medium text-gray-700">{label}</label>
      <div className="mt-2 rounded-xl border border-gray-200 bg-white p-2 focus-within:border-teal-500 focus-within:shadow-[0_0_0_3px_rgba(6,182,212,0.12)]">
        <div className="flex flex-wrap gap-1.5 pb-2">
          {tags.map((tag) => (
            <span
              key={tag}
              className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-semibold ${
                isTeal ? "border-teal-200 bg-teal-100 text-teal-700" : "border-amber-200 bg-amber-100 text-amber-700"
              }`}
            >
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
              addTag();
            }
          }}
          placeholder={placeholder}
            className="h-9 w-full border-0 px-2 text-sm outline-none ring-0 focus:ring-0"
        />
        <button
          type="button"
          onClick={addTag}
            className="btn-ghost inline-flex h-9 items-center gap-1 rounded-md border border-teal-200 px-3 text-xs font-semibold text-teal-700"
        >
          <Plus className="h-4 w-4" />
            Add +
        </button>
        </div>
      </div>
      <p className="mt-2 text-xs text-gray-500">{helper}</p>
    </div>
  );
}

export default function RecruiterNewJobPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [biasLoading, setBiasLoading] = useState(false);
  const [biasOpen, setBiasOpen] = useState(false);
  const [biasResult, setBiasResult] = useState<BiasResult>({ count: 0, phrases: [] });

  const [companyName, setCompanyName] = useState("");
  const [companyWebsite, setCompanyWebsite] = useState("");
  const [companyIndustry, setCompanyIndustry] = useState("");
  const [companySize, setCompanySize] = useState("");
  const [hiringContactTitle, setHiringContactTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [title, setTitle] = useState("");
  const [employmentType, setEmploymentType] = useState("");
  const [contractType, setContractType] = useState("");
  const [seniority, setSeniority] = useState("");
  const [workModel, setWorkModel] = useState<"remote" | "onsite" | "hybrid" | "">("");
  const [locationState, setLocationState] = useState("");
  const [locationCity, setLocationCity] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [salaryMax, setSalaryMax] = useState("");
  const [description, setDescription] = useState("");
  const [aboutCompany, setAboutCompany] = useState("");
  const [aboutTeam, setAboutTeam] = useState("");
  const [responsibilities, setResponsibilities] = useState("");
  const [minimumRequirements, setMinimumRequirements] = useState("");
  const [preferredQualifications, setPreferredQualifications] = useState("");
  const [competenciesBehaviors, setCompetenciesBehaviors] = useState("");
  const [benefitsSummary, setBenefitsSummary] = useState("");
  const [equalOpportunityText, setEqualOpportunityText] = useState("");
  const [customSections, setCustomSections] = useState<Array<{ id: string; title: string; content: string }>>([]);
  const [autofilling, setAutofilling] = useState(false);
  const [requiredSkills, setRequiredSkills] = useState<string[]>([]);
  const [preferredSkills, setPreferredSkills] = useState<string[]>([]);
  const [minYearsExperience, setMinYearsExperience] = useState("");
  const [educationRequired, setEducationRequired] = useState("");
  const [sponsorOPT, setSponsorOPT] = useState(false);
  const [sponsorH1B, setSponsorH1B] = useState(false);
  const [workAuthPolicy, setWorkAuthPolicy] = useState<"us_citizen_only" | "us_authorized" | "sponsorship_allowed" | "">("");
  const [clearanceRequired, setClearanceRequired] = useState(false);
  const [collectVeteranStatus, setCollectVeteranStatus] = useState(false);
  const [collectDisabilityStatus, setCollectDisabilityStatus] = useState(false);
  const [collectGenderRaceEthnicity, setCollectGenderRaceEthnicity] = useState(false);
  const [languagesRequired, setLanguagesRequired] = useState<string[]>([]);

  useEffect(() => {
    setCompanyName("");
    setCompanyWebsite("");
    setCompanyIndustry("");
    setCompanySize("");
    setHiringContactTitle("");
    setDepartment("");
    setTitle("");
    setEmploymentType("");
    setContractType("");
    setSeniority("");
    setWorkModel("");
    setLocationState("");
    setLocationCity("");
    setSalaryMin("");
    setSalaryMax("");
    setDescription("");
    setAboutCompany("");
    setAboutTeam("");
    setResponsibilities("");
    setMinimumRequirements("");
    setPreferredQualifications("");
    setCompetenciesBehaviors("");
    setBenefitsSummary("");
    setEqualOpportunityText("");
    setCustomSections([]);
    setRequiredSkills([]);
    setPreferredSkills([]);
    setMinYearsExperience("");
    setEducationRequired("");
    setSponsorOPT(false);
    setSponsorH1B(false);
    setWorkAuthPolicy("");
    setClearanceRequired(false);
    setCollectVeteranStatus(false);
    setCollectDisabilityStatus(false);
    setCollectGenderRaceEthnicity(false);
    setLanguagesRequired([]);
  }, []);

  const charCount = description.length;
  const hasBiasFlags = biasResult.count > 0;

  const location = `${locationCity || "Remote-ready"}, ${locationState}, USA`;
  const remote = workModel === "remote";
  const workAuthRequired = useMemo(() => {
    if (!workAuthPolicy) return [];
    if (workAuthPolicy === "us_citizen_only") return ["us_citizen"];
    const items: string[] = ["us_citizen", "green_card"];
    if (workAuthPolicy === "sponsorship_allowed") {
      if (sponsorOPT) items.push("opt", "need_sponsorship");
      if (sponsorH1B) items.push("h1b", "need_sponsorship");
    } else {
      if (sponsorOPT) items.push("opt");
      if (sponsorH1B) items.push("h1b");
    }
    return Array.from(new Set(items));
  }, [workAuthPolicy, sponsorOPT, sponsorH1B]);

  const combinedDescription = useMemo(() => {
    const companyMeta = [
      companyName ? `Company: ${companyName}` : "",
      hiringContactTitle ? `Hiring Contact: ${hiringContactTitle}` : "",
      department ? `Department: ${department}` : "",
      `Work Model: ${workModel}`,
      `Contract Type: ${contractType}`,
      `Work Auth Policy: ${workAuthPolicy}`,
      `Collect Veteran Status: ${collectVeteranStatus ? "Yes" : "No"}`,
      `Collect Disability Status: ${collectDisabilityStatus ? "Yes" : "No"}`,
      `Collect Gender/Race/Ethnicity: ${collectGenderRaceEthnicity ? "Yes" : "No"}`,
    ]
      .filter(Boolean)
      .join(" | ");

    const sections = [
      description.trim() ? `Job Description:\n${description.trim()}` : "",
      aboutCompany.trim() ? `\n\nWho We Are:\n${aboutCompany.trim()}` : "",
      aboutTeam.trim() ? `\n\nThe Team:\n${aboutTeam.trim()}` : "",
      responsibilities.trim() ? `\n\nJob Responsibilities:\n${responsibilities.trim()}` : "",
      minimumRequirements.trim() ? `\n\nMinimum Requirements:\n${minimumRequirements.trim()}` : "",
      preferredQualifications.trim() ? `\n\nPreferred Qualifications:\n${preferredQualifications.trim()}` : "",
      competenciesBehaviors.trim() ? `\n\nCompetencies and Behaviors:\n${competenciesBehaviors.trim()}` : "",
      benefitsSummary.trim() ? `\n\nBenefits:\n${benefitsSummary.trim()}` : "",
      equalOpportunityText.trim() ? `\n\nEqual Opportunity:\n${equalOpportunityText.trim()}` : "",
      ...customSections
        .filter((section) => section.title.trim() && section.content.trim())
        .map((section) => `\n\n${section.title.trim()}:\n${section.content.trim()}`),
      companyMeta ? `\n\nInternal Hiring Notes:\n${companyMeta}` : "",
    ].filter(Boolean);

    return sections.join("");
  }, [
    companyName,
    hiringContactTitle,
    department,
    workModel,
    contractType,
    workAuthPolicy,
    collectVeteranStatus,
    collectDisabilityStatus,
    collectGenderRaceEthnicity,
    description,
    aboutCompany,
    aboutTeam,
    responsibilities,
    minimumRequirements,
    preferredQualifications,
    competenciesBehaviors,
    benefitsSummary,
    equalOpportunityText,
    customSections,
  ]);

  const submitPayload = useMemo(
    () => ({
      title,
      description: combinedDescription,
      required_skills: requiredSkills,
      preferred_skills: preferredSkills,
      location,
      remote,
      employment_type: employmentType,
      seniority,
      salary_min: Number(salaryMin || 0),
      salary_max: Number(salaryMax || 0),
      min_years_experience: Number(minYearsExperience || 0),
      education_required: educationRequired,
      visa_sponsorship: sponsorOPT || sponsorH1B,
      work_auth_required: workAuthRequired,
      languages_required: languagesRequired,
      clearance_required: clearanceRequired,
    }),
    [
      title,
      combinedDescription,
      requiredSkills,
      preferredSkills,
      location,
      remote,
      employmentType,
      seniority,
      salaryMin,
      salaryMax,
      minYearsExperience,
      educationRequired,
      sponsorOPT,
      sponsorH1B,
      workAuthRequired,
      languagesRequired,
      clearanceRequired,
    ]
  );

  const onBlurDescription = async () => {
    if (!description.trim()) return;
    setBiasLoading(true);
    try {
      const result = await api.biasCheck(description);
      setBiasResult(parseBiasResult(result));
    } catch (err) {
      console.error(err);
    } finally {
      setBiasLoading(false);
    }
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !description.trim()) {
      toast.error("Job title and job description are required");
      return;
    }
    if (!companyName.trim()) {
      toast.error("Company name is required");
      return;
    }
    if (workModel === "hybrid" && !locationCity.trim()) {
      toast.error("For hybrid roles, please provide a city");
      return;
    }
    setLoading(true);
    try {
      localStorage.setItem(
        "th_recruiter_profile",
        JSON.stringify({
          company_name: companyName.trim(),
          hiring_title: hiringContactTitle.trim(),
          company_website: companyWebsite.trim(),
          company_industry: companyIndustry.trim(),
          company_size: companySize.trim(),
        })
      );
      try {
        await api.createCompany({
          name: companyName.trim(),
          website: companyWebsite.trim() || undefined,
          industry: companyIndustry.trim() || undefined,
          size: companySize.trim() || undefined,
        });
      } catch {
        // Non-blocking. Job creation should still continue.
      }
      const created = await api.createJob(submitPayload);
      const jobId = created?.job_id || created?.id || created?.job?.id;
      toast.success("Job posted. Finding candidates...");
      if (jobId) router.push(`/dashboard/recruiter/jobs/${jobId}/shortlist`);
      else router.push("/dashboard/recruiter");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to post job");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const onAutofillFromCandidatePool = async () => {
    setAutofilling(true);
    try {
      const jobsRes = await api.listJobs();
      const jobs = Array.isArray(jobsRes?.jobs) ? jobsRes.jobs : Array.isArray(jobsRes) ? jobsRes : [];
      const candidateJobs = jobs.slice(0, 5);

      let allMatches: MatchEvidence[] = [];
      for (const job of candidateJobs) {
        if (!job?.id) continue;
        try {
          const res = await api.getJobMatches(job.id);
          allMatches = allMatches.concat(normalizeMatches(res));
        } catch {
          // keep going if one job fails
        }
      }

      if (allMatches.length === 0) {
        toast.error("No candidate evidence found yet. Open any shortlist first.");
        return;
      }

      const weighted = new Map<string, number>();
      for (const match of allMatches) {
        const band = String(match.band || "").toLowerCase();
        const bandBoost = band === "top" || band === "strong" ? 1.5 : 1;
        const evidence = Array.isArray(match.skill_evidence) ? match.skill_evidence : [];
        for (const item of evidence) {
          const raw = String(item?.skill || "").trim();
          if (!raw) continue;
          const key = raw.toLowerCase();
          const rating = String(item?.rating || "").toLowerCase();
          const base = rating === "strong" ? 2 : rating === "medium" ? 1 : 0.4;
          weighted.set(key, (weighted.get(key) || 0) + base * bandBoost);
        }
      }

      const ranked = Array.from(weighted.entries())
        .sort((a, b) => b[1] - a[1])
        .map(([skill]) => skill.replace(/\b\w/g, (c) => c.toUpperCase()));

      const required = ranked.slice(0, 8);
      const preferred = ranked.slice(8, 14);
      if (required.length === 0) {
        toast.error("Could not infer skills from candidate evidence.");
        return;
      }

      setRequiredSkills(required);
      if (preferred.length > 0) setPreferredSkills(preferred);

      if (!title.trim()) setTitle(`${required.slice(0, 2).join(" / ")} Engineer`);
      if (!description.trim()) {
        setDescription(
          `We are hiring an engineer to build production AI applications using ${required.slice(0, 4).join(", ")}. This role focuses on shipping reliable features, integrating model APIs, and collaborating across product and data teams.`
        );
      }
      if (!responsibilities.trim()) {
        setResponsibilities(
          `- Build and integrate AI features with ${required.slice(0, 3).join(", ")}\n- Deliver production-ready services with testing and observability\n- Collaborate with data and product teams to ship business-impacting solutions`
        );
      }
      if (!minimumRequirements.trim()) {
        setMinimumRequirements(
          `- Hands-on experience with ${required.slice(0, 5).join(", ")}\n- Strong software engineering fundamentals\n- Ability to troubleshoot and optimize production systems`
        );
      }
      if (!preferredQualifications.trim() && preferred.length > 0) {
        setPreferredQualifications(`- Nice to have: ${preferred.join(", ")}`);
      }

      toast.success("Autofilled from current candidate skill evidence.");
    } catch (err) {
      toast.error("Failed to autofill from candidate pool");
      console.error(err);
    } finally {
      setAutofilling(false);
    }
  };

  return (
    <section className="page-content mx-auto w-full max-w-[760px] px-4 py-6 md:px-8 md:py-8">
      <Link href="/dashboard/recruiter" className="text-sm text-gray-500 transition-colors hover:text-gray-700">
        ← All jobs
      </Link>
      <h1 className="mt-3 text-[32px] font-bold tracking-[-0.02em] text-gray-900">Post a new job</h1>
      <p className="mt-1 text-[15px] text-gray-500">
        Our AI matches candidates based on their actual GitHub work, not keywords.
      </p>
      <div className="mt-4">
        <button
          type="button"
          onClick={onAutofillFromCandidatePool}
          disabled={autofilling}
          className="btn-ghost inline-flex h-10 items-center rounded-md border border-teal-200 bg-teal-50 px-4 text-sm font-semibold text-teal-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {autofilling ? "Analyzing candidate pool..." : "Use candidate pool skills"}
        </button>
      </div>

      <form onSubmit={onSubmit} className="mt-6">
        <SectionCard title="Company & hiring context">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Company name">
              <input value={companyName} onChange={(e) => setCompanyName(e.target.value)} className={inputClass} required />
            </Field>
            <Field label="Hiring contact title">
              <input value={hiringContactTitle} onChange={(e) => setHiringContactTitle(e.target.value)} className={inputClass} placeholder="e.g. Engineering Manager" />
            </Field>
            <Field label="Company website">
              <input value={companyWebsite} onChange={(e) => setCompanyWebsite(e.target.value)} className={inputClass} placeholder="https://company.com" />
            </Field>
            <Field label="Industry">
              <input value={companyIndustry} onChange={(e) => setCompanyIndustry(e.target.value)} className={inputClass} placeholder="e.g. FinTech" />
            </Field>
            <Field label="Company size">
              <select value={companySize} onChange={(e) => setCompanySize(e.target.value)} className={inputClass}>
                <option value="">Select size</option>
                <option value="1-10">1-10</option>
                <option value="11-50">11-50</option>
                <option value="51-200">51-200</option>
                <option value="201-500">201-500</option>
                <option value="500+">500+</option>
              </select>
            </Field>
            <Field label="Job title">
              <input value={title} onChange={(e) => setTitle(e.target.value)} className={inputClass} required />
            </Field>
            <Field label="Department">
              <input value={department} onChange={(e) => setDepartment(e.target.value)} className={inputClass} placeholder="e.g. Data Platform" />
            </Field>
          </div>
        </SectionCard>

        <SectionCard title="Role setup">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Employment type">
              <select value={employmentType} onChange={(e) => setEmploymentType(e.target.value)} className={inputClass}>
                <option value="">Select employment type</option>
                <option value="full-time">Full-time</option>
                <option value="part-time">Part-time</option>
                <option value="contract">Contract</option>
                <option value="intern">Intern</option>
                <option value="co-op">Co-op</option>
              </select>
            </Field>
            <Field label="Contract type">
              <select value={contractType} onChange={(e) => setContractType(e.target.value)} className={inputClass}>
                <option value="">Select contract type</option>
                <option value="permanent">Permanent</option>
                <option value="contract">Contract</option>
                <option value="fixed-term">Fixed-term</option>
              </select>
            </Field>
            <Field label="Seniority">
              <select value={seniority} onChange={(e) => setSeniority(e.target.value)} className={inputClass}>
                <option value="">Select seniority</option>
                <option value="entry">Entry-level</option>
                <option value="junior">Junior</option>
                <option value="mid">Mid</option>
                <option value="senior">Senior</option>
                <option value="lead">Lead</option>
              </select>
            </Field>
            <Field label="Work model">
              <select value={workModel} onChange={(e) => setWorkModel(e.target.value as "remote" | "onsite" | "hybrid" | "")} className={inputClass}>
                <option value="">Select work model</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">On-site</option>
              </select>
            </Field>
          </div>
        </SectionCard>

        <SectionCard title="Location & compensation">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="State (USA)">
              <select value={locationState} onChange={(e) => setLocationState(e.target.value)} className={inputClass}>
                <option value="">Select state</option>
                {usStates.map((state) => (
                  <option key={state} value={state}>
                    {state}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="City">
              <input value={locationCity} onChange={(e) => setLocationCity(e.target.value)} className={inputClass} placeholder="e.g. Indianapolis" />
            </Field>
            <Field label="Salary min (USD)">
              <input type="number" value={salaryMin} onChange={(e) => setSalaryMin(e.target.value)} className={inputClass} />
            </Field>
            <Field label="Salary max (USD)">
              <input type="number" value={salaryMax} onChange={(e) => setSalaryMax(e.target.value)} className={inputClass} />
            </Field>
          </div>
        </SectionCard>

        <SectionCard title="Job description">
          <label className="text-sm text-gray-600">
            Paste your full job description. Our AI reads this to find matching candidates.
          </label>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value.slice(0, 5000))}
            onBlur={onBlurDescription}
            className="mt-2 min-h-[180px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
            required
          />
          <p className="mt-1 text-right text-xs text-gray-400">{charCount} / 5000</p>

          {biasLoading && <p className="mt-2 text-xs text-gray-500">Checking for potential bias signals...</p>}
          {hasBiasFlags && (
            <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3">
              <button
                type="button"
                onClick={() => setBiasOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-3 text-left"
              >
                <span className="inline-flex items-center gap-2 text-sm font-semibold text-amber-800">
                  <AlertTriangle className="h-4 w-4" />⚠ {biasResult.count} potential bias signals detected.
                </span>
                {biasOpen ? <ChevronUp className="h-4 w-4 text-amber-700" /> : <ChevronDown className="h-4 w-4 text-amber-700" />}
              </button>
              {biasOpen && (
                <ul className="mt-2 space-y-1 text-xs text-amber-800">
                  {biasResult.phrases.map((phrase) => (
                    <li key={phrase}>• {phrase}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {!hasBiasFlags && !biasLoading && description.trim() && (
            <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm font-medium text-emerald-700">
              ✓ No bias signals detected in your job description
            </div>
          )}
        </SectionCard>

        <SectionCard title="ATS long-form sections">
          <div className="space-y-4">
            <Field label="Who we are (company overview)">
              <textarea
                value={aboutCompany}
                onChange={(e) => setAboutCompany(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="Company mission, AI strategy, market context, etc."
              />
            </Field>
            <Field label="The team">
              <textarea
                value={aboutTeam}
                onChange={(e) => setAboutTeam(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="Describe team composition and collaboration model."
              />
            </Field>
            <Field label="Minimum requirements">
              <textarea
                value={minimumRequirements}
                onChange={(e) => setMinimumRequirements(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="Education, years of experience, technical baseline requirements."
              />
            </Field>
            <Field label="Preferred qualifications">
              <textarea
                value={preferredQualifications}
                onChange={(e) => setPreferredQualifications(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="Nice-to-have domain knowledge, certifications, ecosystem experience."
              />
            </Field>
            <Field label="Competencies and behaviors">
              <textarea
                value={competenciesBehaviors}
                onChange={(e) => setCompetenciesBehaviors(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="Communication, collaboration, adaptability, ownership, learning agility."
              />
            </Field>
            <Field label="Benefits summary">
              <textarea
                value={benefitsSummary}
                onChange={(e) => setBenefitsSummary(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="Healthcare, retirement, PTO, bonuses, parental leave, etc."
              />
            </Field>
            <Field label="Equal opportunity statement">
              <textarea
                value={equalOpportunityText}
                onChange={(e) => setEqualOpportunityText(e.target.value)}
                className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                placeholder="EEO statement and protected class language."
              />
            </Field>
          </div>
        </SectionCard>

        <SectionCard title="Job responsibilities">
          <textarea
            value={responsibilities}
            onChange={(e) => setResponsibilities(e.target.value)}
            className="min-h-[140px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
            placeholder="List key responsibilities, expected ownership, and reporting structure."
          />
        </SectionCard>

        <SectionCard title="Custom sections">
          <p className="mb-3 text-sm text-gray-500">
            Add recruiter-defined sections (for example: relocation policy, interview process, compliance notes).
          </p>
          <div className="space-y-4">
            {customSections.map((section) => (
              <div key={section.id} className="rounded-lg border border-gray-200 p-4">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <input
                    value={section.title}
                    onChange={(e) =>
                      setCustomSections((prev) => prev.map((s) => (s.id === section.id ? { ...s, title: e.target.value } : s)))
                    }
                    className={inputClass}
                    placeholder="Section title"
                  />
                  <button
                    type="button"
                    onClick={() => setCustomSections((prev) => prev.filter((s) => s.id !== section.id))}
                    className="inline-flex h-11 items-center rounded-md border border-gray-200 px-3 text-sm font-semibold text-gray-700 transition-all hover:bg-gray-50 active:scale-[0.97]"
                  >
                    Remove
                  </button>
                </div>
                <textarea
                  value={section.content}
                  onChange={(e) =>
                    setCustomSections((prev) => prev.map((s) => (s.id === section.id ? { ...s, content: e.target.value } : s)))
                  }
                  className="min-h-[120px] w-full rounded-md border border-gray-200 p-3 text-base leading-relaxed outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                  placeholder="Section content"
                />
              </div>
            ))}
            <button
              type="button"
              onClick={() =>
                setCustomSections((prev) => [...prev, { id: String(Date.now() + Math.random()), title: "", content: "" }])
              }
              className="inline-flex h-11 items-center gap-2 rounded-md border border-gray-200 px-4 text-sm font-semibold text-gray-700 transition-all hover:bg-gray-50 active:scale-[0.97]"
            >
              <Plus className="h-4 w-4" />
              Add custom section
            </button>
          </div>
        </SectionCard>

        <SectionCard title="Required skills">
          <TagInput
            label="Must-have skills"
            helper="Add must-have technical skills (e.g. Python, Docker, React)"
            tone="teal"
            tags={requiredSkills}
            setTags={setRequiredSkills}
            placeholder="Type a required skill..."
          />
        </SectionCard>

        <SectionCard title="Preferred skills">
          <TagInput
            label="Nice-to-have skills"
            helper="Nice-to-have skills — candidates with these rank higher"
            tone="amber"
            tags={preferredSkills}
            setTags={setPreferredSkills}
            placeholder="Type a preferred skill..."
          />
        </SectionCard>

        <SectionCard title="Eligibility & HR controls">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Min years experience">
              <input type="number" value={minYearsExperience} onChange={(e) => setMinYearsExperience(e.target.value)} className={inputClass} />
            </Field>
            <Field label="Education required">
              <select value={educationRequired} onChange={(e) => setEducationRequired(e.target.value)} className={inputClass}>
                <option value="">Select education requirement</option>
                <option value="any">Any</option>
                <option value="bachelors">Bachelor&apos;s</option>
                <option value="masters">Master&apos;s</option>
                <option value="phd">PhD</option>
              </select>
            </Field>
            <Field label="OPT sponsorship">
              <label className="inline-flex h-11 items-center gap-3 rounded-md border border-gray-200 px-3">
                <input type="checkbox" checked={sponsorOPT} onChange={(e) => setSponsorOPT(e.target.checked)} className="h-4 w-4 accent-teal-600" />
                <span className="text-sm text-gray-700">{sponsorOPT ? "Enabled" : "Disabled"}</span>
              </label>
            </Field>
            <Field label="H1B sponsorship">
              <label className="inline-flex h-11 items-center gap-3 rounded-md border border-gray-200 px-3">
                <input type="checkbox" checked={sponsorH1B} onChange={(e) => setSponsorH1B(e.target.checked)} className="h-4 w-4 accent-teal-600" />
                <span className="text-sm text-gray-700">{sponsorH1B ? "Enabled" : "Disabled"}</span>
              </label>
            </Field>
            <Field label="Work authorization requirement">
              <select value={workAuthPolicy} onChange={(e) => setWorkAuthPolicy(e.target.value as typeof workAuthPolicy)} className={inputClass}>
                <option value="">Select policy</option>
                <option value="us_citizen_only">US citizen only</option>
                <option value="us_authorized">US work authorized</option>
                <option value="sponsorship_allowed">Sponsorship allowed</option>
              </select>
            </Field>
            <Field label="Security clearance required">
              <label className="inline-flex h-11 items-center gap-3 rounded-md border border-gray-200 px-3">
                <input
                  type="checkbox"
                  checked={clearanceRequired}
                  onChange={(e) => setClearanceRequired(e.target.checked)}
                  className="h-4 w-4 accent-teal-600"
                />
                <span className="text-sm text-gray-700">{clearanceRequired ? "Required" : "Not required"}</span>
              </label>
            </Field>
          </div>
          <div className="mt-4">
            <TagInput
              label="Languages required"
              helper="Optional language requirements for customer-facing or global roles."
              tone="amber"
              tags={languagesRequired}
              setTags={setLanguagesRequired}
              placeholder="e.g. English, Spanish"
            />
          </div>
        </SectionCard>

        <SectionCard title="EEO & compliance collection">
          <p className="mb-3 text-sm text-gray-500">
            These controls define what candidate self-ID data your workflow asks for. They are stored as compliance notes and do not hard-filter matching.
          </p>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Field label="Collect veteran status">
              <label className="inline-flex h-11 items-center gap-3 rounded-md border border-gray-200 px-3">
                <input
                  type="checkbox"
                  checked={collectVeteranStatus}
                  onChange={(e) => setCollectVeteranStatus(e.target.checked)}
                  className="h-4 w-4 accent-teal-600"
                />
                <span className="text-sm text-gray-700">{collectVeteranStatus ? "Yes" : "No"}</span>
              </label>
            </Field>
            <Field label="Collect disability status">
              <label className="inline-flex h-11 items-center gap-3 rounded-md border border-gray-200 px-3">
                <input
                  type="checkbox"
                  checked={collectDisabilityStatus}
                  onChange={(e) => setCollectDisabilityStatus(e.target.checked)}
                  className="h-4 w-4 accent-teal-600"
                />
                <span className="text-sm text-gray-700">{collectDisabilityStatus ? "Yes" : "No"}</span>
              </label>
            </Field>
            <Field label="Collect gender/race/ethnicity">
              <label className="inline-flex h-11 items-center gap-3 rounded-md border border-gray-200 px-3">
                <input
                  type="checkbox"
                  checked={collectGenderRaceEthnicity}
                  onChange={(e) => setCollectGenderRaceEthnicity(e.target.checked)}
                  className="h-4 w-4 accent-teal-600"
                />
                <span className="text-sm text-gray-700">{collectGenderRaceEthnicity ? "Yes" : "No"}</span>
              </label>
            </Field>
          </div>
        </SectionCard>

        <button
          type="submit"
          disabled={loading}
          className="inline-flex h-14 w-full items-center justify-center rounded-[14px] bg-[linear-gradient(135deg,#0891b2,#06b6d4)] text-base font-bold tracking-[-0.01em] text-white transition-all duration-150 hover:-translate-y-[1px] hover:shadow-[0_8px_24px_rgba(6,182,212,0.35)] active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? "Analyzing your job description..." : "Post job & find candidates →"}
        </button>
        <p className="mt-2 text-center text-xs text-gray-400">
          Our AI will search and score candidates from your talent pool
        </p>
      </form>
    </section>
  );
}

function SectionCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <article className="card mb-4 rounded-2xl p-7">
      <div className="mb-4 border-b border-gray-50 pb-3">
        <h2 className="text-[15px] font-semibold text-gray-900">{title}</h2>
      </div>
      {children}
    </article>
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
