import type { ProjectFile } from "./types";

/** A file that can be read, but hasn't been. */
export interface FolderEntry {
  path: string;
  file: () => Promise<File>;
}

export interface Folder {
  name: string;
  entries: FolderEntry[];
}

export interface Selection {
  files: ProjectFile[];
  /** Files that would help, but may hold secrets. */
  skipped: string[];
}

const SKIPPED_FOLDERS =
  /^(node_modules|\.git|\.venv|venv|env|__pycache__|dist|build|\.next|\.nuxt|site-packages|\.tox|\.mypy_cache|coverage)$/;
const MAX_FILES = 150;
const MAX_FILE_SIZE = 200_000;
const MAX_TOTAL_SIZE = 1_200_000;
const LOCKFILE_START = 1000;

const LOCKFILES =
  /^(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|uv\.lock|Pipfile\.lock)$/;
const MANIFESTS =
  /^(requirements[\w.-]*\.txt|requirements\/[\w.-]+\.txt|pyproject\.toml|setup\.(py|cfg)|Pipfile|package\.json)$/;
const SETTINGS =
  /^(Procfile|runtime\.txt|\.python-version|\.tool-versions|\.nvmrc|\.node-version|\.npmrc|\.yarnrc(\.yml)?|pnpm-workspace\.yaml|(vite|vue)\.config\.[cm]?[jt]s)$/;
export const DOCKER_FILES = /^(Dockerfile|dockerfile|(docker-)?compose\.ya?ml|\.dockerignore)$/;
const ENV_EXAMPLES = /^\.env\.(example|sample|template|dist)$/;
/** Source files that usually create the application or open its port. */
const SOURCES =
  /^([\w.-]+\/){0,3}(manage|wsgi|asgi|app|application|main|server|index|run|api|web|factory|routes|urls|views|health|__init__)\.(py|[cm]?js|[cm]?ts)$/;
const ROOT_SOURCES = /^[\w.-]+\.(py|[cm]?js|[cm]?ts)$/;
const TESTS = /(^|\/)(tests?|__tests__|migrations|docs?|examples?)\//;

const SECRETS =
  /(^|\/)(\.env(\..+)?|\.netrc|\.pgpass|\.htpasswd|id_(rsa|dsa|ecdsa|ed25519)|credentials(\..+)?|secrets?\.(json|ya?ml|toml|ini)|[^/]+\.(pem|key|p12|pfx|jks|keystore))$/i;
const PRIVATE_KEY = /-----BEGIN [A-Z ]*PRIVATE KEY-----/;
const SECRET_LINE = /(secret|passw|token|api_?key|private_?key|access_?key|credential)/i;

export const isSecret = (path: string) => SECRETS.test(path) && !ENV_EXAMPLES.test(path.split("/").at(-1) ?? "");

/** Reads the folder without opening the packages that are installed in it. */
export async function readDirectory(handle: FileSystemDirectoryHandle): Promise<Folder> {
  const entries: FolderEntry[] = [];
  async function walk(directory: FileSystemDirectoryHandle, prefix: string, depth: number) {
    for await (const [name, child] of directory.entries()) {
      if (child.kind === "file") {
        entries.push({ path: prefix + name, file: () => (child as FileSystemFileHandle).getFile() });
      } else if (depth < 6 && !SKIPPED_FOLDERS.test(name)) {
        await walk(child as FileSystemDirectoryHandle, `${prefix}${name}/`, depth + 1);
      }
    }
  }
  await walk(handle, "", 0);
  return { name: handle.name, entries };
}

/** The same for browsers that only offer a file input. */
export function readFileList(list: Iterable<File>): Folder {
  const entries: FolderEntry[] = [];
  let name = "";
  for (const file of list) {
    const [root = "", ...rest] = file.webkitRelativePath.split("/");
    name = root;
    if (rest.slice(0, -1).some((part) => SKIPPED_FOLDERS.test(part))) continue;
    entries.push({ path: rest.join("/"), file: () => Promise.resolve(file) });
  }
  return { name, entries };
}

/** Folders that contain a project, unless the chosen folder is one itself. */
export function findProjects({ entries }: Folder): string[] {
  const folders = new Set<string>();
  for (const { path } of entries) {
    const slash = path.lastIndexOf("/");
    const name = path.slice(slash + 1);
    if (/^(requirements\.txt|pyproject\.toml|Pipfile|setup\.py|manage\.py|package\.json)$/.test(name)) {
      folders.add(path.slice(0, Math.max(slash, 0)));
    }
  }
  if (folders.has("") || folders.size === 0) return [""];
  return [...folders].sort((a, b) => a.split("/").length - b.split("/").length || a.localeCompare(b));
}

/** Removes values that look like secrets. The names around them are enough for the detection. */
export function withoutSecrets(path: string, content: string): string {
  const name = path.split("/").at(-1) ?? "";
  const lines = content.split("\n");
  if (ENV_EXAMPLES.test(name)) {
    return lines.flatMap((line) => /^\s*(?:export\s+)?[A-Za-z_]\w*\s*=/.exec(line)?.[0] ?? []).join("\n");
  }
  if (name === ".npmrc" || name.startsWith(".yarnrc")) {
    return lines.map((line) => (/auth|passw|token|username/i.test(line) ? "# credentials removed" : line)).join("\n");
  }
  return lines
    .map((line) => {
      const safe = line.replace(/:\/\/[^\s"'@/]+@/g, "://removed@");
      return SECRET_LINE.test(safe) ? safe.replace(/([:=(,]\s*)(["'`])(?:(?!\2).)*\2/g, '$1"removed"') : safe;
    })
    .join("\n");
}

/** Picks the files that the detection reads, and nothing else. */
export async function selectFiles(folder: Folder, project: string): Promise<Selection> {
  const prefix = project && `${project}/`;
  const inside = folder.entries
    .filter(({ path }) => path.startsWith(prefix))
    .map((entry) => ({ ...entry, path: entry.path.slice(prefix.length) }));

  const rank = (path: string) => {
    if (MANIFESTS.test(path) || LOCKFILES.test(path) || SETTINGS.test(path)) return 0;
    if (DOCKER_FILES.test(path) || ENV_EXAMPLES.test(path)) return 0;
    if (TESTS.test(path)) return null;
    if (ROOT_SOURCES.test(path)) return 1;
    return SOURCES.test(path) ? 1 + path.split("/").length : null;
  };
  const wanted = inside
    .flatMap((entry) => {
      const order = rank(entry.path);
      return order === null || isSecret(entry.path) ? [] : [{ ...entry, order }];
    })
    .sort((a, b) => a.order - b.order || a.path.localeCompare(b.path))
    .slice(0, MAX_FILES);

  const files: ProjectFile[] = [];
  const skipped = inside.map(({ path }) => path).filter((path) => isSecret(path) && !path.includes("/"));
  let total = 0;
  for (const { path, file } of wanted) {
    const source = await file();
    const isLock = LOCKFILES.test(path);
    if (!isLock && (source.size > MAX_FILE_SIZE || total + source.size > MAX_TOTAL_SIZE)) continue;
    const text = await (isLock ? source.slice(0, LOCKFILE_START) : source).text();
    if (PRIVATE_KEY.test(text)) {
      skipped.push(path);
      continue;
    }
    // Docker files are sent as they are, because they come back corrected.
    const content = DOCKER_FILES.test(path) || isLock ? text : withoutSecrets(path, text);
    total += content.length;
    files.push({ path, content });
  }
  return { files, skipped };
}
