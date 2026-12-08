"use client";

import { useEffect, useRef } from "react";

import { HEIGHT, LETTERS, OFFSETS, WIDTH, type Point } from "./letters";

const HEX = "0123456789ABCDEF";
const PAD_X = 20;
const PAD_Y = 20;
const VIEW_W = WIDTH + PAD_X * 2;
const VIEW_H = HEIGHT + PAD_Y * 2;
const REVEAL_START = 500; // ms of pure cipher before the first letter resolves
const REVEAL_STEP = 190;
const REVEAL_MS = 900;

const randomHex = () => HEX[Math.floor(Math.random() * 16)];
const ease = (p: number) => (p < 0.5 ? 4 * p * p * p : 1 - (-2 * p + 2) ** 3 / 2);

const length = (trace: Point[]) =>
  trace.slice(1).reduce((sum, [x, y], i) => sum + Math.hypot(x - trace[i][0], y - trace[i][1]), 0);

/** Evenly spaced positions along a trace: where the cipher characters sit. */
function sample(trace: Point[], spacing: number): Point[] {
  const out: Point[] = [trace[0]];
  let carry = 0;
  for (let i = 1; i < trace.length; i++) {
    const [ax, ay] = trace[i - 1];
    const [bx, by] = trace[i];
    const segment = Math.hypot(bx - ax, by - ay);
    let d = spacing - carry;
    for (; d <= segment; d += spacing) out.push([ax + ((bx - ax) * d) / segment, ay + ((by - ay) * d) / segment]);
    carry = segment - (d - spacing);
  }
  return out;
}

/** Strokes the first `amount` (0..1) of a trace and returns where the tip ended up. */
function strokePart(ctx: CanvasRenderingContext2D, trace: Point[], amount: number): Point {
  let left = length(trace) * amount;
  let tip = trace[0];
  ctx.beginPath();
  ctx.moveTo(tip[0], tip[1]);
  for (let i = 1; i < trace.length && left > 0; i++) {
    const [ax, ay] = trace[i - 1];
    const [bx, by] = trace[i];
    const segment = Math.hypot(bx - ax, by - ay);
    const p = Math.min(1, left / segment);
    tip = [ax + (bx - ax) * p, ay + (by - ay) * p];
    ctx.lineTo(tip[0], tip[1]);
    left -= segment;
  }
  ctx.stroke();
  return tip;
}

export function DecipherTitle() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const cells = LETTERS.map((letter) =>
      letter.traces.flatMap((trace) => sample(trace, 10)).map(([x, y]) => ({ x, y, char: randomHex() })),
    );
    // 0 = cipher, 1 = resolved
    const solved = LETTERS.map((): number => (reduced ? 1 : 0));
    const mono = getComputedStyle(canvas).fontFamily;
    let hovered: number | null = null;
    let frame = 0;
    let start = 0;
    let previous = 0;
    let shuffled = 0;

    function draw(now: number) {
      frame = 0;
      start ||= now;
      const delta = Math.min(100, previous ? now - previous : 16);
      previous = now;
      // characters change at a measured pace, not every frame
      const shuffle = now - shuffled > 90;
      if (shuffle) shuffled = now;

      const scale = canvas!.width / VIEW_W;
      ctx!.setTransform(1, 0, 0, 1, 0, 0);
      ctx!.clearRect(0, 0, canvas!.width, canvas!.height);
      ctx!.setTransform(scale, 0, 0, scale, PAD_X * scale, PAD_Y * scale);
      ctx!.font = `10px ${mono}`;
      ctx!.textAlign = "center";
      ctx!.textBaseline = "middle";
      ctx!.lineJoin = "round";
      ctx!.lineCap = "round";

      const metal = ctx!.createLinearGradient(0, 0, 0, HEIGHT);
      metal.addColorStop(0, "#f8f4f0");
      metal.addColorStop(0.55, "#d9c8ba");
      metal.addColorStop(1, "#a08b7c");

      let busy = false;
      LETTERS.forEach((letter, i) => {
        const due = now - start >= REVEAL_START + i * REVEAL_STEP;
        const goal = hovered === i ? 0 : due || reduced ? 1 : 0;
        // dissolves quickly, retraces slowly
        const step = delta / (goal ? REVEAL_MS : 280);
        solved[i] = goal ? Math.min(1, solved[i] + step) : Math.max(0, solved[i] - step);
        if (solved[i] < 1) busy = true;
        const p = ease(solved[i]);

        ctx!.save();
        ctx!.translate(OFFSETS[i], 0);

        if (p < 1) {
          ctx!.shadowBlur = 0;
          for (const cell of cells[i]) {
            if (shuffle && Math.random() < 0.28) cell.char = randomHex();
            // characters are consumed from the top as the traces arrive
            const gone = Math.max(0, Math.min(1, (p * 1.35 - cell.y / HEIGHT) * 4));
            ctx!.globalAlpha = (1 - gone) * 0.85;
            ctx!.fillStyle = "#b19f91";
            ctx!.fillText(cell.char, cell.x, cell.y);
          }
        }

        ctx!.globalAlpha = 1;
        if (p > 0) {
          ctx!.strokeStyle = metal;
          ctx!.shadowColor = "rgba(177,159,145,0.65)";
          ctx!.shadowBlur = 14 * scale;
          for (const trace of letter.traces) {
            ctx!.lineWidth = 3.6;
            const tip = strokePart(ctx!, trace, p);
            ctx!.lineWidth = 2.4;
            ctx!.fillStyle = "#1c1c1c";
            for (const [x, y] of [trace[0], tip]) {
              ctx!.beginPath();
              ctx!.arc(x, y, 3.8, 0, Math.PI * 2);
              ctx!.fill();
              ctx!.stroke();
            }
          }
        }
        ctx!.restore();
      });

      if (busy || hovered !== null) schedule();
      else previous = 0;
    }

    function schedule() {
      frame ||= requestAnimationFrame(draw);
    }

    function resize() {
      const dpr = Math.min(devicePixelRatio, 2);
      canvas!.width = Math.round(canvas!.clientWidth * dpr);
      canvas!.height = Math.round(canvas!.clientHeight * dpr);
      schedule();
    }

    function over(event: PointerEvent) {
      if (reduced) return;
      const rect = canvas!.getBoundingClientRect();
      const x = ((event.clientX - rect.left) / rect.width) * VIEW_W - PAD_X;
      const index = OFFSETS.findIndex((offset, i) => x >= offset - 11 && x < offset + LETTERS[i].width + 11);
      hovered = index < 0 ? null : index;
      schedule();
    }

    function leave() {
      hovered = null;
      schedule();
    }

    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    canvas.addEventListener("pointermove", over);
    canvas.addEventListener("pointerdown", over);
    canvas.addEventListener("pointerleave", leave);
    canvas.addEventListener("pointercancel", leave);
    return () => {
      observer.disconnect();
      canvas.removeEventListener("pointermove", over);
      canvas.removeEventListener("pointerdown", over);
      canvas.removeEventListener("pointerleave", leave);
      canvas.removeEventListener("pointercancel", leave);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <h1 className="w-full max-w-3xl">
      <span className="sr-only">Veylith</span>
      <canvas
        ref={canvasRef}
        aria-hidden
        className="block w-full cursor-crosshair font-mono"
        style={{ aspectRatio: `${VIEW_W} / ${VIEW_H}` }}
      />
    </h1>
  );
}
