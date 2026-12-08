"use client";

import { useState } from "react";

import { toast } from "@/components/feedback";

import { triage } from "@/lib/api/client";
import type { Confidence, Finding, FindingState, ScannerName, Severity, TriageStatus } from "@/lib/api/types";

import { BUTTON, FIELD, H2, LIST, MUTED, Notice, SEVERITIES, SeverityBadge } from "./ui";

const SCANNERS: ScannerName[] = ["secrets", "deps", "sast"];
const STATES: FindingState[] = ["new", "existing", "fixed"];
const CONFIDENCES: Confidence[] = ["high", "medium", "low"];
const TRIAGE_LABEL: Record<TriageStatus, string> = { ignored: "ignored", false_positive: "false positive" };

function Select<T extends string>({ label, value, options, onChange }: {
  label: string; value: T | ""; options: T[]; onChange: (v: T | "") => void;
}) {
  return (
    <label className="flex flex-col gap-1.5 text-sm text-taupe">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value as T | "")}
        className={`${FIELD} w-full capitalize text-porcelain`}>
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

const place = (f: Finding) => (f.line ? `${f.file_path}:${f.line}` : f.file_path);

/** One upgrade fixes every advisory of a package version; other problems group by rule. */
const groupKey = (f: Finding) => (f.scanner === "deps" ? `deps:${f.snippet}` : `${f.scanner}:${f.rule_id}`);

/** `findings` must already be sorted worst first. */
function group(findings: Finding[]) {
  const groups = new Map<string, Finding[]>();
  for (const f of findings) {
    const members = groups.get(groupKey(f));
    if (members) members.push(f);
    else groups.set(groupKey(f), [f]);
  }
  return [...groups];
}

const FIXED_IN = / to (\S+) or later\.$/;

/** The advice once; for dependencies, the highest fixed version covers every advisory. */
function advice(findings: Finding[]) {
  if (findings[0].scanner !== "deps") return findings[0].remediation;
  const version = (f: Finding) => f.remediation.match(FIXED_IN)?.[1] ?? "";
  const [best] = findings
    .filter(version)
    .sort((a, b) => version(b).localeCompare(version(a), undefined, { numeric: true }));
  if (!best) return findings[0].remediation;
  return findings.every(version) ? best.remediation : `${best.remediation} Some advisories list no fixed version.`;
}

type Decide = (findings: Finding[], status: TriageStatus | null) => void;

function TriageButtons({ findings, all, disabled, decide }: {
  findings: Finding[]; all?: boolean; disabled: boolean; decide: Decide;
}) {
  const current = findings.filter((f) => f.state !== "fixed");
  const open = current.filter((f) => !f.triage);
  const decided = current.filter((f) => f.triage);
  const suffix = all ? " all" : "";
  return (
    <div className="flex flex-wrap gap-2">
      {open.length > 0 && (
        <>
          <button type="button" className={BUTTON} disabled={disabled} onClick={() => decide(open, "ignored")}>
            Ignore{suffix}
          </button>
          <button type="button" className={BUTTON} disabled={disabled} onClick={() => decide(open, "false_positive")}>
            False positive{suffix}
          </button>
        </>
      )}
      {decided.length > 0 && (
        <button type="button" className={BUTTON} disabled={disabled} onClick={() => decide(decided, null)}>
          Undo{suffix}
        </button>
      )}
    </div>
  );
}

