import { ProgressButton } from "./MotionControls";
import { useLayoutEffect, useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { ChevronDown, Plus } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import "./CategoryField.css";

type Catalog = { suggested: string[]; custom: string[] };
type Choice = { name: string; created: boolean };

const clean = (name: string) => name.trim().replace(/\s+/g, " ").normalize("NFC");
const key = (name: string) => clean(name).toLocaleLowerCase("en-IN");

export default function CategoryField({ token, orgId, movement, value, onChange, quickPicks = false }: {
  token: string; orgId: number; movement: string; value: string;
  onChange: (value: string) => void; quickPicks?: boolean;
}) {
  const id = useId();
  const menu = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const editor = useRef<HTMLDialogElement>(null);
  const draft = useRef<HTMLInputElement>(null);
  const path = `/workspaces/${orgId}/categories`;
  const [catalog, setCatalog] = useState<Catalog>({ suggested: [], custom: [] });
  const [open, setOpen] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [active, setActive] = useState(-1);
  const [unavailable, setUnavailable] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const names = [...catalog.custom, ...catalog.suggested];
  const exact = names.find(name => key(name) === key(value));
  const options = exact ? names : names.filter(name => key(name).includes(key(value)));

  // Reopen with the latest workspace names, including additions from other tabs.
  useEffect(() => {
    if (!refresh && !quickPicks) return;
    const controller = new AbortController();
    workspaceClient(token).get<Catalog>(path, { params: { movement }, signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) { setCatalog(data); setUnavailable(false); }
      }).catch(() => { if (!controller.signal.aborted) setUnavailable(true); });
    return () => controller.abort();
  }, [token, path, movement, refresh, quickPicks]);

  useLayoutEffect(() => {
    const panel = menu.current, input = field.current;
    if (!open || !panel || !input) return;
    const viewport = window.visualViewport;
    function position() {
      if (!input || !panel) return;
      const box = input.getBoundingClientRect();
      const top = viewport?.offsetTop ?? 0;
      const above = box.top - top - 80; // allow for the sticky workspace header
      const below = top + (viewport?.height ?? innerHeight) - box.bottom - 12;
      const up = below < 240 && above > below;
      panel.dataset.side = up ? "above" : "below";
      panel.style.setProperty("--menu-space", Math.max(90, up ? above : below) + "px");
    }
    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, {passive:true});
    viewport?.addEventListener("resize", position);
    viewport?.addEventListener("scroll", position);
    return () => {
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position);
      viewport?.removeEventListener("resize", position);
      viewport?.removeEventListener("scroll", position);
    };
  }, [open]);

  function showChoices() {
    if (!open) setRefresh(n => n + 1);
    setOpen(true);
  }

  function pick(name: string) {
    setNotice(""); onChange(name); setOpen(false); setActive(-1);
  }

  function create() {
    setOpen(false); setError(""); setActive(-1);
    if (draft.current) draft.current.value = exact ? "" : clean(value);
    editor.current?.showModal();
    draft.current?.focus();
  }

  async function saveName() {
    const name = clean(draft.current?.value ?? "");
    if (saving) return;
    if (!name) { setError("Enter a category name."); return; }
    setSaving(true); setError("");
    try {
      const { data } = await workspaceClient(token).post<Choice>(path, { name, movement });
      setCatalog(current => current.suggested.includes(data.name) ? current : {
        ...current, custom: [data.name, ...current.custom.filter(name => key(name) !== key(data.name))],
      });
      pick(data.name);
      setNotice(data.created ? "Category saved for this workspace." : "Existing category selected.");
      editor.current?.close();
    } catch {
      setError("Could not save this category. Check your connection and workspace access, then try again.");
    } finally { setSaving(false); }
  }

  function keyboard(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") { setOpen(false); setActive(-1); return; }
    if (event.key === "Enter" && open) {
      event.preventDefault();
      if (active === options.length) create();
      else pick(options[active] ?? exact ?? clean(value));
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = event.key === "ArrowDown" ? (active + 1) % (options.length + 1)
        : active <= 0 ? options.length : active - 1;
      showChoices(); setActive(next);
      requestAnimationFrame(() => document.getElementById(id + "-" + next)?.scrollIntoView({ block: "nearest" }));
    }
  }

  return <>
    <div className="category-field">
      <label htmlFor={id}>Category</label>
      <div className="category-input">
        <input id={id} type="text" name="category" role="combobox" autoComplete="off"
          aria-autocomplete="list" aria-expanded={open} aria-controls={open ? id + "-list" : undefined}
          aria-activedescendant={open && active >= 0 ? id + "-" + active : undefined}
          placeholder="Choose or type" required maxLength={100} value={value}
          ref={field} onFocus={showChoices} onClick={showChoices}
          onChange={e => { onChange(e.target.value); setNotice(""); setActive(-1); showChoices(); }}
          onKeyDown={keyboard} onBlur={() => { setOpen(false); setActive(-1); onChange(exact ?? clean(value)); }} />
        <ChevronDown size={17} aria-hidden="true"/>
        {open && <div className="category-menu" ref={menu} id={id + "-list"} role="listbox" aria-label="Categories"
          onMouseDown={e => e.preventDefault()}>
          <div className="category-options" role="presentation">
            {options.map((name, index) => <button type="button" role="option" key={name}
              id={id + "-" + index} aria-selected={name === exact} tabIndex={-1}
              className={active === index ? "highlight" : ""} onClick={() => pick(name)}>{name}</button>)}
          </div>
          <button type="button" role="option" aria-selected="false" tabIndex={-1} id={id + "-" + options.length}
            className={"category-add " + (active === options.length ? "highlight" : "")} onClick={create}>
            <Plus size={16}/> Create custom category
          </button>
        </div>}
      </div>
      {notice && <small role="status">{notice}</small>}
      {unavailable && <small role="alert">Suggestions unavailable. You can still type a category.</small>}
      <dialog ref={editor} className="category-dialog" aria-labelledby={id + "-title"}
        onCancel={e => { if (saving) e.preventDefault(); }}
        onClose={() => { field.current?.focus({ preventScroll: true }); setOpen(false); }}>
        <h3 id={id + "-title"}>Create custom category</h3>
        <p className="ws-help">{movement === "inflow" ? "Use for money received in this workspace."
          : "Use for expenses and bills in this workspace."}</p>
        <label>Category name<input ref={draft} maxLength={100} autoComplete="off"
          placeholder={movement === "inflow" ? "e.g. Consulting" : "e.g. Packaging"} disabled={saving}
          onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); void saveName(); } }}/></label>
        {error && <p className="negative" role="alert">{error}</p>}
        <div className="ws-actions">
          <ProgressButton type="button" busy={saving} pending="Saving…" onClick={saveName}>Save category</ProgressButton>
          <button type="button" className="ws-secondary" disabled={saving} onClick={() => editor.current?.close()}>Cancel</button>
        </div>
      </dialog>
    </div>
    {quickPicks && names.length > 0 && <div className="ws-category-hints"><small>Suggested categories</small>
      <div className="ws-actions">{[...catalog.custom.slice(0, 4), ...catalog.suggested].map(name =>
        <button type="button" key={name} className={value === name ? "ws-chip selected" : "ws-chip"}
          onClick={() => pick(name)}>{name}</button>)}</div>
    </div>}
  </>;
}
