"use client";

import Link from "next/link";
import { useState } from "react";

import {
  disconnectRepo, isActive, loadBranches, loadRepo, repoKey, scanAll, setScanAllBranches, startScan,
} from "@/lib/api/client";
import type { Disconnected, ScanAllResult } from "@/lib/api/types";
import { useResource } from "@/lib/api/use-resource";

import { Findings } from "./findings";
import { TrendChart } from "./trend-chart";
import { BUTTON, CARD, CountBadges, Failure, Loading, MUTED, Notice, ScoreGauge } from "./ui";

type Data = Awaited<ReturnType<typeof loadRepo>>;
const busy = (data: Data) => isActive(data.scans[0]);
const never = () => false;
const SKIPPED: Record<ScanAllResult["skipped"][number]["reason"], string> = {
  limit: "over the 20-branch limit",
  up_to_date: "already scanned",
  cooldown: "scanned less than a minute ago",
};

export function RepoDetail({ id }: { id: string }) {
  const [selected, setSelected] = useState("");
  const { data, error, reload } = useResource(loadRepo, repoKey(id, selected), busy);
  const branches = useResource(loadBranches, id, never);
  const [working, setWorking] = useState(false);
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [disconnected, setDisconnected] = useState<Disconnected>();

  if (disconnected) {
    return (
      <Notice title="Repository disconnected">
        {disconnected.message && <p role="alert" className={MUTED}>{disconnected.message}</p>}
        <Link href="/dashboard" className={BUTTON}>Back to dashboard</Link>
      </Notice>
    );
  }
  if (!data) return error ? <Failure error={error} retry={reload} /> : <Loading />;

  const { repo, branch, scans, findings, trends } = data;
  if (!repo.active) {
    return (
      <Notice title="Repository disconnected">
        <Link href="/connect" className={BUTTON}>Connect it again</Link>
      </Notice>
    );
  }
  const latest = scans[0];
  const finished = scans.find((s) => s.status === "done");
  const running = isActive(latest);
  const names = branches.data?.map((b) => b.name) ?? [repo.default_branch];

  async function act(action: () => Promise<unknown>) {
    setWorking(true);
    setActionError("");
    setNotice("");
    try {
      await action();
      reload();
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setWorking(false);
    }
  }

  const scanEverything = () =>
    act(async () => {
      const { queued, skipped } = await scanAll(repo.id);
      const left = skipped.map((s) => `${s.name} (${SKIPPED[s.reason]})`).join(", ");
      setNotice(`Scans queued or running: ${queued.length}.${left ? ` Skipped: ${left}.` : ""}`);
    });

  return (
    <div className="flex flex-col gap-6">
      {error && <Failure error={error} retry={reload} />}
      <section className={`${CARD} flex flex-wrap items-center gap-4`}>
        <ScoreGauge score={finished?.score ?? null} />
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-xl font-semibold break-all">{repo.full_name}</h1>
          <p className={MUTED} aria-live="polite">
            {running ? `Scan ${latest.status}…` : latest ? `Last scan: ${latest.status}` : "Not scanned yet"}
          </p>
          {finished && <CountBadges counts={finished.counts} />}
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <button type="button" className={BUTTON} onClick={() => act(() => startScan(repo.id, branch))} disabled={working || running}>
            Scan now
          </button>
          <button type="button" className={BUTTON} onClick={scanEverything} disabled={working}>
            Scan all branches
          </button>
        </div>
        <div className="flex w-full flex-wrap items-center gap-4 text-sm">
          <label className="flex items-center gap-1.5">
            Branch
            <select value={branch} onChange={(e) => setSelected(e.target.value)}
              className="max-w-60 rounded-md border border-zinc-300 bg-background px-2 py-1 dark:border-zinc-700">
              {(names.includes(branch) ? names : [branch, ...names]).map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={repo.scan_all_branches} disabled={working}
              onChange={(e) => act(() => setScanAllBranches(repo.id, e.target.checked))} />
            Scan pushes to every branch
          </label>
          {confirming ? (
            <span className="ml-auto flex items-center gap-2">
              Stop monitoring?
              <button type="button" className={BUTTON} disabled={working}
                onClick={() => act(async () => setDisconnected(await disconnectRepo(repo.id)))}>
                Yes, disconnect
              </button>
              <button type="button" className={BUTTON} onClick={() => setConfirming(false)}>Cancel</button>
            </span>
          ) : (
            <button type="button" className={`${BUTTON} ml-auto`} onClick={() => setConfirming(true)}>Disconnect</button>
          )}
        </div>
        {branches.error && <p className={`${MUTED} w-full`}>Could not list branches: {branches.error.message}</p>}
        {notice && <p role="status" className={`${MUTED} w-full`}>{notice}</p>}
        {actionError && <p role="alert" className="w-full text-sm text-red-600">{actionError}</p>}
        {latest?.status === "failed" && (
          <p role="alert" className="w-full text-sm text-red-600">
            The last scan failed{latest.error ? `: ${latest.error}` : "."}
          </p>
        )}
      </section>

      {!finished ? (
        <Notice title="No finished scan yet">
          <p className={MUTED}>Push a commit or start a scan to see results.</p>
        </Notice>
      ) : (
        <>
          <TrendChart points={trends} />
          <Findings key={branch} findings={findings} repoId={repo.id} repo={repo.full_name}
            sha={finished.commit_sha} onChange={reload} />
          <section className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold">Scan history</h2>
            <div className={`${CARD} overflow-x-auto`}>
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>{["Commit", "Trigger", "Status", "Score", "Finished"].map((h) => <th key={h} className="pr-4 pb-2 font-medium">{h}</th>)}</tr>
                </thead>
                <tbody>
                  {scans.map((s) => (
                    <tr key={s.id} className="border-t border-zinc-200 dark:border-zinc-800">
                      <td className="py-1.5 pr-4 font-mono">{s.commit_sha.slice(0, 7)}</td>
                      <td className="pr-4">{s.trigger}</td>
                      <td className="pr-4">{s.status}</td>
                      <td className="pr-4">{s.score ?? "–"}</td>
                      <td className="whitespace-nowrap">{s.finished_at ? new Date(s.finished_at).toLocaleString() : "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
