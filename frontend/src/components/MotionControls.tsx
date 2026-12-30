import { useLayoutEffect, useRef, type ComponentPropsWithoutRef, type ReactNode } from "react";
import { Moon, Sun } from "lucide-react";

// Measure the selected button, including when a group wraps or its hidden
// workspace section becomes visible. Only a change of selection glides.
export function PillGroup({ label, className = "ins-options", children }: {
  label: string; className?: string; children: ReactNode;
}) {
  const marker = useRef<HTMLSpanElement>(null);
  const last = useRef<HTMLButtonElement | null>(null);
  useLayoutEffect(() => {
    const pill = marker.current!;
    const group = pill.parentElement!;
    const active = group.querySelector<HTMLButtonElement>('button[aria-pressed="true"]');
    if (!active) { pill.hidden = true; last.current = null; return; }
    function place() {
      if (!active?.offsetWidth) return;
      const previous = last.current;
      const glide = previous && previous !== active && !pill.hidden && previous.isConnected &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches;
      const from = glide ? pill.getBoundingClientRect() : null;
      last.current = active;
      pill.hidden = false;
      const line = group.classList.contains("dp-nav");
      const width = active.offsetWidth, height = line ? 3 : active.offsetHeight;
      pill.style.width = width + "px";
      pill.style.height = height + "px";
      pill.style.left = active.offsetLeft + "px";
      pill.style.top = (active.offsetTop + (line ? active.offsetHeight - height : 0)) + "px";
      if (!from) return;
      pill.getAnimations().forEach(a => a.cancel());
      const to = pill.getBoundingClientRect();
      pill.animate([
        {transform: `translate(${from.left-to.left}px,${from.top-to.top}px) scale(${from.width/width},${from.height/height})`},
        {transform:"none"},
      ], {duration:230, easing:"cubic-bezier(.2,.8,.2,1)"});
    }
    place();
    const observer = new ResizeObserver(place);
    observer.observe(group);
    group.querySelectorAll("button").forEach(node => observer.observe(node));
    return () => observer.disconnect();
  });
  return <div className={className + " glide-group"} role="group" aria-label={label}>
    <span className="glide-pill" ref={marker} aria-hidden="true"/>{children}
  </div>;
}

export function ThemeToggle({ dark, toggle }: {dark: boolean; toggle: () => void}) {
  return <button type="button" className="theme-toggle" aria-label="Toggle theme" aria-pressed={dark}
    title={dark ? "Use light theme" : "Use dark theme"} onClick={toggle}>
    <span aria-hidden="true"><Sun size={15}/><Moon size={15}/></span>
  </button>;
}

export function ProgressButton({ busy, pending, disabled, className = "ws-primary", children, ...props }:
  ComponentPropsWithoutRef<"button"> & { busy: boolean; pending: string }) {
  return <button {...props} className={className+" progress-button"} disabled={busy || disabled}
    aria-busy={busy} aria-live="polite">
    <span aria-hidden={busy}>{children}</span>
    <span aria-hidden={!busy} className="progress-message">{pending}</span>
  </button>;
}

export function Skeleton({ kind, label }: {
  kind: "overview" | "insights" | "records" | "search"; label: string;
}) {
  const rows = kind === "records" || kind === "search";
  return <div className={"loading-shape shape-" + kind} role="status">
    <span className="sr-only">{label}</span>
    {rows ? Array.from({length:kind === "search" ? 3 : 5}, (_,i) =>
      <div key={i} aria-hidden="true"><i/><i/><i/></div>) : <>
      {kind === "overview" && <div className="summary-cards" aria-hidden="true">
        {[1,2,3,4].map(n => <div key={n}><i/><i/><i/></div>)}
      </div>}
      <div className="shape-panels" aria-hidden="true">
        <div><i/><i/><i/></div><div><i/><i/><i/></div>
      </div>
    </>}
  </div>;
}
