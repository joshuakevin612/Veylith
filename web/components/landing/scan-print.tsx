"use client";

import { useEffect, useRef, useState } from "react";

import { AsciiFingerprint } from "./ascii-fingerprint";

// Positions follow the 739 x 494 reference frame.
const CALLOUTS = [
  {
    title: "Leaked secrets",
    detail:
      "A password or API key left in your code lets anyone who sees it walk in. Veylith finds it, and hides the value before saving anything.",
    place: "lg:left-0 lg:top-[3%]",
    line: "M208 78 H252 L300 126",
    pad: [300, 126],
  },
  {
    title: "Risky libraries",
    detail:
      "Most projects run on other people's code. Each package version is checked against a public list of known holes, and you get the version to upgrade to.",
    place: "lg:left-0 lg:top-[60%]",
    line: "M208 346 H250 L286 310",
    pad: [286, 310],
  },
  {
    title: "Unsafe code",
    detail:
      "Habits attackers exploit, in Python, JavaScript and TypeScript, shown with the file and line. Your code is only read, never run.",
    place: "lg:right-0 lg:top-[10%]",
    line: "M531 112 H506 L464 154",
    pad: [464, 154],
  },
  {
    title: "A score you can read",
    detail:
      "Each repository gets a score out of 100. The more serious a problem, the more points it costs, so you know what to fix first.",
    place: "lg:right-0 lg:top-[64%]",
    line: "M531 364 H500 L462 326",
    pad: [462, 326],
  },
] as const;

export function ScanPrint() {
  const ref = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) setSeen(true);
      },
      { threshold: 0.35 },
    );
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);

  return (
    // wide screens reproduce the reference composition; narrow ones stack the cards
    <div ref={ref} className="grid gap-4 sm:grid-cols-2 lg:relative lg:block lg:aspect-[739/494]">
      <AsciiFingerprint className="h-[34rem] w-full sm:col-span-2 lg:absolute lg:inset-0 lg:h-full" />

      <svg
        viewBox="0 0 739 494"
        aria-hidden
        fill="none"
        className="pointer-events-none absolute inset-0 hidden h-full w-full lg:block"
      >
        {CALLOUTS.map((callout, i) => (
          <g key={callout.title} stroke={active === i ? "var(--porcelain)" : "var(--taupe)"}>
            <path
              d={callout.line}
              pathLength={1}
              strokeDasharray={1}
              strokeDashoffset={seen ? 0 : 1}
              style={{ transition: `stroke-dashoffset 900ms cubic-bezier(.65,0,.35,1) ${i * 220}ms` }}
            />
            <circle
              cx={callout.pad[0]}
              cy={callout.pad[1]}
              r={active === i ? 7 : 4}
              fill="var(--onyx)"
              opacity={seen ? 1 : 0}
              style={{ transition: `r 250ms, opacity 300ms ${i * 220 + 800}ms` }}
            />
          </g>
        ))}
      </svg>

      {CALLOUTS.map((callout, i) => (
        <div
          key={callout.title}
          onPointerEnter={() => setActive(i)}
          onPointerLeave={() => setActive(null)}
          className={`glass p-6 lg:absolute lg:w-[28%] ${callout.place}`}
        >
          <h3 className="text-lg font-medium tracking-tight">{callout.title}</h3>
          <p className="mt-2 text-sm leading-6 text-sand">{callout.detail}</p>
        </div>
      ))}
    </div>
  );
}
