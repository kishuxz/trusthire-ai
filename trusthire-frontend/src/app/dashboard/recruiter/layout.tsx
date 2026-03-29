"use client";

import { RouteGuard } from "@/components/RouteGuard";
import { RecruiterShell } from "@/components/recruiter/RecruiterShell";

export default function RecruiterLayout({ children }: { children: React.ReactNode }) {
  return (
    <RouteGuard requiredRole="recruiter">
      <RecruiterShell>{children}</RecruiterShell>
    </RouteGuard>
  );
}
