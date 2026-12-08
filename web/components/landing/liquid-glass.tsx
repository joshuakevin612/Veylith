"use client";

import { useEffect, useRef } from "react";

// The site backdrop, drawn in WebGL: warm light, circuit traces that glow near the pointer,
// and a refracting glass lens behind every element with the `glass` class.

const MAX_PANES = 12;

const VERTEX = `attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }`;

const FRAGMENT = `
precision mediump float;
uniform vec2 size;
uniform float dpr, time;
uniform vec2 mouse;
uniform sampler2D dim, lit;
uniform vec4 panes[${MAX_PANES}]; // centre.xy, half size.xy in CSS pixels
uniform int count;

vec3 glow(vec3 col, vec2 p, vec2 at, float radius, vec3 tint, float strength) {
  float d = length((p - at) / radius);
  return mix(col, tint, strength * exp(-d * d * 2.2));
}

// 'traces' sets how strongly the circuit shows: faint behind page text, bright through glass
vec3 scene(vec2 p, float traces) {
  vec2 uv = p / size;
  float big = max(size.x, size.y);
  vec3 col = vec3(0.052, 0.050, 0.049);
  col = glow(col, p, size * vec2(0.5 + 0.12 * sin(time * 0.11), -0.05), big * 0.55, vec3(0.69, 0.62, 0.57), 0.08);
  col = glow(col, p, size * vec2(0.96, 0.55 + 0.14 * cos(time * 0.09)), big * 0.42, vec3(0.40, 0.38, 0.39), 0.14);
  col = glow(col, p, size * vec2(0.06 + 0.08 * cos(time * 0.07), 0.95), big * 0.45, vec3(0.50, 0.37, 0.29), 0.12);
  vec4 base = texture2D(dim, uv);
  col += (base.rgb - col * base.a) * traces;
  float near = smoothstep(340.0, 0.0, length(p - mouse));
  vec4 hot = texture2D(lit, uv) * near * min(1.0, 0.3 + traces * 0.5);
  col = col * (1.0 - hot.a) + hot.rgb;
  col += vec3(0.69, 0.55, 0.45) * 0.07 * near * near; // warm pool of light under the pointer
  col *= 1.0 - 0.45 * smoothstep(0.45, 0.95, length(uv - 0.5));
  return col;
}

float box(vec2 p, vec2 half_, float r) {
  vec2 q = abs(p) - half_ + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// light passing through the pane: where on the backdrop does this ray land?
vec2 through(vec3 normal, float depth, float ior) {
  vec3 ray = refract(vec3(0.0, 0.0, -1.0), normal, 1.0 / ior);
  return ray.xy / -ray.z * depth;
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, size.y * dpr - gl_FragCoord.y) / dpr;
  vec3 col = scene(p, 0.55);
  for (int i = 0; i < ${MAX_PANES}; i++) {
    if (i >= count) break;
    vec2 local = p - panes[i].xy;
    vec2 half_ = panes[i].zw;
    float r = min(28.0, min(half_.x, half_.y));
    float d = box(local, half_, r);
    if (d > 0.0) {
      float below = box(local - vec2(0.0, 14.0), half_, r);
      col *= 1.0 - 0.42 * exp(-max(below, 0.0) / 22.0); // soft shadow below the pane
      continue;
    }
    vec2 n = normalize(vec2(
      box(local + vec2(1.0, 0.0), half_, r) - box(local - vec2(1.0, 0.0), half_, r),
      box(local + vec2(0.0, 1.0), half_, r) - box(local - vec2(0.0, 1.0), half_, r)) + 1e-5);

    // a flat slab with a rounded (squircle) bevel
    float bevel = min(38.0, min(half_.x, half_.y) * 0.5);
    float x = clamp(-d / bevel, 0.02, 1.0);
    float u = 1.0 - x;
    float height = pow(1.0 - u * u * u * u, 0.25);
    float slope = min(3.5, u * u * u / pow(height, 3.0));
    vec3 normal = normalize(vec3(n * slope, 1.0));
    float depth = 30.0 + 46.0 * height;

    // Snell's law, with glass bending blue a little more than red
    vec2 red = p + through(normal, depth, 1.48);
    vec2 green = p + through(normal, depth, 1.52);
    vec2 blue = p + through(normal, depth, 1.56);
    float seen = 1.5;
    vec3 glass = vec3(scene(red, seen).r, scene(green, seen).g, scene(blue, seen).b) * 0.5;
    glass += 0.125 * (scene(green + vec2(1.8, 1.2), seen) + scene(green - vec2(1.8, 1.2), seen)
                    + scene(green + vec2(-1.2, 1.8), seen) + scene(green - vec2(-1.2, 1.8), seen));
    // calmer where the text sits, faint warm body colour
    glass *= mix(1.0, 0.82, smoothstep(0.4, 1.0, x));
    glass = glass * vec3(1.03, 1.0, 0.96) + vec3(0.026, 0.022, 0.019);

    // reflection of a soft warm room, strongest at grazing angles (Fresnel)
    vec3 light = normalize(vec3(-0.5, -0.75, 0.45));
    float fresnel = 0.04 + 0.96 * pow(1.0 - normal.z, 3.0);
    float sky = dot(n, light.xy);
    vec3 room = mix(vec3(0.10, 0.085, 0.075), vec3(0.95, 0.85, 0.76), pow(abs(sky), 2.0) * (sky > 0.0 ? 1.0 : 0.55));
    glass = mix(glass, room, fresnel * 0.75);
    glass += pow(max(dot(normal, normalize(light + vec3(0.0, 0.0, 1.0))), 0.0), 70.0) * 0.35 * vec3(1.0, 0.93, 0.86);
    vec3 lamp = normalize(vec3(mouse - p, 220.0));
    glass += pow(max(dot(normal, normalize(lamp + vec3(0.0, 0.0, 1.0))), 0.0), 40.0)
           * slope * 0.12 * smoothstep(500.0, 0.0, length(mouse - p)) * vec3(1.0, 0.9, 0.82);
    // the polished edge itself
    glass += smoothstep(-1.4, -0.4, d) * (0.07 + 0.4 * pow(abs(sky), 3.0)) * vec3(1.0, 0.92, 0.85);
    col = mix(glass, col, smoothstep(-0.8, 0.0, d));
  }
  col += (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) * 0.018;
  gl_FragColor = vec4(col, 1.0);
}
`;

