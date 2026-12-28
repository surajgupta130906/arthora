import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { Query } from "../lib/recordQuery";

import { WorkspaceSection } from "./AppShell";

export function useSectionNavigation<Page extends string>(initial: Page) {
  const [page, setPage] = useState(initial);
  const [visited, setVisited] = useState(() => new Set([initial]));
  const [presets, setPresets] = useState<Partial<Record<Page, { query: Query; version: number }>>>({});
  const positions = useRef(new Map<Page, number>());

  useLayoutEffect(() => {
    window.scrollTo({ top: positions.current.get(page) ?? 0, behavior: "instant" });
  }, [page, presets]);

  function navigate(next: Page, filter?: Query) {
    if (next === page && !filter) return;
    positions.current.set(page, window.scrollY);
    if (filter) {
      // A chart drill-down intentionally replaces only the destination list query.
      positions.current.delete(next);
      setPresets(previous => ({ ...previous, [next]: { query: filter, version: (previous[next]?.version ?? 0) + 1 } }));
    }
    if (!visited.has(next)) setVisited(previous => new Set(previous).add(next));
    setPage(next);
  }

  function resetSections() {
    positions.current.clear();
    setVisited(new Set([initial]));
    setPresets({});
    setPage(initial);
    window.scrollTo(0, 0);
  }

  function renderSection(id: Page, children: ReactNode) {
    return visited.has(id) ? <WorkspaceSection key={id} active={page === id}>{children}</WorkspaceSection> : null;
  }

  return { page, navigate, presets, renderSection, resetSections };
}
