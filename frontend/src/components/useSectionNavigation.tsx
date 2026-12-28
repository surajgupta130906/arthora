import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { Query } from "../lib/recordQuery";

import { WorkspaceSection } from "./AppShell";

export function useSectionNavigation<Page extends string>(initial: Page) {
  const [page, setPage] = useState(initial);
  const [visited, setVisited] = useState(() => new Set([initial]));
  const [preset, setPreset] = useState<{ query: Query; version: number }>();
  const positions = useRef(new Map<Page, number>());

  useLayoutEffect(() => {
    window.scrollTo({ top: positions.current.get(page) ?? 0, behavior: "instant" });
  }, [page, preset]);

  function navigate(next: Page, filter?: Query) {
    if (next === page && !filter) return;
    positions.current.set(page, window.scrollY);
    if (filter) {
      // A chart drill-down intentionally replaces only the transaction list query.
      positions.current.delete(next);
      setPreset(previous => ({ query: filter, version: (previous?.version ?? 0) + 1 }));
    }
    if (!visited.has(next)) setVisited(previous => new Set(previous).add(next));
    setPage(next);
  }

  function resetSections() {
    positions.current.clear();
    setVisited(new Set([initial]));
    setPreset(undefined);
    setPage(initial);
    window.scrollTo(0, 0);
  }

  function renderSection(id: Page, children: ReactNode) {
    return visited.has(id) ? <WorkspaceSection key={id} active={page === id}>{children}</WorkspaceSection> : null;
  }

  return { page, navigate, preset, renderSection, resetSections };
}