function Group({ findings, repo, sha, disabled, decide }: {
  findings: Finding[]; repo: string; sha: string | null; disabled: boolean; decide: Decide;
}) {
  const [index, setIndex] = useState(0);
  const places = [...new Set(findings.map(place))];
  const files = new Set(findings.map((f) => f.file_path)).size;
  const added = findings.filter((f) => f.state === "new").length;
  const first = findings[0];
  const single = findings.length === 1;
  const selected = Math.min(index, places.length - 1);
  const here = findings.filter((f) => place(f) === places[selected]);
  const advisories = new Set(findings.map((f) => f.rule_id)).size;
  const title = first.scanner === "deps" && advisories > 1 ? `${first.snippet}: ${advisories} advisories` : first.title;

  return (
    <details className="group px-6 py-5 open:bg-taupe/5">
      <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-2">
        <SeverityBadge severity={first.severity} />
        <span className="font-medium break-words">{title}</span>
        <span className={`${MUTED} ml-auto`}>
          {single ? first.state !== "existing" && first.state : added > 0 && `${added} new`}
          {single && first.triage && ` · ${TRIAGE_LABEL[first.triage.status]}`}
        </span>
        <span className={`${MUTED} w-full break-all`}>
          {places.length === 1
            ? <span className="font-mono">{places[0]}</span>
            : `${places.length} places in ${files} ${files === 1 ? "file" : "files"}`}
        </span>
      </summary>
      <div className="mt-5 flex flex-col gap-4 border-t border-taupe/15 pt-5">
        <p className="text-sm"><strong>How to fix:</strong> {advice(findings)}</p>
        {places.length > 1 && (
          <>
            <ul className="flex max-h-40 flex-col items-start overflow-y-auto">
              {places.map((p, i) => (
                <li key={p}>
                  <button type="button" onClick={() => setIndex(i)} aria-current={i === selected}
                    className={`text-left font-mono text-sm break-all ${i === selected ? "font-semibold" : "underline"}`}>
                    {p}
                  </button>
                </li>
              ))}
            </ul>
            <div className="flex items-center gap-2">
              <button type="button" className={BUTTON} disabled={selected === 0} onClick={() => setIndex(selected - 1)}>
                Previous
              </button>
              <button type="button" className={BUTTON} disabled={selected === places.length - 1} onClick={() => setIndex(selected + 1)}>
                Next
              </button>
              <span className={MUTED}>{selected + 1} of {places.length}</span>
            </div>
          </>
        )}
        <pre className="overflow-x-auto rounded-lg bg-black/40 p-4 text-sm">{here[0].snippet}</pre>
        {here.map((f) => (
          <p key={f.id} className={MUTED}>
            {here.length > 1 && `${f.title} · `}{f.confidence} confidence
            {f.triage && ` · ${TRIAGE_LABEL[f.triage.status]}`}
          </p>
        ))}
        {sha && here[0].state !== "fixed" && (
          <a className="text-sm underline" href={permalink(repo, sha, here[0])} target="_blank" rel="noreferrer">
            View on GitHub
          </a>
        )}
        <TriageButtons findings={here} disabled={disabled} decide={decide} />
        {places.length > 1 && <TriageButtons findings={findings} all disabled={disabled} decide={decide} />}
      </div>
    </details>
  );
}

export function Findings({ findings, repoId, repo, sha, onChange }: {
  findings: Finding[]; repoId: number; repo: string; sha: string | null; onChange: () => void;
}) {
  const [severity, setSeverity] = useState<Severity | "">("");
  const [scanner, setScanner] = useState<ScannerName | "">("");
  const [state, setState] = useState<FindingState | "">("");
  const [confidence, setConfidence] = useState<Confidence | "">("");
  const [showTriaged, setShowTriaged] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const shown = findings
    .filter((f) => (!severity || f.severity === severity) && (!scanner || f.scanner === scanner))
    .filter((f) => (!confidence || f.confidence === confidence) && (showTriaged || !f.triage))
    // Fixed findings are history: they only show when asked for.
    .filter((f) => (state ? f.state === state : f.state !== "fixed"))
    .sort((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity));

  const decide: Decide = async (chosen, status) => {
    setSaving(true);
    setError("");
    try {
      await triage(repoId, chosen.map((f) => f.id), status);
      toast(status === "ignored" ? "Ignored" : status ? "Marked as false positive" : "Restored");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
      onChange();
    }
  };

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className={H2}>Findings ({shown.length})</h2>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="size-4 accent-taupe" checked={showTriaged} onChange={(e) => setShowTriaged(e.target.checked)} />
          Show triaged
        </label>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Select label="Severity" value={severity} options={SEVERITIES} onChange={setSeverity} />
        <Select label="Scanner" value={scanner} options={SCANNERS} onChange={setScanner} />
        <Select label="State" value={state} options={STATES} onChange={setState} />
        <Select label="Confidence" value={confidence} options={CONFIDENCES} onChange={setConfidence} />
      </div>
      {error && <p role="alert" className="text-sm text-porcelain">{error}</p>}
      {shown.length === 0 && <Notice title="No findings match" />}
      <ul className={shown.length ? LIST : "hidden"}>
        {group(shown).map(([key, members]) => (
          <li key={key}>
            <Group findings={members} repo={repo} sha={sha} disabled={saving} decide={decide} />
          </li>
        ))}
      </ul>
    </section>
  );
}
