"use client";

import { useState } from "react";

import { isActive, loadRepo, startScan } from "@/lib/api/client";
import { useResource } from "@/lib/api/use-resource";

import { Findings } from "./findings";
import { TrendChart } from "./trend-chart";
import { BUTTON, CARD, CountBadges, Failure, Loading, MUTED, Notice, ScoreGauge } from "./ui";

type Data = Awaited<ReturnType<typeof loadRepo>>;
const busy = (data: Data) => isActive(data.scans[0]);

export function RepoDetail({ id }: { id: string }) {
  const { data, error, reload } = useResource(loadRepo, id, busy);
  const [starting, setStarting] = useState(false);
  const [scanError, setScanError] = useState("");
  if (!data) return error ? <Failure error={error} retry={reload} /> : <Loading />;

  const { repo, scans, findings, trends } = data;
  const latest = scans[0];
  const finished = scans.find((s) => s.status === "done");
  const running = isActive(latest);

  async function scanNow() {
    setStarting(true);
    setScanError("");
    try {
      await startScan(repo.id);
      reload();
    } catch (e) {
      setScanError((e as Error).message);
    } finally {
      setStarting(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {error && <Failure error={error} retry={reload} />}
      <section className={`${CARD} flex flex-wrap items-center gap-4`}>
        <ScoreGauge score={repo.score} />
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-xl font-semibold break-all">{repo.full_name}</h1>
          <p className={MUTED} aria-live="polite">
            {running ? `Scan ${latest.status}…` : latest ? `Last scan: ${latest.status}` : "Not scanned yet"}
          </p>
          {repo.score !== null && <CountBadges counts={repo.counts} />}
        </div>
        <button type="button" className={`${BUTTON} ml-auto`} onClick={scanNow} disabled={starting || running}>
          Scan now
        </button>
        {scanError && <p role="alert" className="w-full text-sm text-red-600">{scanError}</p>}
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
          <Findings findings={findings} repo={repo.full_name} sha={finished.commit_sha} />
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
