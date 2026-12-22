import type { StarterSpec } from "./types";

export const DEFAULT_SPEC: StarterSpec = {
  name: "my-service",
  description: "",
  stack: "python",
  postgres: false,
  redis: false,
};

/** Turns "Payments API" into "payments-api" as it is typed. */
export function tidyName(text: string): string {
  return text
    .toLowerCase()
    .replace(/[\s_.-]+/g, "-")
    .replace(/[^a-z0-9-]/g, "")
    .replace(/^[-0-9]+/, "");
}

/** Removes the control and separator characters that the server rejects. */
export function tidyDescription(text: string): string {
  // eslint-disable-next-line no-control-regex
  return text.replace(/[\x00-\x1f\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]/g, "");
}

export function nameProblem(name: string): string | null {
  if (!name) return "Enter a name.";
  if (name.length < 3) return "Use at least 3 characters.";
  return null;
}

/** The settings as the server accepts them, or null while the name is unusable. */
export function submittable(spec: StarterSpec): StarterSpec | null {
  const name = spec.name.replace(/-+$/, "");
  return nameProblem(name) ? null : { ...spec, name, description: spec.description.trim() };
}

export function sameOptions(a: StarterSpec, b: StarterSpec): boolean {
  return (["stack", "postgres", "redis"] as const).every((key) => a[key] === b[key]);
}

const DRAFT_KEY = "draft";

export function saveDraft(spec: StarterSpec): void {
  sessionStorage.setItem(DRAFT_KEY, JSON.stringify(spec));
}

/** The settings last used in this tab. They survive reloads. */
export function loadDraft(): StarterSpec {
  try {
    const draft: unknown = JSON.parse(sessionStorage.getItem(DRAFT_KEY) ?? "null");
    return isSpec(draft) ? draft : DEFAULT_SPEC;
  } catch {
    return DEFAULT_SPEC;
  }
}

function isSpec(value: unknown): value is StarterSpec {
  if (typeof value !== "object" || value === null) return false;
  const spec = value as Record<keyof StarterSpec, unknown>;
  return (
    typeof spec.name === "string" &&
    typeof spec.description === "string" &&
    (spec.stack === "python" || spec.stack === "node") &&
    typeof spec.postgres === "boolean" &&
    typeof spec.redis === "boolean"
  );
}
