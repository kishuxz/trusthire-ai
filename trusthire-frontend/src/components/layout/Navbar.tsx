"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Menu, X } from "lucide-react";
import { useMemo, useState } from "react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";

type NavItem = { href: string; label: string };

function getInitials(email: string) {
  return email
    .split("@")[0]
    .split(/[._-]/)
    .map((p) => p[0]?.toUpperCase())
    .filter(Boolean)
    .slice(0, 2)
    .join("");
}

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = useMemo<NavItem[]>(() => {
    if (!user) return [];
    if (user.role === "seeker") {
      return [
        { href: "/dashboard/seeker", label: "Dashboard" },
        { href: "/dashboard/seeker/matches", label: "Matches" },
        { href: "/dashboard/seeker/profile", label: "Profile" },
      ];
    }
    return [
      { href: "/dashboard/recruiter", label: "Dashboard" },
      { href: "/dashboard/recruiter/jobs/new", label: "Post Job" },
    ];
  }, [user]);

  const onLogout = async () => {
    await logout();
    router.push("/login");
  };

  if (pathname?.startsWith("/dashboard")) return null;

  return (
    <header className="sticky top-0 z-50 border-b border-[rgba(232,244,247,0.8)] bg-white/85 backdrop-blur-2xl">
      <div className="mx-auto flex h-16 w-full max-w-[1280px] items-center justify-between px-4 md:px-6">
        <Link href="/" className="inline-flex items-center gap-2 text-xl font-bold tracking-[-0.02em]">
          <span>
            <span className="text-teal-600">Trust</span>
            <span className="text-gray-900">Hire</span>
          </span>
          <span className="rounded-full border border-teal-200 bg-teal-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-teal-700">
            AI-powered
          </span>
        </Link>

        <nav className="hidden items-center gap-6 md:flex">
          {navItems.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn("text-sm font-medium transition-colors", active ? "text-teal-700" : "text-gray-500 hover:text-gray-900")}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-2 md:flex">
          {!user ? (
            <>
              <Link
                href="/login"
                className="btn-ghost inline-flex h-10 items-center rounded-lg px-4 text-sm font-semibold"
              >
                Sign in
              </Link>
              <Link
                href="/signup"
                className="btn-primary inline-flex h-10 items-center rounded-lg px-4 text-sm"
              >
                Start hiring free →
              </Link>
            </>
          ) : (
            <>
              {user.role === "seeker" && (
                <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
                  <span className="h-2 w-2 rounded-full bg-emerald-500" />
                  Open
                </div>
              )}
              <button
                onClick={onLogout}
                className="avatar avatar-teal inline-flex h-9 w-9 items-center justify-center text-xs transition-all hover:brightness-95"
                aria-label="Log out"
                title="Log out"
              >
                {getInitials(user.email)}
              </button>
            </>
          )}
        </div>

        <button
          className="inline-flex h-10 w-10 items-center justify-center rounded-md text-gray-600 transition-colors hover:bg-gray-100 md:hidden"
          onClick={() => setMobileOpen((v) => !v)}
          aria-label="Open menu"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-gray-100 bg-white md:hidden">
          <div className="space-y-1 px-4 py-3">
            {navItems.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="block rounded-md px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50"
              >
                {item.label}
              </Link>
            ))}
            {!user && (
              <>
                <Link href="/login" className="block rounded-md px-3 py-2 text-sm text-gray-700 hover:bg-gray-50">
                  Sign in
                </Link>
                <Link href="/signup" className="block rounded-md bg-teal-500 px-3 py-2 text-sm font-semibold text-white">
                  Get started →
                </Link>
              </>
            )}
            {user && (
              <button
                onClick={onLogout}
                className="w-full rounded-md px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50"
              >
                Log out
              </button>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
