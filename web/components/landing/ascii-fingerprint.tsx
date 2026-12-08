"use client";

import { useEffect, useRef } from "react";

// Drawing space matches the reference composition (739 x 494); the print sits in its middle.
const W = 739;
const H = 494;
const CENTER_X = 385;
const CENTER_Y = 245;
const TILT = -0.3; // radians: the fingertip leans to the left
const GLYPHS = "0123456789ABCDEF";
const PUSH_RADIUS = 62;

type Particle = {
  hx: number;
  hy: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  angle: number;
  char: string;
  tone: number;
  seed: number;
};

/** A loop print: nested hairpins around a low core, widening into arches towards the tip. */
function print(): Particle[] {
  const out: Particle[] = [];
  const cos = Math.cos(TILT);
  const sin = Math.sin(TILT);
  const coreY = 105; // below the centre of the fingertip

  const add = (lx: number, ly: number, tangent: number, ring: number, i: number) => {
    // fingertip outline, with a ragged edge
    const edge = (lx / 158) ** 2 + (ly / 238) ** 2;
    if (edge > 1) return;
    // ridge breaks and pores
    if (Math.sin(i * 0.23 + ring * 2.3) + Math.sin(i * 0.09 - ring * 1.7) > 1.6) return;
    const x = CENTER_X + lx * cos - ly * sin;
    const y = CENTER_Y + lx * sin + ly * cos;
    const light = Math.max(0, Math.sin(ring * 0.9 + i * 0.045));
    out.push({
      hx: x,
      hy: y,
      x,
      y,
      vx: 0,
      vy: 0,
      angle: tangent + TILT,
      char: GLYPHS[(ring * ring * 7 + i * i * 3 + i * 5) % 16],
      tone: Math.min(1, (0.55 + 0.6 * light ** 2) * (1.18 - edge * 0.4)),
      seed: (ring * 31 + i * 17) % 100,
    });
  };

  for (let ring = 0; ring < 27; ring++) {
    const half = 7 + ring * 10.5; // half width of the hairpin
    const rise = 12 + ring * 12.2; // height of its dome above the core
    const dome = Math.PI * Math.sqrt((half * half + rise * rise) / 2);
    const steps = Math.max(6, Math.floor(dome / 5.4));
    // the dome
    for (let i = 0; i <= steps; i++) {
      const t = Math.PI + (i / steps) * Math.PI;
      const wobble = 1 + 0.025 * Math.sin(5 * t + ring);
      add(
        half * Math.cos(t) * wobble + 4 * Math.sin(ring * 0.4),
        coreY + rise * Math.sin(t) * wobble,
        Math.atan2(rise * Math.cos(t), -half * Math.sin(t)),
        ring,
        i,
      );
    }
    // the two legs running down and drifting apart
    for (let drop = 5.4, i = steps + 1; drop < 150; drop += 5.4, i++) {
      const spread = half + drop * drop * 0.0016;
      add(-spread + drop * 0.12, coreY + drop, Math.PI / 2, ring, i);
      add(spread + drop * 0.12, coreY + drop, Math.PI / 2, ring, i + 40);
    }
  }
  return out;
}

