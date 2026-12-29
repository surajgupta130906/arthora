import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { Query } from "../lib/recordQuery";
import { WorkspaceSection } from "./AppShell";

export type InsightView = "Cash flow" | "Customers" | "Payment risk" | "Budget planner" | "By customer" | "Combined delays" | "Cash scenarios" | "Prediction quality";
export type RiskReview = {
  revision: number;
  payments: { id: number; name: string; days: number; scheduled: string; amount: number }[];
};
type Presets<T extends string> = Partial<Record<T, Query>>;

export function useSectionNavigation<Page extends string>(initial: Page) {
  type Entry = { page: Page; insightView: InsightView; review?: RiskReview; top: number; presets: Presets<Page> };
  const start: Entry = { page: initial, insightView: "Payment risk", top: 0, presets: {} };
  const [current, setCurrent] = useState(start);
  const [trail, setTrail] = useState<Entry[]>([]);
  const [visited, setVisited] = useState(() => new Set([initial]));
  const positions = useRef(new Map<Page, number>());
  const { page, insightView, presets, review } = current;

  useLayoutEffect(() => {
    window.scrollTo({ top: current.top, behavior: "instant" });
  }, [current]);

  function visit(entry: Entry) {
    const previous = { ...current, top: window.scrollY };
    if (!review) positions.current.set(page, previous.top);
    setTrail(history => [...history.slice(-49), previous]);
    if (!visited.has(entry.page)) setVisited(previous => new Set(previous).add(entry.page));
    setCurrent(entry);
  }

  function navigate(next: Page, filter?: Query, scenario?: RiskReview) {
    if (next === page && !filter && !scenario && !review) return;
    const nextPresets = filter ? { ...presets, [next]: filter } : presets;
    visit({ page: next, insightView, review: scenario, presets: nextPresets,
      top: filter || scenario ? 0 : positions.current.get(next) ?? 0 });
  }

  function openInsight(next: Page, view: InsightView) {
    visit({page: next, insightView: view, presets, top: 0});
  }

  function switchInsight(view: InsightView) {
    if (insightView !== view) visit({ ...current, insightView: view, top: 0 });
  }

  function back() {
    const previous = trail.at(-1);
    if (!previous) return;
    if (!review) positions.current.set(page, window.scrollY);
    setTrail(history => history.slice(0, -1));
    setCurrent(previous);
  }

  function resetSections() {
    positions.current.clear();
    setTrail([]);
    setVisited(new Set([initial]));
    setCurrent(start);
  }

  function renderSection(id: Page, children: ReactNode) {
    return visited.has(id) ? <WorkspaceSection key={id} active={page === id && !review}>{children}</WorkspaceSection> : null;
  }

  const previous = trail.at(-1);
  return { page, navigate, presets, renderSection, resetSections, review, insightView, switchInsight, openInsight,
    back: previous ? back : undefined, previous: previous?.page === "Insights" ? previous.insightView : previous?.page };
}
