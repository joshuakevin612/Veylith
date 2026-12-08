"use client";

import { useEffect, useState } from "react";

const EVENT = "veylith:toast";
const TARGETS = "button, a[href], summary, select, input[type=checkbox]";

/** Confirms that an action worked. */
export function toast(message: string) {
  window.dispatchEvent(new CustomEvent<string>(EVENT, { detail: message }));
}

/** A ring and a few sparks where something clickable was pressed. */
function burst(x: number, y: number) {
  const add = (css: string, frames: Keyframe[], duration: number) => {
    const node = document.createElement("span");
    node.setAttribute("aria-hidden", "true");
    node.style.cssText = `position:fixed;left:${x}px;top:${y}px;z-index:60;pointer-events:none;border-radius:99px;${css}`;
    document.body.append(node);
    node.animate(frames, { duration, easing: "cubic-bezier(.16,1,.3,1)", fill: "forwards" }).onfinish = () => node.remove();
  };
  add(
    "width:14px;height:14px;margin:-7px;border:2px solid #f2dccb;box-shadow:0 0 18px #b19f91",
    [{ transform: "scale(.4)", opacity: 1 }, { transform: "scale(4.2)", opacity: 0 }],
    520,
  );
  for (let i = 0; i < 9; i++) {
    const angle = (i / 9) * Math.PI * 2 + Math.random() * 0.5;
    const reach = 24 + Math.random() * 26;
    add(
      "width:5px;height:5px;margin:-2.5px;background:#f2dccb;box-shadow:0 0 8px #d8b9a2",
      [
        { transform: "translate(0,0) scale(1)", opacity: 1 },
        { transform: `translate(${Math.cos(angle) * reach}px,${Math.sin(angle) * reach}px) scale(0)`, opacity: 0.4 },
      ],
      420 + Math.random() * 220,
    );
  }
}

export function Feedback() {
  const [note, setNote] = useState<{ id: number; message: string }>();

  useEffect(() => {
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let timer: ReturnType<typeof setTimeout>;
    function press(event: PointerEvent) {
      const target = (event.target as Element).closest(TARGETS);
      if (reduced || event.button !== 0 || !target || target.matches(":disabled")) return;
      burst(event.clientX, event.clientY);
    }
    function show(event: Event) {
      clearTimeout(timer);
      setNote({ id: Date.now(), message: (event as CustomEvent<string>).detail });
      timer = setTimeout(() => setNote(undefined), 2800);
    }
    document.addEventListener("pointerdown", press);
    window.addEventListener(EVENT, show);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("pointerdown", press);
      window.removeEventListener(EVENT, show);
    };
  }, []);

  return (
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-8 z-50 flex justify-center px-4">
      {note && (
        <p key={note.id} className="toast flex items-center gap-3 rounded-full bg-porcelain py-2.5 pl-3 pr-5 text-sm font-medium text-onyx shadow-[0_14px_40px_-8px_rgba(177,159,145,0.65)]">
          <svg viewBox="0 0 24 24" className="size-6 rounded-full bg-onyx p-1" fill="none" stroke="#f2dccb" strokeWidth="3" aria-hidden>
            <path className="tick" d="M5 12.5l4.5 4.5L19 7.5" pathLength={1} />
          </svg>
          {note.message}
        </p>
      )}
    </div>
  );
}
