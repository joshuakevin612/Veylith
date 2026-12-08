"use client";

import { useEffect, useRef } from "react";

type Vec3 = [number, number, number];

interface Edge {
  from: number;
  to: number;
  startMs: number;
}

interface Geometry {
  vertices: Vec3[];
  edges: Edge[];
  reachMs: number[]; // when each vertex first appears (its first edge arrives)
}

interface Point {
  x: number;
  y: number;
  depth: number; // 0 = far side, 1 = near side
}

interface View {
  cosY: number;
  sinY: number;
  cosX: number;
  sinX: number;
  center: number;
  radius: number;
}

const GROW_RGB = "177, 159, 145"; // #B19F91
const TIP_RGB = "248, 244, 240"; // #F8F4F0
const VERTEX_ALPHA = 0.3;
const TILT = 0.35;
const CAMERA_DISTANCE = 3;
const SPIN_RAD_PER_MS = 0.00025;
const RING_MS = 450;
const RING_RADIUS_FACTOR = 0.3 * 1.061; // sphere silhouette
const RING_LINE_WIDTH = 1.2;
const RING_ALPHA = 0.9;
const RING_REST_ALPHA = 0.35;
const EDGE_DELAY_MS = 550;
const WAVE_MS = 900;
const GROW_MS = 320;

function at<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) {
    throw new Error(`Missing item at index ${index}`);
  }
  return item;
}

function unit(x: number, y: number, z: number): Vec3 {
  const length = Math.hypot(x, y, z);
  return [x / length, y / length, z / length];
}

function distance(a: Vec3, b: Vec3): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

function edgeKey(i: number, j: number): string {
  return i < j ? `${i}-${j}` : `${j}-${i}`;
}

