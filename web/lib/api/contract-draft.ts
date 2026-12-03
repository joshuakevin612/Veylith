/**
 * TEMPORARY, hand-written response shapes proposed by Dev B (see docs/HANDOFF_FOR_DEV_A.md).
 * api/openapi.json does not describe these endpoints yet. Once it does, replace each
 * type with `components["schemas"][...]` from ./schema and delete this file.
 */
export type Severity = "critical" | "high" | "medium" | "low";
export type ScannerName = "secrets" | "deps" | "sast";
export type FindingState = "new" | "existing" | "fixed";
export type Counts = Record<Severity, number>;

export type Scan = {
  id: number;
  repository_id: number;
  commit_sha: string;
  branch: string;
  trigger: "push" | "manual" | "initial";
  status: "queued" | "running" | "done" | "failed";
  score: number | null;
  counts: Counts;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
};

/** GET /api/repos (list) and GET /api/repos/{id} */
export type Repo = {
  id: number;
  full_name: string;
  default_branch: string;
  active: boolean;
  score: number | null;
  counts: Counts;
  last_scan: Scan | null;
};

/** GET /api/repos/{id}/findings: findings of the latest finished scan, including fixed ones */
export type Finding = {
  id: number;
  scan_id: number;
  repository_id: number;
  scanner: ScannerName;
  rule_id: string;
  severity: Severity;
  title: string;
  file_path: string;
  line: number | null;
  snippet: string;
  remediation: string;
  fingerprint: string;
  state: FindingState;
};

/** GET /api/repos/{id}/trends: finished scans, oldest first */
export type TrendPoint = {
  scan_id: number;
  commit_sha: string;
  finished_at: string;
  score: number;
  counts: Counts;
};

/** GET /api/dashboard/summary */
export type Summary = { repositories: number; score: number | null; counts: Counts };
