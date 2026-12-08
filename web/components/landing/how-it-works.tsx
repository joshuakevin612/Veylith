"use client";

import { useEffect, useRef, useState } from "react";

const STEPS = [
  { title: "Sign in with GitHub", detail: "No new password and nothing to install on your computer." },
  { title: "Pick your repositories", detail: "Choose which projects Veylith should watch. It scans each one right away." },
  { title: "Push code as usual", detail: "Every push is checked in the background. Your workflow stays the same." },
  { title: "Fix what it finds", detail: "Your dashboard shows each problem, where it is and how to fix it." },
];

/** A circuit trace that charges up as you scroll, lighting each step it reaches. */
export function HowItWorks() {
  const listRef = useRef<HTMLOListElement>(null);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    function update() {
      const rect = listRef.current!.getBoundingClientRect();
      // 0 when the list enters the lower part of the screen, 1 when its end passes the middle
      const p = (innerHeight * 0.8 - rect.top) / (rect.height + innerHeight * 0.15);
      setProgress(Math.min(1, Math.max(0, p)));
    }
    update();
    addEventListener("scroll", update, { passive: true });
    addEventListener("resize", update);
    return () => {
      removeEventListener("scroll", update);
      removeEventListener("resize", update);
    };
  }, []);

  return (
    <ol ref={listRef} className="relative">
      <span aria-hidden className="absolute bottom-3 left-[7px] top-3 w-px bg-taupe/20" />
      <span
        aria-hidden
        className="absolute bottom-3 left-[7px] top-3 w-px origin-top bg-porcelain shadow-[0_0_14px_2px_rgba(177,159,145,0.8)]"
        style={{ transform: `scaleY(${progress})` }}
      />
      {STEPS.map((step, i) => {
        const on = progress > i / STEPS.length + 0.02;
        return (
          <li key={step.title} className="relative pb-16 pl-12 last:pb-0 md:pl-20">
            <span
              aria-hidden
              className={`absolute left-0 top-2 size-[15px] rounded-full border-2 transition-all duration-500 ${
                on ? "border-porcelain bg-taupe shadow-[0_0_20px_4px_rgba(177,159,145,0.55)]" : "border-taupe/40 bg-onyx"
              }`}
            />
            <div className={`transition-opacity duration-500 ${on ? "opacity-100" : "opacity-60"}`}>
              <h3 className="text-2xl font-normal tracking-tight">{step.title}</h3>
              <p className="mt-3 max-w-sm leading-7 text-sand">{step.detail}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