// Icosahedron, every face split into four (frequency 2), vertices on the unit
// sphere: 42 vertices and 120 unique edges. Edges are oriented away from the
// top vertex and given a start time in a breadth-first wave that starts at
// EDGE_DELAY_MS and finishes growing at EDGE_DELAY_MS + WAVE_MS.
function buildGeometry(): Geometry {
  const phi = (1 + Math.sqrt(5)) / 2;
  const raw: Vec3[] = [
    [-1, phi, 0],
    [1, phi, 0],
    [-1, -phi, 0],
    [1, -phi, 0],
    [0, -1, phi],
    [0, 1, phi],
    [0, -1, -phi],
    [0, 1, -phi],
    [phi, 0, -1],
    [phi, 0, 1],
    [-phi, 0, -1],
    [-phi, 0, 1],
  ];
  const base: Vec3[] = raw.map(([x, y, z]) => unit(x, y, z));

  let edgeLength = Number.POSITIVE_INFINITY;
  for (let i = 0; i < base.length; i++) {
    for (let j = i + 1; j < base.length; j++) {
      edgeLength = Math.min(edgeLength, distance(at(base, i), at(base, j)));
    }
  }
  const isEdge = (i: number, j: number): boolean =>
    Math.abs(distance(at(base, i), at(base, j)) - edgeLength) < 1e-6;

  const faces: [number, number, number][] = [];
  for (let i = 0; i < base.length; i++) {
    for (let j = i + 1; j < base.length; j++) {
      for (let k = j + 1; k < base.length; k++) {
        if (isEdge(i, j) && isEdge(j, k) && isEdge(i, k)) {
          faces.push([i, j, k]);
        }
      }
    }
  }

  const vertices: Vec3[] = [...base];
  const midpoints = new Map<string, number>();
  const midpoint = (i: number, j: number): number => {
    const key = edgeKey(i, j);
    const existing = midpoints.get(key);
    if (existing !== undefined) {
      return existing;
    }
    const a = at(vertices, i);
    const b = at(vertices, j);
    vertices.push(unit(a[0] + b[0], a[1] + b[1], a[2] + b[2]));
    const index = vertices.length - 1;
    midpoints.set(key, index);
    return index;
  };

  const edgeMap = new Map<string, [number, number]>();
  const addEdge = (i: number, j: number): void => {
    const key = edgeKey(i, j);
    if (!edgeMap.has(key)) {
      edgeMap.set(key, i < j ? [i, j] : [j, i]);
    }
  };
  for (const [a, b, c] of faces) {
    const ab = midpoint(a, b);
    const bc = midpoint(b, c);
    const ca = midpoint(c, a);
    const triangles: [number, number, number][] = [
      [a, ab, ca],
      [b, bc, ab],
      [c, ca, bc],
      [ab, bc, ca],
    ];
    for (const [p, q, r] of triangles) {
      addEdge(p, q);
      addEdge(q, r);
      addEdge(r, p);
    }
  }
  const pairs: [number, number][] = Array.from(edgeMap.values());

  const adjacency: number[][] = vertices.map(() => []);
  for (const [i, j] of pairs) {
    at(adjacency, i).push(j);
    at(adjacency, j).push(i);
  }

  let top = 0;
  for (let i = 1; i < vertices.length; i++) {
    if (at(vertices, i)[1] > at(vertices, top)[1]) {
      top = i;
    }
  }

  const depth: number[] = vertices.map(() => -1);
  depth[top] = 0;
  const queue: number[] = [top];
  for (let head = 0; head < queue.length; head++) {
    const current = at(queue, head);
    const currentDepth = at(depth, current);
    for (const next of at(adjacency, current)) {
      if (at(depth, next) === -1) {
        depth[next] = currentDepth + 1;
        queue.push(next);
      }
    }
  }

  const oriented = pairs.map(([i, j]) => {
    const from = at(depth, i) <= at(depth, j) ? i : j;
    const to = from === i ? j : i;
    return { from, to, startDepth: Math.min(at(depth, i), at(depth, j)) };
  });
  const maxStartDepth = oriented.reduce((m, e) => Math.max(m, e.startDepth), 0);
  const stepMs = (WAVE_MS - GROW_MS) / Math.max(maxStartDepth, 1);

  const edges: Edge[] = oriented.map((e) => ({
    from: e.from,
    to: e.to,
    startMs: EDGE_DELAY_MS + e.startDepth * stepMs,
  }));

  // A vertex appears when the first edge reaches it: at its own start if it is
  // the origin of that edge, or when the tip arrives if it is the far end.
  const reachMs: number[] = vertices.map(() => Number.POSITIVE_INFINITY);
  for (const edge of edges) {
    reachMs[edge.from] = Math.min(at(reachMs, edge.from), edge.startMs);
    reachMs[edge.to] = Math.min(at(reachMs, edge.to), edge.startMs + GROW_MS);
  }

  return { vertices, edges, reachMs };
}

const GEOMETRY = buildGeometry();

function project(v: Vec3, view: View): Point {
  const x1 = v[0] * view.cosY + v[2] * view.sinY;
  const z1 = -v[0] * view.sinY + v[2] * view.cosY;
  const y2 = v[1] * view.cosX - z1 * view.sinX;
  const z2 = v[1] * view.sinX + z1 * view.cosX;
  const perspective = CAMERA_DISTANCE / (CAMERA_DISTANCE - z2);
  return {
    x: view.center + x1 * perspective * view.radius,
    y: view.center - y2 * perspective * view.radius,
    depth: (z2 + 1) / 2,
  };
}

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

function lerp(from: number, to: number, t: number): number {
  return from + (to - from) * t;
}

function easeOutCubic(p: number): number {
  return 1 - (1 - p) ** 3;
}

