import { useSyncExternalStore } from "react";

const root = document.documentElement;

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(root, { attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, () => root.dataset.theme);
  const other = theme === "dark" ? "light" : "dark";

  function toggle() {
    localStorage.setItem("theme", other);
    root.dataset.theme = other;
  }

  return (
    <button className="text-button" type="button" onClick={toggle} aria-label={`Use ${other} theme`}>
      {other === "dark" ? "Dark" : "Light"}
    </button>
  );
}
