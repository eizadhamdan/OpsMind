import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const pct = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined || Number.isNaN(v) ? "–" : `${(v * 100).toFixed(digits)}%`;

export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleString() : "–");

export const shortId = (s?: string) => (s ? s.slice(0, 8) : "");
