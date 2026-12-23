import { useEffect, useMemo, useRef, type CSSProperties, type KeyboardEvent } from "react";
import type { View } from "../lib/workbench";

interface Entry {
  name: string;
  depth: number;
  path: string;
  isFolder: boolean;
}

/** Folders before files, each in alphabetical order. */
export function treeEntries(paths: string[]): Entry[] {
  const sortKey = (path: string) =>
    path
      .split("/")
      .map((part, index, parts) => (index < parts.length - 1 ? `0${part}` : `1${part}`))
      .join("/");
  const seen = new Set<string>();
  return [...paths]
    .sort((a, b) => (sortKey(a) < sortKey(b) ? -1 : 1))
    .flatMap((path) => {
      const parts = path.split("/");
      const folders = parts
        .slice(0, -1)
        .map((name, depth): Entry => ({ name, depth, path: parts.slice(0, depth + 1).join("/"), isFolder: true }))
        .filter((folder) => !seen.has(folder.path) && seen.add(folder.path));
      return [...folders, { name: parts.at(-1) ?? path, depth: parts.length - 1, path, isFolder: false }];
    });
}

export function FileTree({ view, onSelect }: { view: View; onSelect: (path: string) => void }) {
  const tree = useRef<HTMLElement>(null);
  const { files, changes, selected, revision } = view;
  const entries = useMemo(() => treeEntries(files.map((file) => file.path)), [files]);

  useEffect(() => {
    const container = tree.current;
    const current = container?.querySelector<HTMLElement>("[aria-current]");
    if (!container || !current) return;
    // scrollIntoView would move the whole page as well.
    const box = container.getBoundingClientRect();
    const item = current.getBoundingClientRect();
    container.scrollTop += Math.min(0, item.top - box.top) + Math.max(0, item.bottom - box.bottom);
    container.scrollLeft += Math.min(0, item.left - box.left - 16) + Math.max(0, item.right - box.right + 16);
  }, [selected, revision]);

  function moveWithArrows(event: KeyboardEvent) {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const buttons = [...(tree.current?.querySelectorAll("button") ?? [])];
    const next = buttons[buttons.indexOf(event.target as HTMLButtonElement) + step];
    next?.focus();
    next?.click();
  }

  return (
    <nav className="tree" ref={tree} aria-label="Generated files" onKeyDown={moveWithArrows}>
      {entries.map(({ name, depth, path, isFolder }) => {
        const style = { "--depth": depth } as CSSProperties;
        if (isFolder) {
          return (
            <div key={path} style={style}>
              {name}/
            </div>
          );
        }
        const change = changes.files.get(path);
        return (
          <button
            key={path}
            type="button"
            style={style}
            title={path}
            aria-current={path === selected || undefined}
            onClick={() => onSelect(path)}
          >
            <span key={change ? revision : "unchanged"} className={change && "marked"}>
              {name}
            </span>
            {change && <small>{describeChange(change)}</small>}
          </button>
        );
      })}
    </nav>
  );
}

function describeChange({ kind, added, removed }: { kind: "new" | "edited"; added: number; removed: number }): string {
  if (kind === "new") return "new";
  if (!added && !removed) return "changed";
  return [added && `+${added}`, removed && `−${removed}`].filter(Boolean).join(" ");
}
