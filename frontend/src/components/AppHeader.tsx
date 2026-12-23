import { Brand } from "./Brand";
import { ThemeToggle } from "./ThemeToggle";

const PAGES = [
  { path: "/existing", label: "Existing project" },
  { path: "/new", label: "New project" },
];

export function AppHeader() {
  return (
    <header className="app-header">
      <Brand />
      <nav aria-label="Main">
        {PAGES.map(({ path, label }) => (
          <a
            key={path}
            className="text-button"
            href={path}
            aria-current={location.pathname === path ? "page" : undefined}
          >
            {label}
          </a>
        ))}
      </nav>
      <ThemeToggle />
    </header>
  );
}
