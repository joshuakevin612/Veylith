"use client";

import Link from "next/link";

import { isActive, loadOverview } from "@/lib/api/client";
import { useResource } from "@/lib/api/use-resource";

import { CARD, CountBadges, Failure, Loading, MUTED, Notice, ScoreGauge } from "./ui";

type Data = Awaited<ReturnType<typeof loadOverview>>;
const busy = (data: Data) => data.repos.some((r) => isActive(r.last_scan));

export function Overview() {
  const { data, error, reload } = useResource(loadOverview, "", busy);
  if (!data) return error ? <Failure error={error} retry={reload} /> : <Loading />;
  const { summary, repos } = data;
  if (repos.length === 0) {
    return (
      <Notice title="No repositories yet">
        <p className={MUTED}>
          <Link href="/connect" className="underline">Connect a repository</Link> to see its scan results here.
        </p>
      </Notice>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      {error && <Failure error={error} retry={reload} />}
      <section className={`${CARD} flex flex-wrap items-center gap-4`}>
        <ScoreGauge score={summary.score} />
        <div className="flex flex-col gap-2">
          <h1 className="text-xl font-semibold">Overview</h1>
          <p className={MUTED}>{summary.repositories} monitored repositories</p>
          <CountBadges counts={summary.counts} />
        </div>
      </section>
      <ul className="grid gap-3 sm:grid-cols-2">
        {repos.map((repo) => (
          <li key={repo.id}>
            <Link href={`/dashboard/repos/${repo.id}`} className={`${CARD} flex h-full items-center gap-3 hover:border-zinc-400`}>
              <ScoreGauge score={repo.score} size={64} />
              <span className="flex min-w-0 flex-col gap-1.5">
                <span className="truncate font-medium">{repo.full_name}</span>
                <span className={MUTED}>
                  {repo.last_scan ? `Last scan: ${repo.last_scan.status}` : "Not scanned yet"}
                </span>
                {repo.score !== null && <CountBadges counts={repo.counts} />}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
