import * as React from "react";

import { cn } from "@/lib/utils";

export const Progress = ({ value, className }: { value: number; className?: string }) => (
  <div className={cn("h-2 w-full overflow-hidden rounded-full bg-muted", className)}>
    <div className="h-full bg-primary transition-all" style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }} />
  </div>
);

export const Separator = ({ className }: { className?: string }) => <div className={cn("h-px w-full bg-border", className)} />;

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("animate-pulse rounded-md bg-muted", className)} />;

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground">{children}</div>;
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="ops-page-header mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="ops-page-title text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="ops-page-description mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}
