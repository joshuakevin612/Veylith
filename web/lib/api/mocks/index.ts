/** In-memory fixtures used when NEXT_PUBLIC_USE_MOCKS=1. No real data or credentials. */
import type { Counts, Finding, Repo, Scan, Severity, TrendPoint } from "../types";

const MOCK_SCAN_MS = 7000;

const none: Counts = { critical: 0, high: 0, medium: 0, low: 0 };

function count(findings: Finding[]): Counts {
  const counts = { ...none };
  for (const f of findings) if (f.state !== "fixed") counts[f.severity] += 1;
  return counts;
}

const score = (c: Counts) => Math.max(0, 100 - (25 * c.critical + 10 * c.high + 4 * c.medium + c.low));

function finding(
  id: number,
  scanner: Finding["scanner"],
  rule_id: string,
  severity: Severity,
  state: Finding["state"],
  title: string,
  file_path: string,
  line: number,
  snippet: string,
  remediation: string,
): Finding {
  return {
    id, scan_id: 3, repository_id: 1, scanner, rule_id, severity, state, title,
    file_path, line, snippet, remediation, fingerprint: `mock-${id}`, confidence: "medium", triage: null,
  };
}

const findings: Finding[] = [
  finding(1, "secrets", "github-token", "critical", "new", "GitHub token", "app/config.py", 1,
    "ghp_ab…wxyz", "Revoke and rotate this credential, then load it from an environment variable."),
  finding(2, "sast", "py-eval", "high", "existing", "eval() on a value that is not a constant",
    "app/views.py", 2, "return eval(request.args['q'])", "Parse the input explicitly."),
  finding(3, "deps", "GHSA-x84v-xcm2-53pg", "high", "existing", "requests 2.19.0: credentials leak on redirect",
    "requirements.txt", 1, "requests@2.19.0", "Upgrade requests from 2.19.0 to 2.20.0 or later."),
  finding(4, "sast", "js-inner-html", "medium", "existing", "HTML written from a value with innerHTML",
    "web/render.js", 1, "document.body.innerHTML = location.hash;", "Use textContent, or sanitise the HTML first."),
  finding(5, "sast", "py-weak-hash", "low", "fixed", "Weak hash function (MD5 or SHA-1)",
    "app/util.py", 8, "hashlib.md5(data)", "Use SHA-256."),
];

function scan(id: number, repository_id: number, counts: Counts, day: number): Scan {
  const at = `2026-11-${String(day).padStart(2, "0")}T10:00:00Z`;
  return {
    id, repository_id, commit_sha: `${id}`.repeat(40).slice(0, 40), branch: "main", trigger: "push",
    status: "done", score: score(counts), counts, started_at: at, finished_at: at, error: null,
  };
}

const scans: Scan[] = [
  scan(3, 1, count(findings), 28),
  scan(2, 1, { critical: 1, high: 3, medium: 2, low: 2 }, 21),
  scan(1, 1, { critical: 2, high: 3, medium: 3, low: 2 }, 14),
];

let pendingSince: number | null = null;

/** Let a manual scan move through queued, running and done so polling can be seen. */
function advance() {
  if (pendingSince === null) return;
  const age = Date.now() - pendingSince;
  const latest = scans[0];
  if (age > MOCK_SCAN_MS) {
    const counts = count(findings);
    const now = new Date().toISOString();
    scans[0] = { ...latest, status: "done", counts, score: score(counts), finished_at: now };
    pendingSince = null;
  } else if (age > MOCK_SCAN_MS / 3) {
    scans[0] = { ...latest, status: "running", started_at: new Date(pendingSince).toISOString() };
  }
}

function repos(): Repo[] {
  const done = scans.find((s) => s.status === "done") ?? null;
  return [
    {
      id: 1, full_name: "octo-demo/vulnerable-app", default_branch: "main", active: true,
      scan_all_branches: false, score: done?.score ?? null, counts: done?.counts ?? none, last_scan: scans[0],
    },
    {
      id: 2, full_name: "octo-demo/new-project", default_branch: "main", active: true,
      scan_all_branches: false, score: null, counts: none, last_scan: null,
    },
  ];
}

function trends(id: number): TrendPoint[] {
  return scans
    .filter((s) => s.repository_id === id && s.status === "done")
    .map((s) => ({
      scan_id: s.id, commit_sha: s.commit_sha, finished_at: s.finished_at!, score: s.score!, counts: s.counts,
    }))
    .reverse();
}

export function mockRequest(path: string, method: string): unknown {
  advance();
  if (path === "/api/repos") return repos();
  if (path === "/api/dashboard/summary") {
    const first = repos()[0];
    return { repositories: repos().length, score: first.score, counts: first.counts };
  }
  const match = path.match(/^\/api\/repos\/(\d+)(?:\/(\w+))?$/);
  const repo = repos().find((r) => r.id === Number(match?.[1]));
  if (!match || !repo) throw new Error("Not found");
  if (method === "POST") {
    pendingSince = Date.now();
    const queued: Scan = {
      ...scan(scans.length + 1, repo.id, none, 28),
      trigger: "manual", status: "queued", score: null, started_at: null, finished_at: null,
    };
    if (repo.id === 1) scans.unshift(queued);
    return queued;
  }
  if (match[2] === "scans") return scans.filter((s) => s.repository_id === repo.id);
  if (match[2] === "findings") return repo.id === 1 ? findings : [];
  if (match[2] === "trends") return trends(repo.id);
  return repo;
}
