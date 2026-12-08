// A letter V drawn as circuit-board traces. Every path ends in a solder pad.
const TRACES = [
  // the three long traces that form the V
  "M52 102 H42 L30 90 V74 L42 62 L50 40 L62 30 H84 L96 44 V222 L164 290 H180 L238 232 V180 L260 162 V148",
  "M90 62 L112 84 V216 L170 274 L222 222 V150 L242 130 V112 L228 100 H220",
  "M114 58 L128 74 V210 L170 252 L208 214 V126 L194 112 V72 L212 54 V40 L200 28 H178",
  // branches
  "M128 98 H150",
  "M112 84 H150",
  "M194 130 L180 116 V100",
  "M238 190 H254 L264 200",
  "M96 164 H84 L76 156",
  "M96 184 H72",
  "M96 204 H84 L76 212",
  "M128 164 H138 L146 156",
  "M128 184 H150",
  "M128 204 H138 L146 212",
  "M146 266 L120 292 H98 L86 304 H70 L62 296",
  "M128 248 L112 264 H82 L70 276 V282",
  "M164 290 L150 304 H128",
];

const PADS = TRACES.flatMap((d, index) => {
  const points: [number, number][] = [];
  let x = 0;
  let y = 0;
  for (const [, command, args] of d.matchAll(/([MLHV])([^MLHV]+)/g)) {
    const [a, b] = args.trim().split(/\s+/).map(Number);
    if (command === "H") x = a;
    else if (command === "V") y = a;
    else [x, y] = [a, b];
    points.push([x, y]);
  }
  // long traces get a pad at both ends, branches only at the tip
  return index < 3 ? [points[0], points[points.length - 1]] : [points[points.length - 1]];
});

export function Logo({ className, weight = 5 }: { className?: string; weight?: number }) {
  return (
    <svg viewBox="20 18 256 296" className={className} fill="none" stroke="var(--taupe)" strokeWidth={weight} aria-hidden>
      {TRACES.map((d) => (
        <path key={d} d={d} strokeLinejoin="round" />
      ))}
      {PADS.map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="5.5" fill="var(--onyx)" strokeWidth="3.5" />
      ))}
    </svg>
  );
}
