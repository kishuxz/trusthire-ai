"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";

export function RouteGuard({
  children,
  requiredRole,
}: {
  children: React.ReactNode;
  requiredRole: "seeker" | "recruiter";
}) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (!user) {
      router.push("/login");
      return;
    }
    if (user.role !== requiredRole) {
      router.push(user.role === "seeker" ? "/dashboard/seeker" : "/dashboard/recruiter");
    }
  }, [user, loading, requiredRole, router]);

  if (loading || !user || user.role !== requiredRole) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-teal-500 border-t-transparent" />
      </div>
    );
  }

  return <>{children}</>;
}