function seeded(seed: number) {
  return () => (seed = (seed * 16807) % 2147483647) / 2147483647;
}

/** Traces rising from the bottom edge, bending at 45 degrees and ending in pads. */
function drawTraces(ctx: CanvasRenderingContext2D, width: number, height: number) {
  const random = seeded(48494);
  const pad = (x: number, y: number) => {
    const r = 2.5 + random() * 3;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    if (random() > 0.72) ctx.fill();
    else ctx.stroke();
  };
  const trace = (x: number, y: number, top: number, depth: number) => {
    ctx.beginPath();
    ctx.moveTo(x, y);
    const forks: [number, number][] = [];
    while (y > top) {
      y -= 24 + random() * 70;
      ctx.lineTo(x, y);
      if (random() > 0.45) {
        const jog = (random() > 0.5 ? 1 : -1) * (10 + random() * 30);
        x += jog;
        y -= Math.abs(jog);
        ctx.lineTo(x, y);
      }
      if (random() > 0.6) forks.push([x, y]);
    }
    ctx.stroke();
    pad(x, y - 4);
    if (depth > 0) {
      for (const [fx, fy] of forks) {
        const dx = (random() > 0.5 ? 1 : -1) * (16 + random() * 34);
        const by = fy - Math.abs(dx);
        ctx.beginPath();
        ctx.moveTo(fx, fy);
        ctx.lineTo(fx + dx, by);
        ctx.stroke();
        trace(fx + dx, by, by - 30 - random() * 90, depth - 1);
      }
    }
  };
  for (let x = 14; x < width; x += 30 + random() * 34) {
    // taller towards the sides so the middle stays calm
    const edge = Math.abs(x / width - 0.5) * 2;
    const reach = height * (0.2 + edge * 0.55 + random() * 0.2);
    ctx.lineWidth = random() > 0.75 ? 3 : 1.5;
    trace(x, height, height - reach, 1);
  }
}

