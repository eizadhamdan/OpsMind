import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva("ops-badge inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium", {
  variants: {
    variant: {
      default: "border-transparent bg-primary/10 text-primary",
      secondary: "border-transparent bg-secondary text-secondary-foreground",
      outline: "text-foreground",
      success: "border-transparent bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
      warning: "border-transparent bg-amber-500/15 text-amber-700 dark:text-amber-300",
      danger: "border-transparent bg-red-500/15 text-red-700 dark:text-red-300",
      info: "border-transparent bg-indigo-500/15 text-indigo-700 dark:text-indigo-300",
    },
  },
  defaultVariants: { variant: "default" },
});

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export function StatusBadge({ status }: { status?: string }) {
  const v: Record<string, BadgeProps["variant"]> = {
    completed: "success", succeeded: "success", indexed: "success", executed: "success", allowed: "success", approved: "success",
    resolved: "success", active: "success", running: "info", processing: "info", queued: "secondary", pending: "warning",
    awaiting_approval: "warning", approval_required: "warning", investigating: "info", open: "warning", mitigated: "info",
    failed: "danger", denied: "danger", rejected: "danger", error: "danger", superseded: "secondary", expired: "secondary",
  };
  return <Badge variant={v[status ?? ""] ?? "outline"}>{status ?? "–"}</Badge>;
}
