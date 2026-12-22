import { describe, expect, it } from "vitest";
import { compareFiles, diffLines, mostRelevantChange, summarize } from "./changes";
import type { PreviewFile } from "./types";

const file = (path: string, content: string): PreviewFile => ({ path, content, lines: null });

describe("diffLines", () => {
  it("keeps removed lines where they were", () => {
    expect(diffLines("a\nb\nc", "a\nx\nc")).toEqual([
      { kind: "same", index: 0 },
      { kind: "removed", index: 1 },
      { kind: "added", index: 1 },
      { kind: "same", index: 2 },
    ]);
  });

  it("handles additions and removals at the end", () => {
    expect(diffLines("a", "a\nb").at(-1)).toEqual({ kind: "added", index: 1 });
    expect(diffLines("a\nb", "a").at(-1)).toEqual({ kind: "removed", index: 1 });
  });
});

describe("compareFiles", () => {
  const before = [file("README.md", "a"), file("app/main.py", "x"), file("uv.lock", "1"), file("old", "")];
  const after = [file("README.md", "a\nb"), file("app/main.py", "x"), file("uv.lock", "2"), file("app/cache.py", "d\n")];

  it("counts new, edited and removed files", () => {
    const changes = compareFiles(before, after);
    expect(summarize(changes)).toBe("1 added, 2 changed, 1 removed");
    expect(changes.files.get("app/cache.py")).toEqual({ kind: "new", added: 1, removed: 0 });
  });

  it("does not compare lockfiles line by line", () => {
    expect(compareFiles(before, after).files.get("uv.lock")).toEqual({ kind: "edited", added: 0, removed: 0 });
  });

  it("prefers a new source file over an edited document", () => {
    expect(mostRelevantChange(compareFiles(before, after))).toBe("app/cache.py");
  });
});
