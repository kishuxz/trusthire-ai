"use client";

import { type LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ icon: Icon, title, description, actionLabel, onAction }: EmptyStateProps) {
  return (
    <div className="empty-state flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-gray-50">
        <Icon className="h-10 w-10 text-gray-300" />
      </div>
      <h3 className="mb-1 text-base font-semibold text-gray-700">{title}</h3>
      <p className="mb-6 max-w-[280px] text-sm text-gray-400">{description}</p>
      {onAction && actionLabel && (
        <button onClick={onAction} className="btn-primary inline-flex h-11 items-center rounded-md px-4 text-sm">
          {actionLabel}
        </button>
      )}
    </div>
  );
}
