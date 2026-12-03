"use client";

import { useState } from "react";

import type { Finding, FindingState, ScannerName, Severity } from "@/lib/api/contract-draft";

import { CARD, MUTED, Notice, SEVERITIES, SeverityBadge } from "./ui";

const SCANNERS: ScannerName[] = ["secrets", "deps", "sast"];
const STATES: FindingState[] = ["new", "existing", "fixed"];

function Select<T extends string>({ label, value, options, onChange }: {
  label: string; value: T | ""; options: T[]; onChange: (v: T | "") => void;
}) {
  return (
    <label className="flex items-center gap-1.5 text-sm">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value as T | "")}
        className="rounded-md border border-zinc-300 bg-background px-2 py-1 dark:border-zinc-700">
        <option value="">All</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );
}

function permalink(repo: string, sha: string, finding: Finding) {
  const path = finding.file_path.split("/").map(encodeURIComponent).join("/");
  const anchor = finding.line ? `#L${finding.line}` : "";
  return `https://github.com/${repo}/blob/${encodeURIComponent(sha)}/${path}${anchor}`;
}

export function Findings({ findings, repo, sha }: { findings: Finding[]; repo: string; sha: string | null }) {
  const [severity, setSeverity] = useState<Severity | "">("");
  const [scanner, setScanner] = useState<ScannerName | "">("");
  const [state, setState] = useState<FindingState | "">("");
  const shown = findings
    .filter((f) => (!severity || f.severity === severity) && (!scanner || f.scanner === scanner))
    // Fixed findings are history: they only show when asked for.
    .filter((f) => (state ? f.state === state : f.state !== "fixed"))
    .sort((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity));

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="mr-auto text-lg font-semibold">Findings ({shown.length})</h2>
        <Select label="Severity" value={severity} options={SEVERITIES} onChange={setSeverity} />
        <Select label="Scanner" value={scanner} options={SCANNERS} onChange={setScanner} />
        <Select label="State" value={state} options={STATES} onChange={setState} />
      </div>
      {shown.length === 0 && <Notice title="No findings match" />}
      <ul className="flex flex-col gap-2">
        {shown.map((f) => (
          <li key={f.id}>
            <details className={CARD}>
              <summary className="flex cursor-pointer flex-wrap items-center gap-2">
                <SeverityBadge severity={f.severity} />
                <span className="font-medium break-words">{f.title}</span>
                <span className={`${MUTED} ml-auto`}>{f.state}</span>
                <span className={`${MUTED} w-full font-mono break-all`}>
                  {f.file_path}{f.line ? `:${f.line}` : ""}
                </span>
              </summary>
              <div className="mt-3 flex flex-col gap-2">
                <pre className="overflow-x-auto rounded bg-zinc-100 p-3 text-sm dark:bg-zinc-900">{f.snippet}</pre>
                <p className="text-sm"><strong>How to fix:</strong> {f.remediation}</p>
                <p className={MUTED}>Rule {f.rule_id} · {f.scanner} scanner</p>
                {sha && f.state !== "fixed" && (
                  <a className="text-sm underline" href={permalink(repo, sha, f)} target="_blank" rel="noreferrer">
                    View on GitHub
                  </a>
                )}
              </div>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
