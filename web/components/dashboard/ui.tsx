import type { ReactNode } from "react";

import { ApiError } from "@/lib/api/client";
import type { Counts, Severity } from "@/lib/api/types";

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];

// One warm scale: the more severe, the more solid the mark.
export const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "border-porcelain bg-porcelain text-onyx",
  high: "border-taupe bg-taupe text-onyx",
  medium: "border-taupe/70 bg-taupe/15 text-porcelain",
  low: "border-taupe/30 text-sand",
};

// Keep the number of glass panels on a page small: lists go inside one panel as divided rows.
export const CARD = "glass p-6 sm:p-8";
export const LIST = "glass divide-y divide-taupe/15 overflow-hidden";
export const MUTED = "text-sm leading-6 text-sand";
export const H1 = "text-4xl font-semibold tracking-[-0.035em] sm:text-6xl";
export const H2 = "text-2xl font-semibold tracking-tight sm:text-3xl";
const PILL = "inline-flex h-9 items-center justify-center rounded-full px-4 text-sm font-medium transition-colors disabled:opacity-40";
export const BUTTON = `${PILL} border border-taupe/30 hover:border-taupe hover:bg-taupe/10`;
export const PRIMARY = `${PILL} bg-porcelain text-onyx hover:bg-zinc-300`;
export const FIELD = "h-9 rounded-lg border border-taupe/30 bg-onyx px-3 text-sm";

export function grade(score: number) {
  if (score >= 90) return "A";
  if (score >= 80) return "B";
  if (score >= 70) return "C";
  if (score >= 60) return "D";
  return "F";
}

export function ScoreGauge({ score, size = 96 }: { score: number | null; size?: number }) {
  const label = score === null ? "Not scanned yet" : `Score ${score} of 100, grade ${grade(score)}`;
  return (
    <svg viewBox="0 0 120 120" width={size} height={size} role="img" aria-label={label} className="shrink-0">
      <circle cx="60" cy="60" r="52" fill="none" stroke="rgba(177,159,145,0.18)" strokeWidth="5" />
      {score !== null && (
        <circle
          className="gauge" cx="60" cy="60" r="52" fill="none" stroke="var(--porcelain)" strokeWidth="5"
          strokeLinecap="round" pathLength={100} strokeDasharray={`${score} 100`} transform="rotate(-90 60 60)"
        />
      )}
      <text x="60" y={size >= 80 ? 68 : 73} textAnchor="middle" fontSize={size >= 80 ? 32 : 40} fontWeight="300" fill="var(--porcelain)">
        {score ?? "–"}
      </text>
      {score !== null && size >= 80 && (
        <text x="60" y="88" textAnchor="middle" fontSize="13" fill="var(--color-sand)">
          Grade {grade(score)}
        </text>
      )}
    </svg>
  );
}

export function SeverityBadge({ severity, count }: { severity: Severity; count?: number }) {
  return (
    <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${SEVERITY_STYLE[severity]}`}>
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
    <div className={`${CARD} flex flex-col items-center gap-3 py-14 text-center`}>
      <p className="text-2xl font-semibold tracking-tight">{title}</p>
      {children}
    </div>
  );
}

export function Loading() {
  return (
    <div role="status" aria-label="Loading" className="flex flex-col gap-3">
      {[0, 1, 2].map((i) => <div key={i} className="h-32 animate-pulse rounded-2xl bg-taupe/10" />)}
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
