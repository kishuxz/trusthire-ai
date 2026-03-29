import Link from "next/link";
import { ArrowRight, Cpu, Github, Sparkles } from "lucide-react";
import { ReactNode } from "react";

export default function HomePage() {
  return (
    <main className="page-content">
      <section className="mx-auto w-full max-w-[1200px] px-6 pb-14 pt-20 md:pb-20 md:pt-24">
        <div className="grid items-center gap-12 md:grid-cols-[55%_45%]">
          <div>
            <p className="inline-flex rounded-full border border-teal-200 bg-teal-50 px-3 py-1 text-[11px] font-bold uppercase tracking-[0.08em] text-teal-700">
              AI-powered Hiring · Evidence-backed matching
            </p>
            <h1 className="mt-6 text-[42px] font-bold leading-[1.06] tracking-[-0.03em] text-gray-900 md:text-[54px]">
              Hire based on
              <br />
              <span className="text-teal-600">real work.</span>
              <br />
              Not keywords.
            </h1>
            <p className="mt-5 max-w-[470px] text-[17px] leading-7 text-gray-500">
              Connect GitHub once. Our AI reads your actual code, extracts real skills, and matches you to roles that fit. No resume games.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/signup" className="btn-primary btn-large inline-flex items-center gap-2">
                Find jobs with my GitHub <ArrowRight className="h-4 w-4" />
              </Link>
              <Link href="/signup" className="btn-ghost btn-large inline-flex items-center">
                I&apos;m hiring
              </Link>
            </div>
            <p className="mt-5 text-xs text-gray-400">
              73% of qualified candidates rejected by ATS unfairly · Evidence-backed scoring · Bias detection built-in
            </p>
          </div>

          <div className="mx-auto w-full max-w-[500px] -rotate-[1.5deg] rounded-[20px] border border-gray-200 bg-white p-4 shadow-[0_20px_60px_rgba(0,0,0,0.10)]">
            <div className="card rounded-2xl p-4">
              <div className="mb-4 flex items-center justify-between border-b border-gray-100 pb-3">
                <p className="text-sm font-semibold text-gray-900">Recruiter view · Shortlist</p>
                <div className="band-tabs">
                  <span className="band-tab active">Top</span>
                  <span className="band-tab">Strong</span>
                  <span className="band-tab">Moderate</span>
                </div>
              </div>
              <div className="space-y-3">
                <HeroCandidate name="Andrej Karpathy" score={95} band="top" skills={["Python", "ML", "Docker", "FastAPI"]} />
                <HeroCandidate name="Kishore Kumar" score={95} band="top" skills={["React", "Node.js", "TypeScript", "AWS"]} />
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="bg-white py-16">
        <div className="mx-auto w-full max-w-[1200px] px-6">
          <h2 className="text-center text-[32px] font-bold tracking-[-0.02em] text-gray-900">How TrustHire works</h2>
          <p className="mt-2 text-center text-sm text-gray-400">Three steps. No resumes. Just real evidence.</p>
          <div className="mt-10 grid gap-4 md:grid-cols-3">
            <StepCard
              step="01"
              icon={<Github className="h-6 w-6 text-teal-600" />}
              title="Connect GitHub"
              description="Link your GitHub in one click. We analyze all your repos, READMEs, and commit history."
            />
            <StepCard
              step="02"
              icon={<Cpu className="h-6 w-6 text-teal-600" />}
              title="AI extracts your skills"
              description="Our AI reads your actual code and extracts real skills, projects, and impact — not keywords."
            />
            <StepCard
              step="03"
              icon={<Sparkles className="h-6 w-6 text-teal-600" />}
              title="Get matched"
              description="Recruiters see evidence-backed scores. You get matched to roles that actually fit your work."
            />
          </div>
        </div>
      </section>

      <section className="bg-[linear-gradient(135deg,#0e7490,#06b6d4)] py-12">
        <div className="mx-auto grid w-full max-w-[1200px] grid-cols-2 gap-6 px-6 text-white md:grid-cols-4">
          <Metric value="73%" label="of resumes rejected by ATS unfairly" />
          <Metric value="2min" label="average time to sync GitHub" />
          <Metric value="95" label="top candidate match score today" />
          <Metric value="0" label="resumes required" />
        </div>
      </section>

      <section className="bg-white py-20">
        <div className="mx-auto max-w-[860px] px-6 text-center">
          <h2 className="text-[36px] font-bold tracking-[-0.02em] text-gray-900">Ready to hire on real evidence?</h2>
          <p className="mt-3 text-sm text-gray-500">
            Join recruiters already using TrustHire to find better candidates faster.
          </p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            <Link href="/signup" className="btn-primary btn-large inline-flex items-center gap-2">
              Start hiring free <ArrowRight className="h-4 w-4" />
            </Link>
            <Link href="/signup" className="btn-ghost btn-large inline-flex items-center">
              See a live demo
            </Link>
          </div>
          <p className="mt-4 text-xs text-gray-400">No credit card required · Free during beta</p>
        </div>
      </section>
    </main>
  );
}

function HeroCandidate({
  name,
  score,
  band,
  skills,
}: {
  name: string;
  score: number;
  band: "top" | "strong" | "moderate" | "low";
  skills: string[];
}) {
  return (
    <article className={`candidate-card band-${band} card rounded-xl p-4`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-gray-900">{name}</p>
          <p className="mt-1 text-xs text-gray-400">Evidence-backed profile</p>
        </div>
        <div className="score-badge rounded-lg px-2 py-1 text-right" data-score>
          <p className="stat-number text-xl leading-none text-gray-900">{score}</p>
          <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-teal-700">{band}</p>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {skills.map((skill) => (
          <span key={`${name}-${skill}`} className="skill-pill strong">
            {skill}
          </span>
        ))}
      </div>
    </article>
  );
}

function StepCard({ step, icon, title, description }: { step: string; icon: ReactNode; title: string; description: string }) {
  return (
    <article className="rounded-2xl bg-gray-50 p-7">
      <p className="font-mono text-5xl leading-none text-teal-100">{step}</p>
      <div className="mt-4">{icon}</div>
      <h3 className="mt-3 text-base font-semibold text-gray-900">{title}</h3>
      <p className="mt-2 text-sm leading-6 text-gray-500">{description}</p>
    </article>
  );
}

function Metric({ value, label }: { value: string; label: string }) {
  return (
    <div className="text-center md:border-r md:border-white/20 md:last:border-r-0">
      <p className="font-mono text-4xl font-medium">{value}</p>
      <p className="mx-auto mt-2 max-w-[180px] text-xs text-white/85">{label}</p>
    </div>
  );
}
