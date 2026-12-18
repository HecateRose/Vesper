import React, { useEffect, useRef } from "react";
export function Signal({ active, level }: { active: boolean; level: number }) {
  const el = useRef<HTMLCanvasElement>(null),
    state = useRef({ active, level });
  state.current = { active, level };
  useEffect(() => {
    const canvas = el.current!,
      ctx = canvas.getContext("2d")!;
    let raf = 0,
      w = 0,
      h = 0,
      prev = 0,
      strength = 0.24,
      phase = 0;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    function size() {
      const box = canvas.getBoundingClientRect(),
        ratio = Math.min(devicePixelRatio, 2);
      w = box.width;
      h = box.height;
      canvas.width = Math.floor(w * ratio);
      canvas.height = Math.floor(h * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    }
    const observer = new ResizeObserver(size);
    observer.observe(canvas);
    size();
    const frame = (t: number) => {
      raf = requestAnimationFrame(frame);
      if (document.hidden || t - prev < (state.current.active ? 14 : 32))
        return;
      const dt = Math.min(t - prev, 40);
      prev = t;
      if (!motion.matches)
        phase += dt * (state.current.active ? 0.0032 : 0.00062);
      strength +=
        ((state.current.active ? 0.52 + state.current.level * 0.42 : 0.24) -
          strength) *
        0.14;
      ctx.clearRect(0, 0, w, h);
      const styles = getComputedStyle(canvas);
      ctx.strokeStyle = styles.color;
      for (let k = 0; k < 26; k++) {
        const layer = k / 25;
        ctx.globalAlpha = 0.14 + 0.68 * Math.pow(layer, 1.4);
        ctx.lineWidth = 0.9;
        ctx.beginPath();
        for (let j = 0; j <= 176; j++) {
          const x = j / 176,
            rad = x * 6.28318;
          const env = Math.sin(Math.PI * x) ** 1.32;
          const s =
            Math.sin(2.28 * rad + phase + layer * 2.6) +
            0.42 * Math.cos(4.2 * rad - phase * 0.86 + layer * 2.9);
          const y =
            h * 0.5 +
            env *
              h *
              ((0.17 + strength * 0.11) * s +
                0.17 * (layer - 0.5) * Math.cos(rad + phase * 0.7) +
                0.036 * Math.sin(8 * rad + phase * 2 + layer));
          ctx.lineTo(w * x, y);
        }
        ctx.stroke();
      }
    };
    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, []);
  return <canvas ref={el} aria-hidden className="signal" />;
}
