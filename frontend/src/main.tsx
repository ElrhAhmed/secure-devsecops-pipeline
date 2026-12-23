import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { loadSite, SiteContext } from "./lib/site";
import { ExistingProject } from "./screens/ExistingProject";
import { Landing } from "./screens/Landing";
import { NewProject } from "./screens/NewProject";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/controls.css";
import "./styles/workbench.css";
import "./styles/dialog.css";
import "./styles/landing.css";
import "./styles/app.css";
import "./styles/existing.css";

const root = document.getElementById("root");
if (!root) throw new Error("The page has no root element");

const site = await loadSite();

function screen() {
  switch (location.pathname) {
    case "/new":
      return <NewProject />;
    case "/existing":
      return <ExistingProject />;
    default:
      return <Landing />;
  }
}

createRoot(root).render(
  <StrictMode>
    <SiteContext value={site}>{screen()}</SiteContext>
  </StrictMode>,
);
