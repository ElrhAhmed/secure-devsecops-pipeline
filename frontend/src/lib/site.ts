import { createContext, use } from "react";
import { getSite } from "./api";
import type { Site } from "./types";

/** FastAPI writes this into the page. The Vite dev server doesn't, so it is fetched there. */
export async function loadSite(): Promise<Site> {
  const embedded = document.getElementById("site")?.textContent;
  return embedded ? (JSON.parse(embedded) as Site) : getSite();
}

export const SiteContext = createContext<Site>({
  name: "",
  build_checks: false,
  runtimes: { python: [], node: [] },
  services: { postgres: "PostgreSQL", mysql: "MySQL", redis: "Redis" },
});

export const useSite = () => use(SiteContext);
