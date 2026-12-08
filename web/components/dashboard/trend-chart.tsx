import type { TrendPoint } from "@/lib/api/types";

import { CARD, MUTED } from "./ui";

const W = 720;
const H = 160;
const PAD = 28;

export function TrendChart({ points }: { points: TrendPoint[] }) {
  if (points.length < 2) {
    return <p className={`${CARD} ${MUTED}`}>The score trend appears after two finished scans.</p>;
  }
  const x = (i: number) => PAD + (i * (W - 2 * PAD)) / (points.length - 1);
  const y = (score: number) => H - PAD - (score * (H - 2 * PAD)) / 100;
  return (
    <figure className={CARD}>
      <figcaption className="mb-4 text-sm text-taupe">Score over time</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
        aria-label={`Score went from ${points[0].score} to ${points[points.length - 1].score}`}>
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={PAD} x2={W - PAD} y1={y(v)} y2={y(v)} stroke="currentColor" strokeOpacity="0.15" />
            <text x={PAD - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="currentColor">{v}</text>
          </g>
        ))}
        <polyline fill="none" stroke="var(--porcelain)" strokeWidth="2"
          points={points.map((p, i) => `${x(i)},${y(p.score)}`).join(" ")} />
        {points.map((p, i) => (
          <circle key={p.scan_id} cx={x(i)} cy={y(p.score)} r="4" fill="var(--porcelain)">
            <title>{`${p.commit_sha.slice(0, 7)}: score ${p.score}, ${p.counts.critical} critical, ${p.counts.high} high, ${p.counts.medium} medium, ${p.counts.low} low`}</title>
          </circle>
        ))}
      </svg>
    </figure>
  );
}
