"use client";

import { Briefcase, User } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";

type Role = "seeker" | "recruiter";

export default function SignupPage() {
  const router = useRouter();
  const { signup } = useAuth();

  const [role, setRole] = useState<Role>("seeker");
  const [name, setName] = useState("");
  const [githubUrl, setGithubUrl] = useState("");
  const [portfolioUrl, setPortfolioUrl] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [hiringTitle, setHiringTitle] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirmPassword) {
      toast.error("Passwords do not match");
      return;
    }
    if (!name.trim()) {
      toast.error(role === "recruiter" ? "Hiring manager name is required" : "Name is required");
      return;
    }
    if (role === "recruiter" && !companyName.trim()) {
      toast.error("Company name is required for recruiter signup");
      return;
    }
    setLoading(true);
    try {
      await signup(email, password, role, name);
      if (role === "seeker" && (githubUrl.trim() || portfolioUrl.trim())) {
        try {
          await api.connectProfile(githubUrl.trim() || undefined, portfolioUrl.trim() || undefined);
        } catch {
          // Non-blocking for signup flow.
        }
      }
      if (role === "recruiter") {
        localStorage.setItem(
          "th_recruiter_profile",
          JSON.stringify({ company_name: companyName.trim(), hiring_title: hiringTitle.trim() })
        );
      }
      toast.success("Account created");
      router.push(role === "seeker" ? "/dashboard/seeker" : "/dashboard/recruiter");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Signup failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="mx-auto min-h-[calc(100vh-64px)] w-full max-w-5xl px-6 py-10 page-content">
      <div className="mx-auto max-w-2xl text-center">
        <h1 className="text-3xl font-bold tracking-[-0.02em] text-gray-900">I am a...</h1>
        <p className="mt-2 text-sm text-gray-500">Choose your role to get started</p>
      </div>

      <div className="mt-8 grid grid-cols-1 gap-4 md:grid-cols-2">
        <button
          type="button"
          onClick={() => setRole("seeker")}
          className={cn(
            "relative h-[220px] rounded-2xl border p-7 text-left transition-all",
            role === "seeker"
              ? "border-2 border-teal-500 bg-teal-50 shadow-[0_8px_24px_rgba(6,182,212,0.12)]"
              : "border-gray-200 bg-white hover:border-gray-300"
          )}
        >
          {role === "seeker" && <span className="absolute right-4 top-4 text-teal-600">✓</span>}
          <User className="h-8 w-8 text-teal-600" />
          <h3 className="mt-6 text-lg font-semibold text-gray-900">I&apos;m looking for a job</h3>
          <p className="mt-2 text-sm text-gray-500">Sync GitHub, get matched on real skills</p>
        </button>

        <button
          type="button"
          onClick={() => setRole("recruiter")}
          className={cn(
            "relative h-[220px] rounded-2xl border p-7 text-left transition-all",
            role === "recruiter"
              ? "border-2 border-teal-500 bg-teal-50 shadow-[0_8px_24px_rgba(6,182,212,0.12)]"
              : "border-gray-200 bg-white hover:border-gray-300"
          )}
        >
          {role === "recruiter" && <span className="absolute right-4 top-4 text-teal-600">✓</span>}
          <Briefcase className="h-8 w-8 text-teal-600" />
          <h3 className="mt-6 text-lg font-semibold text-gray-900">I&apos;m hiring</h3>
          <p className="mt-2 text-sm text-gray-500">Post jobs, find candidates with evidence</p>
        </button>
      </div>

      <form onSubmit={onSubmit} className="card mx-auto mt-8 max-w-2xl rounded-2xl p-8">
        <h2 className="text-lg font-semibold text-gray-900">
          Create your account
        </h2>
        <p className="mt-1 text-sm text-gray-500">
          {role === "seeker"
            ? "Tell us enough to start matching you on real work."
            : "Set up your recruiter workspace and hiring identity."}
        </p>

        <label className="mt-5 block text-sm font-medium text-gray-700">
          {role === "seeker" ? "Full name" : "Hiring manager name"}
        </label>
        <input
          type="text"
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
        />

        {role === "recruiter" ? (
          <>
            <label className="mt-4 block text-sm font-medium text-gray-700">Company name</label>
            <input
              type="text"
              required
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
            />

            <label className="mt-4 block text-sm font-medium text-gray-700">Your role/title</label>
            <input
              type="text"
              placeholder="e.g. Engineering Manager"
              value={hiringTitle}
              onChange={(e) => setHiringTitle(e.target.value)}
              className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
            />
          </>
        ) : (
          <>
            <label className="mt-4 block text-sm font-medium text-gray-700">GitHub URL (optional)</label>
            <input
              type="url"
              placeholder="https://github.com/username"
              value={githubUrl}
              onChange={(e) => setGithubUrl(e.target.value)}
              className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
            />

            <label className="mt-4 block text-sm font-medium text-gray-700">Portfolio URL (optional)</label>
            <input
              type="url"
              placeholder="https://yourportfolio.com"
              value={portfolioUrl}
              onChange={(e) => setPortfolioUrl(e.target.value)}
              className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
            />
          </>
        )}

        <label className="mt-4 block text-sm font-medium text-gray-700">Email</label>
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
        />

        <label className="mt-4 block text-sm font-medium text-gray-700">Password</label>
        <input
          type="password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
        />

        <label className="mt-4 block text-sm font-medium text-gray-700">Confirm password</label>
        <input
          type="password"
          required
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          className="mt-2 h-11 w-full rounded-md border border-gray-200 px-3 text-base outline-none transition-all focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
        />

        <button disabled={loading} className="btn-primary mt-6 inline-flex h-12 w-full items-center justify-center rounded-md text-sm disabled:cursor-not-allowed disabled:opacity-60">
          {loading ? "Creating account..." : "Create account"}
        </button>

        <p className="mt-5 text-center text-sm text-gray-500">
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-teal-600 hover:text-teal-700">
            Sign in
          </Link>
        </p>
        <p className="mt-2 text-center text-[11px] text-gray-400">By signing up, you agree to our Terms of Service.</p>
      </form>
    </main>
  );
}
