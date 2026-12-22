import type { Stack } from "./types";

export const STACKS: Record<Stack, string> = { python: "Python", node: "Node.js" };

export function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}
