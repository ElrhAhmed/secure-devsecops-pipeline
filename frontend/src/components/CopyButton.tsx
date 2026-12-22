import { useEffect, useState } from "react";

type State = "idle" | "copied" | "failed";

const LABELS: Record<State, string> = { idle: "Copy", copied: "Copied", failed: "Copy blocked" };

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState<State>("idle");

  useEffect(() => {
    if (state === "idle") return;
    const timer = setTimeout(() => setState("idle"), 1800);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  return (
    <button
      className="text-button copy"
      type="button"
      onClick={copy}
      aria-label={state === "idle" ? label : LABELS[state]}
    >
      <span key={state} aria-live="polite">
        {LABELS[state]}
      </span>
    </button>
  );
}
