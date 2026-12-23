import { describe, expect, it } from "vitest";
import { findProjects, isSecret, readFileList, selectFiles, withoutSecrets, type Folder } from "./folder";

function folder(files: Record<string, string>): Folder {
  const entries = Object.entries(files).map(([path, content]) => ({
    path,
    file: () => Promise.resolve(new File([content], path)),
  }));
  return { name: "shop", entries };
}

const paths = async (files: Record<string, string>, project = "") =>
  (await selectFiles(folder(files), project)).files.map(({ path }) => path).sort();

describe("selectFiles", () => {
  it("takes only what the detection reads", async () => {
    const files = {
      "package.json": "{}",
      "server.js": "",
      "src/app/main.ts": "",
      "Dockerfile": "",
      "README.md": "",
      "src/billing/invoice.ts": "",
      "tests/app.js": "",
      "customers.csv": "",
    };
    expect(await paths(files)).toEqual(["Dockerfile", "package.json", "server.js", "src/app/main.ts"]);
  });

  it("never takes secrets, and names the ones at the top", async () => {
    const files = {
      ".env": "KEY=1",
      ".env.production": "KEY=1",
      "server.pem": "",
      "config/id_rsa": "",
      "app.py": "KEY = '''-----BEGIN RSA PRIVATE KEY-----'''",
      "requirements.txt": "flask",
    };
    const selection = await selectFiles(folder(files), "");
    expect(selection.files.map(({ path }) => path)).toEqual(["requirements.txt"]);
    expect(selection.skipped.sort()).toEqual([".env", ".env.production", "app.py", "server.pem"]);
  });

  it("cuts lockfiles after their first lines", async () => {
    const { files } = await selectFiles(folder({ "package-lock.json": "x".repeat(50_000) }), "");
    expect(files[0]?.content).toHaveLength(1000);
  });

  it("reads one project of a repository with several", async () => {
    const files = { "api/requirements.txt": "", "api/app.py": "", "web/package.json": "" };
    expect(findProjects(folder(files))).toEqual(["api", "web"]);
    expect(await paths(files, "api")).toEqual(["app.py", "requirements.txt"]);
  });
});

it("prefers the chosen folder over the projects inside it", () => {
  expect(findProjects(folder({ "package.json": "", "packages/a/package.json": "" }))).toEqual([""]);
  expect(findProjects(folder({ "notes.txt": "" }))).toEqual([""]);
});

it("leaves out installed packages from a file list", () => {
  const list = ["shop/package.json", "shop/node_modules/a/package.json", "shop/.git/config"].map((path) =>
    Object.defineProperty(new File([""], "x"), "webkitRelativePath", { value: path }),
  );
  const { name, entries } = readFileList(list);
  expect(name).toBe("shop");
  expect(entries.map(({ path }) => path)).toEqual(["package.json"]);
});

it.each([
  ["settings.py", `SECRET_KEY = "abc123"`, `SECRET_KEY = "removed"`],
  ["app.js", `connect({ password: 'hunter2', user: "me" })`, `connect({ password: "removed", user: "removed" })`],
  ["app.py", `URL = "postgres://me:pw@db/shop"`, `URL = "postgres://removed@db/shop"`],
  ["app.py", `app.run(port=5000)`, `app.run(port=5000)`],
  [".env.example", "A=secret\n# note\nexport B=2", "A=\nexport B="],
  [".npmrc", "legacy-peer-deps=true\n//r.io/:_authToken=x", "legacy-peer-deps=true\n# credentials removed"],
])("removes the values of secrets from %s", (path, content, expected) => {
  expect(withoutSecrets(path, content)).toBe(expected);
});

it("tells examples from real environment files", () => {
  expect(isSecret(".env")).toBe(true);
  expect(isSecret("deploy/.env.local")).toBe(true);
  expect(isSecret(".env.example")).toBe(false);
  expect(isSecret("environment.ts")).toBe(false);
});
