import { useEffect, useRef } from "react";

export default function Waves() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const paint = () => {
      const w = canvas.clientWidth,
        h = canvas.clientHeight;
      const ratio = Math.min(2.5, Math.max(1.6, devicePixelRatio));
      canvas.width = w * ratio;
      canvas.height = h * ratio;
      const c = canvas.getContext("2d")!;
      c.scale(canvas.width / 1440, canvas.height / 520);
      c.globalCompositeOperation = "lighter";
      let seed = 35;
      const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
      for (const right of [false, true]) {
        c.save();
        if (right) {
          c.translate(1440, 0);
          c.scale(-1, 1);
        }
        const color = right ? "116,58,255" : "28,98,255";
        const bright = right ? "192,141,255" : "116,201,255";
        const opacity = (x: number) => Math.max(0, 1 - Math.pow(x / 645, 1.4));
        function dot(x: number, y: number, r: number, a: number, cl: string) {
          c.fillStyle = "rgba(" + cl + "," + a + ")";
          c.beginPath();
          c.arc(x, y, r, 0, Math.PI * 2);
          c.fill();
        }
        function ribbon(x: number, t: number, k: number) {
          const z = x / 650;
          const off = right ? 22 : 0;
          if (k === 1)
            return (
              182 +
              off +
              z * 220 +
              48 * Math.sin(x * 0.012 + (right ? 3 : 2.3) + t * 1.7) +
              t * (62 - 95 * z)
            );
          if (k === 2)
            return (
              254 -
              65 * Math.sin(x * 0.009 + (right ? 1.2 : 0) + t) +
              z * 68 +
              t * 70
            );
          return (
            200 +
            z * 175 +
            off +
            64 * Math.sin(x * 0.012 + (right ? 2.8 : 3.63) - t * 1.4) +
            t * (48 + 63 * Math.sin(x * 0.009 + 0.9))
          );
        }
        for (let i = 0; i < 490; i++) {
          const x = random() * 718,
            y = random() * 410;
          const a = random() ** 3 * 0.76 * (1 - Math.abs(y - 205) / 315);
          dot(x, y, random() * 1.2 + 0.3, a, random() < 0.7 ? color : bright);
        }
        for (const k of [2, 1, 0]) {
          const grad = c.createLinearGradient(0, 0, 645, 0);
          for (const t of [0, 0.23, 0.47, 0.65, 0.84, 1])
            grad.addColorStop(
              t,
              "rgba(" + color + "," + opacity(t * 645) + ")",
            );
          c.strokeStyle = grad;
          for (let i = -4; i < 43; i++) {
            const t = Math.max(i, 0) / 42;
            c.beginPath();
            for (let x = -10; x <= 650; x += 2) c.lineTo(x, ribbon(x, t, k));
            c.lineWidth = i < 0 ? [0, 5, 14, 32, 65][-i] : 0.8;
            c.globalAlpha =
              (i < 0
                ? [0, 0.16, 0.08, 0.05, 0.022][-i]
                : 0.48 * Math.exp(-t * 4) + 0.095) *
              (k === 0 ? 1 : k === 1 ? 0.6 : 0.39);
            c.stroke();
          }
          c.globalAlpha = 1;
          for (let i = 0; i < 1850; i++) {
            const x = random() * 630,
              t = random(),
              y = ribbon(x, t, k) + (random() - 0.5) * random() * 115;
            const r = 0.22 + random() ** 5 * 1.3;
            const a =
              (0.1 + random() ** 2 * 0.9) * opacity(x) * (k === 0 ? 1 : 0.64);
            if (r > 1.1) dot(x, y, 3.4, a * 0.15, color);
            dot(x, y, r, a, random() > 0.63 ? bright : color);
          }
        }
        c.restore();
      }
    };
    const observer = new ResizeObserver(paint);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, []);
  return <canvas ref={ref} className="waves" aria-hidden="true" />;
}
