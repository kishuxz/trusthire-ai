"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LayoutDashboard, LogOut, PlusCircle, Users } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

function getInitials(email: string) {
  return email
    .split("@")[0]
    .split(/[._-]/)
    .map((p) => p[0]?.toUpperCase())
    .filter(Boolean)
    .slice(0, 2)
    .join("");
}

export function RecruiterShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [recruiterProfile, setRecruiterProfile] = useState<{ company_name?: string; hiring_title?: string; company_website?: string }>(
    {}
  );

  useEffect(() => {
    try {
      const raw = localStorage.getItem("th_recruiter_profile");
      if (!raw) return;
      setRecruiterProfile(JSON.parse(raw));
    } catch {
      // Ignore malformed local data.
    }
  }, []);

  const navItems = useMemo(
    () => [
      { href: "/dashboard/recruiter", label: "Dashboard", icon: LayoutDashboard },
      { href: "/dashboard/recruiter/jobs/new", label: "Post Job", icon: PlusCircle },
      { href: "/dashboard/recruiter/candidates", label: "Candidates", icon: Users },
    ],
    []
  );

  const onLogout = async () => {
    await logout();
    router.push("/login");
  };

  return (
    <div className="min-h-screen bg-[var(--surface-page)]">
      <div className="mx-auto flex w-full max-w-[1440px]">
        <aside className="sticky top-0 hidden h-screen w-[240px] flex-col border-r border-[var(--border-default)] bg-white md:flex">
          <div className="px-6 pb-4 pt-6">
            <Link href="/" className="inline-flex items-center gap-2 text-xl font-bold tracking-[-0.02em]">
              <span className="text-teal-600">Trust</span>
              <span className="text-gray-900">Hire</span>
              <span className="rounded-full bg-teal-50 px-2 py-0.5 text-[10px] font-semibold text-teal-700">Beta</span>
            </Link>
          </div>

          <nav className="flex-1 space-y-1 px-3 py-3">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active =
                pathname === item.href ||
                (item.href !== "/dashboard/recruiter" && pathname?.startsWith(item.href));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-all duration-150",
                    active
                      ? "border-l-[3px] border-teal-500 bg-teal-50 text-teal-700"
                      : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
                  )}
                >
                  <Icon className="h-4 w-4" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="border-t border-gray-100 p-3">
            <div className="mb-2 flex items-center gap-3 rounded-md px-2 py-1.5">
              <div className="avatar avatar-teal flex h-9 w-9 items-center justify-center text-xs">
                {getInitials(user?.email || "TR")}
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-gray-700">
                  {recruiterProfile.company_name || "Recruiter workspace"}
                </p>
                <p className="truncate text-[11px] text-gray-500">
                  {recruiterProfile.hiring_title || "Hiring team"} · {user?.email || "recruiter@company.com"}
                </p>
              </div>
            </div>
            <button
              onClick={onLogout}
              className="inline-flex h-9 w-full items-center justify-center gap-2 rounded-md border border-gray-200 text-sm font-medium text-gray-600 transition-all duration-150 hover:bg-gray-50 hover:text-gray-900 active:scale-[0.97]"
            >
              <LogOut className="h-4 w-4" />
              Log out
            </button>
          </div>
        </aside>

        <main className="w-full">{children}</main>
      </div>
    </div>
  );
}
