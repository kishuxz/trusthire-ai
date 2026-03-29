"use client";

import { RouteGuard } from "@/components/RouteGuard";
import { SeekerShell } from "@/components/seeker/SeekerShell";

export default function SeekerLayout({ children }: { children: React.ReactNode }) {
  return (
    <RouteGuard requiredRole="seeker">
      <SeekerShell>{children}</SeekerShell>
    </RouteGuard>
  );
}