function drawFrame(
  ctx: CanvasRenderingContext2D,
  geometry: Geometry,
  size: number,
  spin: number,
  elapsedMs: number,
): void {
  const view: View = {
    cosY: Math.cos(spin),
    sinY: Math.sin(spin),
    cosX: Math.cos(TILT),
    sinX: Math.sin(TILT),
    center: size / 2,
    radius: size * 0.3,
  };
  const points = geometry.vertices.map((v) => project(v, view));

  ctx.clearRect(0, 0, size, size);

  // Outer ring: sweeps the sphere's silhouette, then fades as the edges form.
  const sweep = easeOutCubic(clamp01(elapsedMs / RING_MS));
  const ringAlpha = lerp(
    RING_ALPHA,
    RING_REST_ALPHA,
    clamp01((elapsedMs - EDGE_DELAY_MS) / WAVE_MS),
  );
  const ringRadius = size * RING_RADIUS_FACTOR;
  const ringStart = -Math.PI / 2;
  const ringEnd = ringStart + Math.PI * 2 * sweep;
  ctx.strokeStyle = `rgba(${GROW_RGB}, ${ringAlpha})`;
  ctx.lineWidth = RING_LINE_WIDTH;
  ctx.beginPath();
  ctx.arc(size / 2, size / 2, ringRadius, ringStart, ringEnd);
  ctx.stroke();

  if (sweep < 1) {
    const tipX = size / 2 + ringRadius * Math.cos(ringEnd);
    const tipY = size / 2 + ringRadius * Math.sin(ringEnd);
    ctx.fillStyle = `rgb(${TIP_RGB})`;
    ctx.beginPath();
    ctx.arc(tipX, tipY, 1.8, 0, Math.PI * 2);
    ctx.fill();
  }

  // Growing edges, drawn from the origin vertex towards the far vertex.
  for (const edge of geometry.edges) {
    const progress = clamp01((elapsedMs - edge.startMs) / GROW_MS);
    if (progress <= 0) {
      continue;
    }
    const origin = at(points, edge.from);
    const a = at(geometry.vertices, edge.from);
    const b = at(geometry.vertices, edge.to);
    const eased = easeOutCubic(progress);
    const tip3: Vec3 = [
      a[0] + (b[0] - a[0]) * eased,
      a[1] + (b[1] - a[1]) * eased,
      a[2] + (b[2] - a[2]) * eased,
    ];
    const tip = project(tip3, view);

    ctx.strokeStyle = `rgba(${GROW_RGB}, ${0.2 + 0.8 * tip.depth})`;
    ctx.lineWidth = 0.5 + 0.5 * tip.depth;
    ctx.beginPath();
    ctx.moveTo(origin.x, origin.y);
    ctx.lineTo(tip.x, tip.y);
    ctx.stroke();

    if (progress < 1) {
      ctx.fillStyle = `rgb(${TIP_RGB})`;
      ctx.beginPath();
      ctx.arc(tip.x, tip.y, 1.8, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Vertex dots: only once an edge has reached them.
  ctx.fillStyle = `rgba(${GROW_RGB}, ${VERTEX_ALPHA})`;
  for (let i = 0; i < points.length; i++) {
    if (elapsedMs < at(geometry.reachMs, i)) {
      continue;
    }
    const p = at(points, i);
    ctx.beginPath();
    ctx.arc(p.x, p.y, 1.2, 0, Math.PI * 2);
    ctx.fill();
  }
}

export function WireSphere({ size = 220 }: { size?: number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d") ?? null;
    let frameId = 0;

    if (canvas && ctx) {
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(size * dpr);
      canvas.height = Math.round(size * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (reduced) {
        drawFrame(ctx, GEOMETRY, size, 0, Number.POSITIVE_INFINITY);
      } else {
        const start = performance.now();
        const tick = (now: number): void => {
          const elapsed = now - start;
          drawFrame(ctx, GEOMETRY, size, elapsed * SPIN_RAD_PER_MS, elapsed);
          frameId = requestAnimationFrame(tick);
        };
        frameId = requestAnimationFrame(tick);
      }
    }

    return () => {
      cancelAnimationFrame(frameId);
    };
  }, [size]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      style={{ width: size, height: size, display: "block" }}
    />
  );
}