export function AsciiFingerprint({ className }: { className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const particles = print();
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const mono = getComputedStyle(canvas).fontFamily;
    const pointer = { x: -999, y: -999 };
    let frame = 0;
    let scale = 1;
    let left = 0;
    let top = 0;

    function draw(time: number) {
      if (!reduced) frame = requestAnimationFrame(draw);
      ctx!.setTransform(1, 0, 0, 1, 0, 0);
      ctx!.clearRect(0, 0, canvas!.width, canvas!.height);
      // shade the backdrop behind the print and give it a warm aura, so it reads clearly
      ctx!.globalAlpha = 1;
      ctx!.setTransform(scale * 200, 0, 0, scale * 270, left + CENTER_X * scale, top + CENTER_Y * scale);
      const halo = ctx!.createRadialGradient(0, 0, 0, 0, 0, 1);
      halo.addColorStop(0, "rgba(12,10,9,0.85)");
      halo.addColorStop(0.62, "rgba(30,22,17,0.72)");
      halo.addColorStop(0.8, "rgba(177,142,118,0.14)");
      halo.addColorStop(1, "rgba(177,142,118,0)");
      ctx!.fillStyle = halo;
      ctx!.fillRect(-1, -1, 2, 2);
      ctx!.font = `600 7.9px ${mono}`;
      ctx!.textAlign = "center";
      ctx!.textBaseline = "middle";
      const scan = reduced ? -999 : ((time / 5200) % 1) * (H + 240) - 120;

      for (const p of particles) {
        const dx = p.x - pointer.x;
        const dy = p.y - pointer.y;
        const distance = Math.hypot(dx, dy);
        if (distance < PUSH_RADIUS && distance > 0) {
          const force = (1 - distance / PUSH_RADIUS) ** 2 * 3.4;
          p.vx += (dx / distance) * force + (((p.seed % 7) - 3) / 10) * force;
          p.vy += (dy / distance) * force + (((p.seed % 11) - 5) / 14) * force;
        }
        // spring home, with damping
        p.vx = (p.vx + (p.hx - p.x) * 0.018) * 0.87;
        p.vy = (p.vy + (p.hy - p.y) * 0.018) * 0.87;
        p.x += p.vx;
        p.y += p.vy;

        const away = Math.hypot(p.x - p.hx, p.y - p.hy);
        const sweep = Math.max(0, 1 - Math.abs(p.hy - scan) / 40);
        ctx!.globalAlpha = Math.min(1, p.tone + sweep * 0.45 + away / 60);
        ctx!.fillStyle = p.tone > 0.92 || sweep > 0.5 || away > 14 ? "#fff0e2" : p.tone > 0.68 ? "#e9c9ae" : "#c3a690";

        if (away < 2.5) {
          const cos = Math.cos(p.angle) * scale;
          const sin = Math.sin(p.angle) * scale;
          ctx!.setTransform(cos, sin, -sin, cos, left + p.x * scale, top + p.y * scale);
          ctx!.fillText(p.char, 0, 0);
        } else {
          // broken apart: each character becomes a few specks
          ctx!.setTransform(scale, 0, 0, scale, left, top);
          const spread = Math.min(9, away * 0.3);
          for (let k = 0; k < 3; k++) {
            const a = p.seed + k * 2.1 + time / 400;
            ctx!.fillRect(p.x + Math.cos(a) * spread, p.y + Math.sin(a) * spread, 1.2, 1.2);
          }
        }
      }
    }

    function resize() {
      const dpr = Math.min(devicePixelRatio, 2);
      canvas!.width = Math.round(canvas!.clientWidth * dpr);
      canvas!.height = Math.round(canvas!.clientHeight * dpr);
      // fit the reference frame; on narrow screens crop the empty sides instead of shrinking
      scale = Math.min(canvas!.height / H, canvas!.width / 400);
      left = canvas!.width / 2 - (W / 2) * scale;
      top = (canvas!.height - H * scale) / 2;
      if (reduced) draw(0);
    }

    function move(event: PointerEvent) {
      const rect = canvas!.getBoundingClientRect();
      const ratio = canvas!.width / rect.width;
      pointer.x = ((event.clientX - rect.left) * ratio - left) / scale;
      pointer.y = ((event.clientY - rect.top) * ratio - top) / scale;
    }

    function leave() {
      pointer.x = pointer.y = -999;
    }

    const sizes = new ResizeObserver(resize);
    sizes.observe(canvas);
    // only animate while on screen
    const visibility = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      if (entry.isIntersecting && !reduced) frame = requestAnimationFrame(draw);
    });
    visibility.observe(canvas);
    if (!reduced) {
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", leave);
      window.addEventListener("pointercancel", leave);
    }
    return () => {
      sizes.disconnect();
      visibility.disconnect();
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", leave);
      window.removeEventListener("pointercancel", leave);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label="A fingerprint drawn from hexadecimal characters"
      className={`font-mono ${className ?? ""}`}
    />
  );
}