export function LiquidGlass() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const gl = canvas?.getContext("webgl", { antialias: false, alpha: false });
    if (!canvas || !gl) return; // the CSS version of `glass` stays in place

    const program = gl.createProgram()!;
    for (const [type, source] of [
      [gl.VERTEX_SHADER, VERTEX],
      [gl.FRAGMENT_SHADER, FRAGMENT],
    ] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      canvas.hidden = true; // an unused opaque canvas would paint the page black
      return;
    }
    gl.useProgram(program);

    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const position = gl.getAttribLocation(program, "p");
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

    const uniform = (name: string) => gl.getUniformLocation(program, name);
    const uSize = uniform("size");
    const uDpr = uniform("dpr");
    const uTime = uniform("time");
    const uMouse = uniform("mouse");
    const uPanes = uniform("panes");
    const uCount = uniform("count");
    gl.uniform1i(uniform("dim"), 0);
    gl.uniform1i(uniform("lit"), 1);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);

    const textures = [gl.createTexture(), gl.createTexture()];
    let width = 0;
    let height = 0;

    function upload(unit: number, color: string, glow: number) {
      const layer = document.createElement("canvas");
      layer.width = width;
      layer.height = height;
      const c = layer.getContext("2d")!;
      c.strokeStyle = c.fillStyle = color;
      c.shadowColor = "#b19f91";
      c.shadowBlur = glow;
      drawTraces(c, width, height);
      gl!.activeTexture(gl!.TEXTURE0 + unit);
      gl!.bindTexture(gl!.TEXTURE_2D, textures[unit]);
      gl!.texImage2D(gl!.TEXTURE_2D, 0, gl!.RGBA, gl!.RGBA, gl!.UNSIGNED_BYTE, layer);
      gl!.texParameteri(gl!.TEXTURE_2D, gl!.TEXTURE_MIN_FILTER, gl!.LINEAR);
      gl!.texParameteri(gl!.TEXTURE_2D, gl!.TEXTURE_WRAP_S, gl!.CLAMP_TO_EDGE);
      gl!.texParameteri(gl!.TEXTURE_2D, gl!.TEXTURE_WRAP_T, gl!.CLAMP_TO_EDGE);
    }

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const target = { x: -999, y: -999 };
    const mouse = { x: -999, y: -999 };
    const panes = new Float32Array(MAX_PANES * 4);
    let frame = 0;

    function resize() {
      const dpr = Math.min(devicePixelRatio, 1.5);
      width = canvas!.clientWidth;
      height = canvas!.clientHeight;
      canvas!.width = Math.round(width * dpr);
      canvas!.height = Math.round(height * dpr);
      gl!.viewport(0, 0, canvas!.width, canvas!.height);
      upload(0, "rgba(177,159,145,0.18)", 0);
      upload(1, "#f2dccb", 16);
      gl!.uniform2f(uSize, width, height);
      gl!.uniform1f(uDpr, canvas!.width / width);
    }

    function draw(time: number) {
      frame = requestAnimationFrame(draw);
      mouse.x += (target.x - mouse.x) * 0.14;
      mouse.y += (target.y - mouse.y) * 0.14;
      let count = 0;
      for (const element of document.querySelectorAll(".glass")) {
        if (count === MAX_PANES) break;
        const r = element.getBoundingClientRect();
        if (!r.width || r.bottom < 0 || r.top > height) continue;
        panes.set([r.left + r.width / 2, r.top + r.height / 2, r.width / 2, r.height / 2], count * 4);
        count++;
      }
      gl!.uniform4fv(uPanes, panes);
      gl!.uniform1i(uCount, count);
      gl!.uniform2f(uMouse, mouse.x, mouse.y);
      gl!.uniform1f(uTime, reduced ? 0 : time / 1000);
      gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    }

    function move(event: PointerEvent) {
      target.x = event.clientX;
      target.y = event.clientY;
    }

    const lost = () => {
      canvas.hidden = true;
      delete document.documentElement.dataset.gl;
    };

    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    resize();
    document.documentElement.dataset.gl = "";
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerdown", move);
    canvas.addEventListener("webglcontextlost", lost);
    frame = requestAnimationFrame(draw);
    return () => {
      delete document.documentElement.dataset.gl;
      observer.disconnect();
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerdown", move);
      canvas.removeEventListener("webglcontextlost", lost);
      cancelAnimationFrame(frame);
    };
  }, []);

  return <canvas ref={canvasRef} aria-hidden className="pointer-events-none fixed inset-0 -z-10 h-full w-full" />;
}
