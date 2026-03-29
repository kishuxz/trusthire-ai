"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await login(email, password);
      const stored = localStorage.getItem("th_user");
      const user = stored ? JSON.parse(stored) : null;
      toast.success("Signed in successfully");
      router.push(user?.role === "seeker" ? "/dashboard/seeker" : "/dashboard/recruiter");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="grid min-h-[calc(100vh-64px)] grid-cols-1 md:grid-cols-[45%_55%]">
      <aside className="relative hidden overflow-hidden bg-[linear-gradient(160deg,#0e7490_0%,#06b6d4_60%,#22d3ee_100%)] p-12 md:block">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(255,255,255,0.2)_0,transparent_35%),repeating-linear-gradient(45deg,rgba(255,255,255,0.08)_0,rgba(255,255,255,0.08)_2px,transparent_2px,transparent_12px)]" />
        <div className="relative z-10 max-w-md">
          <h2 className="text-4xl font-bold tracking-[-0.02em] text-white">
            <span className="opacity-95">Trust</span>Hire
          </h2>
          <p className="mt-12 max-w-[340px] text-2xl italic leading-snug text-white">
            “The best candidates shouldn&apos;t have to guess why they were rejected.”
          </p>
          <ul className="mt-8 space-y-2 text-sm text-white/85">
            <li>✓ Real GitHub evidence, not keywords</li>
            <li>✓ Bias-aware candidate scoring</li>
            <li>✓ Explainable AI hiring decisions</li>
          </ul>
        </div>
      </aside>

      <section className="flex items-center justify-center px-6 py-12">
        <form onSubmit={onSubmit} className="card w-full max-w-[380px] rounded-2xl p-8">
          <p className="mb-4 text-center text-xl font-bold tracking-[-0.02em] text-gray-900 md:hidden">
            <span className="text-teal-600">Trust</span>Hire
          </p>
          <h1 className="text-[28px] font-bold tracking-[-0.02em] text-gray-900">Welcome back</h1>
          <p className="mt-2 text-sm text-gray-500">Sign in to your TrustHire account</p>

          <label className="mt-8 block text-sm font-medium text-gray-700">Email</label>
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

          <button disabled={loading} className="btn-primary mt-6 inline-flex h-12 w-full items-center justify-center rounded-md text-sm disabled:cursor-not-allowed disabled:opacity-60">
            {loading ? "Signing in..." : "Sign in"}
          </button>

          <div className="my-5 flex items-center gap-3 text-xs text-gray-400">
            <span className="h-px flex-1 bg-gray-100" />
            or
            <span className="h-px flex-1 bg-gray-100" />
          </div>

          <p className="mt-5 text-center text-sm text-gray-500">
            Don&apos;t have an account?{" "}
            <Link href="/signup" className="font-semibold text-teal-600 hover:text-teal-700">
              Sign up
            </Link>
          </p>
        </form>
      </section>
    </main>
  );
}
