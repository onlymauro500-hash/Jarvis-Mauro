import { useEffect, useRef } from "react";

export type CoreState = "standby" | "listening" | "thinking" | "speaking" | "executing" | "completed" | "error";

interface Palette { hue: number; sat: number; speed: number; pulse: number; label: string }

export const CORE_STATES: Record<CoreState, Palette> = {
  standby:   { hue: 196, sat: 95, speed: 0.25, pulse: 0.15, label: "En espera" },
  listening: { hue: 186, sat: 100, speed: 0.6, pulse: 0.55, label: "Escuchando" },
  thinking:  { hue: 215, sat: 95, speed: 1.4, pulse: 0.3, label: "Pensando" },
  speaking:  { hue: 190, sat: 100, speed: 0.8, pulse: 0.8, label: "Hablando" },
  executing: { hue: 205, sat: 100, speed: 1.0, pulse: 0.35, label: "Ejecutando" },
  completed: { hue: 160, sat: 80, speed: 0.4, pulse: 0.25, label: "Completado" },
  error:     { hue: 350, sat: 85, speed: 0.5, pulse: 0.4, label: "Error" },
};

interface Props { state: CoreState; level?: number; reducedMotion?: boolean; size?: number }

/** Animated JARVIS core drawn on a 2D canvas. `level` (0..1) is the live audio level when available. */
export function Core({ state, level = 0, reducedMotion = false, size = 360 }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const live = useRef({ state, level, reducedMotion });
  live.current = { state, level, reducedMotion };

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return; // jsdom / no canvas support
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);
    const c = size / 2;
    let raf = 0;
    let t = 0;
    let hue = CORE_STATES[state].hue;
    const particles = Array.from({ length: 70 }, (_, i) => ({
      a: (i / 70) * Math.PI * 2, r: 0.62 + Math.random() * 0.3, s: 0.3 + Math.random() * 0.7, z: Math.random(),
    }));

    const frame = () => {
      const { state: st, level: lv, reducedMotion: rm } = live.current;
      const p = CORE_STATES[st];
      hue += (p.hue - hue) * 0.05; // smooth colour transition between states
      t += rm ? 0.002 : 0.016 * p.speed;
      const breath = rm ? 0 : Math.sin(t * 2.2) * p.pulse * 0.5 + lv * 0.9;
      const col = (l: number, a: number) => `hsla(${hue}, ${p.sat}%, ${l}%, ${a})`;
      ctx.clearRect(0, 0, size, size);

      // ambient halo
      const halo = ctx.createRadialGradient(c, c, 0, c, c, c);
      halo.addColorStop(0, col(70, 0.35 + breath * 0.15));
      halo.addColorStop(0.35, col(50, 0.12));
      halo.addColorStop(1, col(20, 0));
      ctx.fillStyle = halo;
      ctx.fillRect(0, 0, size, size);

      // rotating segmented rings
      const rings = [
        { r: 0.86, w: 1.2, seg: 48, gap: 0.45, dir: 1, a: 0.35 },
        { r: 0.74, w: 2, seg: 12, gap: 0.25, dir: -1.6, a: 0.65 },
        { r: 0.6, w: 1, seg: 90, gap: 0.6, dir: 0.7, a: 0.4 },
      ];
      for (const ring of rings) {
        const R = ring.r * c * (1 + breath * 0.03);
        const step = (Math.PI * 2) / ring.seg;
        ctx.strokeStyle = col(72, ring.a);
        ctx.lineWidth = ring.w;
        for (let i = 0; i < ring.seg; i++) {
          const s = i * step + t * ring.dir;
          ctx.beginPath();
          ctx.arc(c, c, R, s, s + step * (1 - ring.gap));
          ctx.stroke();
        }
      }

      // orbiting particles
      for (const q of particles) {
        const a = q.a + t * q.s * (st === "thinking" ? 2.2 : 1);
        const R = q.r * c * (0.92 + breath * 0.08);
        const x = c + Math.cos(a) * R;
        const y = c + Math.sin(a) * R * (0.94 + q.z * 0.06);
        ctx.fillStyle = col(80, 0.25 + q.z * 0.6);
        ctx.beginPath();
        ctx.arc(x, y, 0.6 + q.z * 1.4, 0, Math.PI * 2);
        ctx.fill();
      }

      // audio / pulse waveform ring
      ctx.beginPath();
      const base = 0.42 * c;
      for (let i = 0; i <= 128; i++) {
        const a = (i / 128) * Math.PI * 2;
        const wobble = rm ? 0 : (Math.sin(a * 6 + t * 5) * 0.5 + Math.sin(a * 11 - t * 3) * 0.5) * (2 + breath * 14);
        const R = base + wobble;
        const x = c + Math.cos(a) * R;
        const y = c + Math.sin(a) * R;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = col(78, 0.85);
      ctx.lineWidth = 1.5;
      ctx.shadowColor = col(60, 0.9);
      ctx.shadowBlur = 16;
      ctx.stroke();
      ctx.shadowBlur = 0;

      // nucleus
      const nucleus = ctx.createRadialGradient(c, c, 0, c, c, base * 0.85);
      nucleus.addColorStop(0, col(97, 1));
      nucleus.addColorStop(0.35, col(75, 0.85));
      nucleus.addColorStop(1, col(45, 0));
      ctx.fillStyle = nucleus;
      ctx.beginPath();
      ctx.arc(c, c, base * (0.85 + breath * 0.08), 0, Math.PI * 2);
      ctx.fill();

      raf = requestAnimationFrame(frame);
    };
    frame();
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [size]);

  return (
    <div className="core" data-state={state} role="img" aria-label={`JARVIS: ${CORE_STATES[state].label}`}>
      <canvas ref={canvasRef} style={{ width: size, height: size }} />
      <div className="core-label">{CORE_STATES[state].label}</div>
    </div>
  );
}
