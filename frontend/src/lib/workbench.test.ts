import { expect, it } from "vitest";
import { treeEntries } from "../components/FileTree";
import type { PreviewFile } from "./types";
import { comparedView, firstView, nextView } from "./workbench";

const files = (contents: Record<string, string>): PreviewFile[] =>
  Object.entries(contents).map(([path, content]) => ({ path, content, lines: null }));

const first = firstView(files({ Dockerfile: "a", "README.md": "r" }), "Dockerfile");

it("opens the file that an option adds", () => {
  const view = nextView(first, files({ Dockerfile: "a", "app/cache.py": "c", "README.md": "r2" }), true);
  expect(view.selected).toBe("app/cache.py");
  expect(view.changes.files.size).toBe(2);
});

it("leaves the open file and its marks alone while a name is typed", () => {
  const view = nextView(first, files({ Dockerfile: "b", "README.md": "r2" }), false);
  expect(view.selected).toBe("Dockerfile");
  expect(view.changes.files.size).toBe(0);
});

it("moves away from a file that no longer exists", () => {
  const view = nextView({ ...first, selected: "README.md" }, files({ Dockerfile: "a" }), true);
  expect(view.selected).toBe("Dockerfile");
});

it("compares with the files of the project, and marks nothing if it has none", () => {
  const proposed = files({ Dockerfile: "b", "compose.yaml": "c" });
  expect([...comparedView(null, files({ Dockerfile: "a" }), proposed).changes.files.keys()]).toHaveLength(2);
  expect(comparedView(null, [], proposed).changes.files.size).toBe(0);
});

it("lists folders before files", () => {
  const names = treeEntries(["Dockerfile", "src/lib/a.js", "src/b.js", "app/main.py"]).map(({ name }) => name);
  expect(names).toEqual(["app", "main.py", "src", "lib", "a.js", "b.js", "Dockerfile"]);
});
