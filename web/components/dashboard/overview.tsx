"use client";

import Link from "next/link";

import { isActive, loadOverview } from "@/lib/api/client";
import { useResource } from "@/lib/api/use-resource";

import { CARD, CountBadges, Failure, H1, H2, LIST, Loading, MUTED, Notice, PRIMARY, ScoreGauge, SEVERITIES } from "./ui";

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
    <div className="flex flex-col gap-12">
      {error && <Failure error={error} retry={reload} />}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <h1 className={H1}>Overview</h1>
        <Link href="/connect" className={PRIMARY}>Connect a repository</Link>
      </header>

      <section aria-label="Totals" className={`${CARD} flex flex-col items-center gap-8 sm:flex-row sm:gap-12`}>
        <ScoreGauge score={summary.score} size={128} />
        <dl className="grid w-full grid-cols-2 gap-y-6 sm:grid-cols-4">
          {SEVERITIES.map((s) => (
            <div key={s} className="flex flex-col-reverse items-center border-taupe/15 sm:border-l">
              <dt className="text-sm capitalize text-sand">{s}</dt>
              <dd className="text-4xl font-light tabular-nums">{summary.counts[s]}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="flex flex-col gap-4">
        <h2 className={H2}>Repositories</h2>
        <ul className={LIST}>
          {repos.map((repo) => (
            <li key={repo.id}>
              <Link href={`/dashboard/repos/${repo.id}`}
                className="flex flex-wrap items-center gap-x-5 gap-y-3 px-6 py-5 transition-colors hover:bg-taupe/10">
                <ScoreGauge score={repo.score} size={52} />
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-medium">{repo.full_name}</span>
                  {repo.last_scan?.status !== "done" && (
                    <span className={MUTED}>
                      {repo.last_scan ? `Scan ${repo.last_scan.status}` : "Not scanned yet"}
                    </span>
                  )}
                </span>
                {repo.score !== null && <CountBadges counts={repo.counts} />}
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
