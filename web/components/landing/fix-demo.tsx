"use client";

import { useEffect, useRef, useState } from "react";

/** Counts from the current number to the target. */
function useCount(target: number) {
  const [value, setValue] = useState(target);
  const current = useRef(target);

  useEffect(() => {
    const from = current.current;
    let frame = 0;
    let start = 0;
    function step(time: number) {
      start ||= time;
      const p = Math.min(1, (time - start) / 800);
      current.current = Math.round(from + (target - from) * (1 - (1 - p) ** 3));
      setValue(current.current);
      if (p < 1) frame = requestAnimationFrame(step);
    }
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return value;
}

export function FixDemo() {
  const [fixed, setFixed] = useState(false);
  // same formula as the product: 100 minus 10 for each high and 4 for each medium
  const score = useCount(fixed ? 92 : 82);

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="glass flex flex-col p-7 sm:p-9">
        <p className="font-mono text-xs text-taupe">Example: src/auth/config.ts, line 24</p>
        <pre className="mt-5 overflow-x-auto rounded-lg bg-black/40 p-5 font-mono text-[13px] leading-7">
          <code>
            {fixed ? (
              <span className="text-porcelain">const apiKey = process.env.PAYMENT_API_KEY;</span>
            ) : (
              <span className="bg-taupe/25 text-sand">const apiKey = &quot;sk_live_••••••••&quot;;</span>
            )}
          </code>
        </pre>
        <p aria-live="polite" className="mt-5 max-w-md grow leading-7 text-sand">
          {fixed
            ? "Fixed. After your next push, Veylith marks this problem as fixed and the score goes up."
            : "A live payment key is written straight into the code. Anyone who can read the repository can use it."}
        </p>
        <button
          type="button"
          onClick={() => setFixed(!fixed)}
          className="mt-7 self-start rounded-full bg-porcelain px-6 py-3 text-sm font-medium text-onyx transition-transform hover:scale-[1.03] active:scale-95"
        >
          {fixed ? "Put the key back" : "Fix this problem"}
        </button>
      </div>

      <div className="glass flex flex-col items-center justify-center gap-5 p-9 text-center">
        <svg viewBox="0 0 120 120" className="size-48" role="img" aria-label={`Score ${score} out of 100`}>
          <circle cx="60" cy="60" r="52" fill="none" stroke="rgba(177,159,145,0.18)" strokeWidth="5" />
          <circle
            cx="60"
            cy="60"
            r="52"
            fill="none"
            stroke="var(--porcelain)"
            strokeWidth="5"
            strokeLinecap="round"
            pathLength={100}
            strokeDasharray={`${score} 100`}
            transform="rotate(-90 60 60)"
          />
          <text x="60" y="68" textAnchor="middle" fontSize="32" fontWeight="300" fill="var(--porcelain)">
            {score}
          </text>
        </svg>
        <p className="text-sm text-sand">
          {fixed ? "Grade A. Two medium problems left." : "Grade B. One high and two medium problems."}
        </p>
      </div>
    </div>
  );
}
