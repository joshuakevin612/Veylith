import { HEIGHT, LETTERS, OFFSETS, WIDTH } from "./letters";

/** The small, static form of the circuit lettering. Size it with a height class. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <svg
      viewBox={`-8 -8 ${WIDTH + 16} ${HEIGHT + 16}`}
      className={className}
      role="img"
      aria-label="Veylith"
      fill="none"
      stroke="var(--taupe)"
      strokeWidth="5"
      strokeLinejoin="round"
    >
      {LETTERS.map((letter, i) => (
        <g key={i} transform={`translate(${OFFSETS[i]} 0)`}>
          {letter.traces.map((trace, j) => (
            <path key={j} d={`M${trace.join(" L")}`} />
          ))}
          {letter.traces.map((trace, j) => {
            const [x, y] = trace[trace.length - 1];
            return <circle key={j} cx={x} cy={y} r="5" fill="var(--onyx)" strokeWidth="3.5" />;
          })}
        </g>
      ))}
    </svg>
  );
}
