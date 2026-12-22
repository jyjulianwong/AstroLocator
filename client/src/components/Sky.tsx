import { useEffect, useRef } from "react";

// The animated night behind the app: a WebGL nebula, a 2D canvas of drifting, twinkling stars,
// constellations and shooting stars, and a slowly turning zodiac wheel. Deliberately not tied to
// prefers-reduced-motion: the owner wants it moving for everyone. It only rests while the tab is
// hidden. Without WebGL the CSS gradient on `.sky` shows through.

const VERTEX = `attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }`;
const FRAGMENT = `
precision mediump float;
uniform vec2 size;
uniform float time;
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.0), f.x), f.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 5; i++) { v += a * noise(p); p = p * 2.03 + 17.0; a *= 0.5; }
  return v;
}
void main() {
  vec2 uv = gl_FragCoord.xy / min(size.x, size.y);
  float t = time * 0.035;
  vec2 warp = vec2(fbm(uv * 1.6 + t), fbm(uv * 1.6 - t + 5.2));
  float cloud = fbm(uv * 1.9 + warp * 1.8 + vec2(t * 0.6, -t * 0.4));
  float veil = fbm(uv * 2.7 - warp * 1.4 - t);
  vec3 colour = vec3(0.028, 0.031, 0.090);
  colour += vec3(0.30, 0.16, 0.56) * smoothstep(0.38, 0.85, cloud);
  colour += vec3(0.02, 0.27, 0.34) * smoothstep(0.45, 0.88, veil);
  colour += vec3(0.38, 0.11, 0.30) * smoothstep(0.55, 0.92, cloud * warp.x * 1.8);
  gl_FragColor = vec4(colour, 1.0);
}`;

function startNebula(canvas: HTMLCanvasElement): ((time: number) => void) | null {
  const gl = canvas.getContext("webgl", { antialias: false, powerPreference: "low-power" });
  if (!gl) return null;
  const program = gl.createProgram();
  if (!program) return null;
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "p");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  const size = gl.getUniformLocation(program, "size");
  const clock = gl.getUniformLocation(program, "time");
  return (time) => {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(size, canvas.width, canvas.height);
    gl.uniform1f(clock, time);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
}

// Star positions as fractions of the screen.
const CONSTELLATIONS: [number, number][][] = [
  [[0.08, 0.2], [0.15, 0.14], [0.22, 0.19], [0.27, 0.11], [0.34, 0.16]],
  [[0.66, 0.62], [0.73, 0.57], [0.79, 0.66], [0.9, 0.61], [0.86, 0.74], [0.79, 0.66]],
  [[0.18, 0.78], [0.25, 0.72], [0.3, 0.83], [0.4, 0.88]],
];

export function Sky() {
  const nebulaRef = useRef<HTMLCanvasElement>(null);
  const starsRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const nebula = nebulaRef.current;
    const stars = starsRef.current;
    const ctx = stars?.getContext("2d");
    if (!nebula || !stars || !ctx) return;
    const paint = startNebula(nebula);
    let width = 0;
    let height = 0;
    let field: { x: number; y: number; depth: number; phase: number }[] = [];

    const resize = () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      // The clouds are soft, so a third of the resolution is plenty and kind to phone batteries.
      nebula.width = Math.ceil(w / 3);
      nebula.height = Math.ceil(h / 3);
      stars.width = w * ratio;
      stars.height = h * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      // A phone's address bar changes only the height: don't reshuffle the sky for that.
      if (w !== width || Math.abs(h - height) > 160) {
        field = Array.from({ length: Math.min(320, Math.round((w * h) / 4200)) }, () => ({
          x: Math.random(),
          y: Math.random(),
          depth: Math.random(),
          phase: Math.random() * Math.PI * 2,
        }));
      }
      width = w;
      height = h;
    };

    const draw = (time: number) => {
      paint?.(time);
      ctx.clearRect(0, 0, width, height);
      for (const s of field) {
        const x = ((s.x + time * (0.0015 + s.depth * 0.006)) % 1) * width;
        const twinkle = 0.55 + 0.45 * Math.sin(time * (1 + s.depth * 2.5) + s.phase);
        ctx.globalAlpha = twinkle * (0.35 + s.depth * 0.65);
        ctx.fillStyle = s.phase > 5.4 ? "#E9C97F" : "#EEEBFF";
        ctx.beginPath();
        ctx.arc(x, s.y * height, 0.4 + s.depth * s.depth * 1.5, 0, Math.PI * 2);
        ctx.fill();
      }
      CONSTELLATIONS.forEach((points, i) => {
        const glow = 0.5 + 0.5 * Math.sin(time * 0.35 + i * 2.1);
        const sway = Math.sin(time * 0.12 + i) * 10;
        ctx.globalAlpha = 0.12 + glow * 0.3;
        ctx.strokeStyle = "#9D8CFF";
        ctx.fillStyle = "#E9C97F";
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        points.forEach(([x, y], j) => ctx[j ? "lineTo" : "moveTo"](x * width + sway, y * height));
        ctx.stroke();
        for (const [x, y] of points) {
          ctx.beginPath();
          ctx.arc(x * width + sway, y * height, 1.8, 0, Math.PI * 2);
          ctx.fill();
        }
      });
      // A shooting star every few seconds, from a different place each time.
      const cycle = Math.floor(time / 4.5);
      const t = (time % 4.5) / 1.1;
      if (t < 1) {
        const x = ((cycle * 0.618) % 1) * width + t * 260;
        const y = ((cycle * 0.377) % 0.6) * height + t * 130;
        const trail = ctx.createLinearGradient(x - 90, y - 45, x, y);
        trail.addColorStop(0, "rgba(238,235,255,0)");
        trail.addColorStop(1, "rgba(238,235,255,0.95)");
        ctx.globalAlpha = Math.sin(t * Math.PI);
        ctx.strokeStyle = trail;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(x - 90, y - 45);
        ctx.lineTo(x, y);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };

    let frame = 0;
    let last = 0;
    const loop = (now: number) => {
      frame = requestAnimationFrame(loop);
      if (now - last < 32) return; // about 30 frames a second
      last = now;
      draw(now / 1000);
    };
    resize();
    frame = requestAnimationFrame(loop);
    window.addEventListener("resize", resize);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return (
    <div className="sky" aria-hidden="true">
      <canvas ref={nebulaRef} />
      <canvas ref={starsRef} />
      <svg className="zodiac" viewBox="-100 -100 200 200" fill="none" stroke="currentColor" strokeWidth="0.4">
        {[96, 78, 52].map((r) => (
          <circle key={r} r={r} />
        ))}
        <circle r="87" strokeDasharray="0.5 4" strokeWidth="3" />
        {Array.from({ length: 12 }, (_, i) => (
          <g key={i} transform={`rotate(${i * 30})`}>
            <path d="M0 -52V-96" />
            {/* U+FE0E keeps phones from drawing these as colour emoji. */}
            <text transform="rotate(15)" y="-61" textAnchor="middle" fontSize="11" fill="currentColor" stroke="none">
              {String.fromCharCode(0x2648 + i, 0xfe0e)}
            </text>
          </g>
        ))}
        <path d="M0 -52L45 26L-45 26ZM0 52L45 -26L-45 -26Z" />
      </svg>
    </div>
  );
}
