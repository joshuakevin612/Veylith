import type { ReactNode } from "react";

import { ApiError } from "@/lib/api/client";
import type { Counts, Severity } from "@/lib/api/contract-draft";

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];

export const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "bg-red-600 text-white",
  high: "bg-orange-500 text-black",
  medium: "bg-amber-300 text-black",
  low: "bg-sky-200 text-black",
};

export const CARD = "rounded-lg border border-zinc-200 p-4 dark:border-zinc-800";
export const MUTED = "text-sm text-zinc-600 dark:text-zinc-400";
export const BUTTON =
  "rounded-md border border-zinc-300 px-3 py-1.5 text-sm font-medium hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-900";

export function grade(score: number) {
  if (score >= 90) return "A";
  if (score >= 80) return "B";
  if (score >= 70) return "C";
  if (score >= 60) return "D";
  return "F";
}

export function ScoreGauge({ score, size = 96 }: { score: number | null; size?: number }) {
  const colour = score === null ? "#a1a1aa" : score >= 80 ? "#10b981" : score >= 60 ? "#f59e0b" : "#ef4444";
  const label = score === null ? "Not scanned yet" : `Score ${score} of 100, grade ${grade(score)}`;
  return (
    <svg viewBox="0 0 36 36" width={size} height={size} role="img" aria-label={label} className="shrink-0">
      <circle cx="18" cy="18" r="15.9" fill="none" stroke="currentColor" strokeOpacity="0.15" strokeWidth="3" />
      <circle
        cx="18" cy="18" r="15.9" fill="none" stroke={colour} strokeWidth="3"
        strokeDasharray={`${score ?? 0} 100`} transform="rotate(-90 18 18)"
      />
      <text x="18" y="19" textAnchor="middle" fontSize="11" fontWeight="600" fill="currentColor">
        {score === null ? "–" : grade(score)}
      </text>
      <text x="18" y="26" textAnchor="middle" fontSize="5" fill="currentColor">
        {score ?? ""}
      </text>
    </svg>
  );
}

export function SeverityBadge({ severity, count }: { severity: Severity; count?: number }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium capitalize ${SEVERITY_STYLE[severity]}`}>
      {count === undefined ? severity : `${count} ${severity}`}
    </span>
  );
}

export function CountBadges({ counts }: { counts: Counts }) {
  const present = SEVERITIES.filter((s) => counts[s] > 0);
  if (present.length === 0) return <span className={MUTED}>No open findings</span>;
  return (
    <span className="flex flex-wrap gap-1.5">
      {present.map((s) => <SeverityBadge key={s} severity={s} count={counts[s]} />)}
    </span>
  );
}

export function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={`${CARD} flex flex-col items-center gap-2 py-10 text-center`}>
      <p className="font-medium">{title}</p>
      {children}
    </div>
  );
}

export function Loading() {
  return (
    <div role="status" aria-label="Loading" className="flex flex-col gap-3">
      {[0, 1, 2].map((i) => <div key={i} className="h-24 animate-pulse rounded-lg bg-zinc-100 dark:bg-zinc-900" />)}
    </div>
  );
}

export function Failure({ error, retry }: { error: Error; retry: () => void }) {
  if (error instanceof ApiError && error.status === 401) {
    return (
      <Notice title="You are signed out">
        {/* A full page load is needed: this route belongs to the API, not to Next.js. */}
        <a className={BUTTON} href="/api/auth/github/login">Sign in with GitHub</a>
      </Notice>
    );
  }
  return (
    <Notice title="Could not load this data">
      <p className={MUTED}>{error.message}</p>
      <button type="button" className={BUTTON} onClick={retry}>Try again</button>
    </Notice>
  );
}
