import { useRef, useEffect, type PointerEvent } from "react";

const clamp = (v: number) => Math.max(-1, Math.min(1, v));

// The outer hit area never moves. Only the painted content follows the mouse.
export function useLandingMotion(effect: "magnet" | "tilt") {
  const last = useRef<{x:number; y:number; time:number} | null>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  function clear(node: HTMLElement) {
    clearTimeout(timer.current);
    last.current = null;
    node.style.removeProperty("--follow");
  }
  function move(e: PointerEvent<HTMLElement>) {
    if (e.pointerType !== "mouse" ||
        !matchMedia("(hover:hover) and (pointer:fine) and (prefers-reduced-motion:no-preference)").matches) return;
    const node = e.currentTarget;
    const {left,top,width,height} = node.getBoundingClientRect();
    const x = clamp(2 * (e.clientX-left) / width - 1);
    const y = clamp(2 * (e.clientY-top) / height - 1);
    if (effect === "magnet") {
      node.style.setProperty("--follow", `translate(${x*5}px,${y*3}px)`);
      return;
    }
    const prev = last.current;
    const dt = Math.max(8, e.timeStamp - (prev?.time ?? 0));
    const vx = prev ? clamp((e.clientX-prev.x) / dt) : 0;
    const vy = prev ? clamp((e.clientY-prev.y) / dt) : 0;
    last.current = {x:e.clientX, y:e.clientY, time:e.timeStamp};
    node.style.setProperty("--follow",
      `perspective(950px) rotateX(${-y*1.5-vy*1.5}deg) rotateY(${x*2+vx*2}deg)`);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => clear(node), 140);
  }
  return { onPointerMove:move, onPointerLeave:(e: PointerEvent<HTMLElement>) => clear(e.currentTarget),
    onPointerCancel:(e: PointerEvent<HTMLElement>) => clear(e.currentTarget) };
}
